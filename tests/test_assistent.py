"""Befunde und Dokumente für „Zu entscheiden“ im peBs Assistenten (ab 1.35.0) – erfundene Daten."""

from __future__ import annotations

import pytest

from custom_components.pebs_versicherungen import assistent as assi

HEUTE = "2027-01-01"


def _ergebnis() -> dict:
    return {
        "vertraege": [{"id": "v1", "name": "Muster-Haftpflicht", "nummer": "123", "status": "aktiv"},
                      {"id": "v2", "name": "Muster-Angebot", "status": "unbestaetigt"},
                      {"id": "krypto", "name": "Krypto", "quelle": "krypto"}],
        "pruefung": {"befunde": [
            {"id": "elementar:v1", "regel": "elementar", "schwere": "info", "titel": "Elementar?", "text": "T.",
             "tipp": "Nachfragen.", "vertraege": ["v1"], "offen": True},
            {"id": "zahlung:v1", "regel": "zahlung", "schwere": "hoch", "titel": "Zahlung fehlt", "text": "Seit …",
             "vertraege": ["v1"], "offen": True, "aktionen": {"laeuft": True, "beendet": {"ende": "2026-06-30"}}},
            {"id": "daten_unbestaetigt:v2", "regel": "daten_unbestaetigt", "schwere": "info", "titel": "nur Angebot",
             "text": "x", "vertraege": ["v2"], "offen": True},
            {"id": "fehlt:haftpflicht", "regel": "fehlt", "schwere": "hoch", "titel": "zu", "text": "x",
             "vertraege": [], "offen": False, "antwort": {"status": "erledigt", "zu": True}},
        ]},
        "dokumente": [
            {"schluessel": "paperless:1", "titel": "Brief ohne Vertrag", "datum": "2026-12-01", "art": "schreiben",
             "vertraege": []},
            {"schluessel": "paperless:2", "titel": "Angebot", "art": "angebot", "vertraege": ["v2"]},
            {"schluessel": "paperless:3", "titel": "Police", "art": "police", "vertraege": ["v1"]},
            {"schluessel": "paperless:4", "titel": "weg", "vertraege": [], "ignoriert": True},
            {"schluessel": "drive:/sehr/langer/Pfad/Übersicht.pdf", "titel": "Übersicht", "art": "uebersicht",
             "vertraege": []},
        ],
    }


def test_gruppen_und_jedes_thema_nur_einmal():
    pr, dok, _vor = assi.gruppen(_ergebnis(), HEUTE, True)
    assert [e["id"] for e in pr["eintraege"]] == ["zahlung:v1", "elementar:v1", "daten_unbestaetigt:v2"]
    assert [e["id"] for e in pr["verworfen"]] == ["fehlt:haftpflicht"]
    zahlung = pr["eintraege"][0]
    assert [a["key"] for a in zahlung["aktionen"]] == ["erledigt", "hat_sich_erledigt", "laeuft", "beendet", "anders"]
    assert "30.06.2026" in zahlung["aktionen"][3]["name"] and "Muster-Haftpflicht" in zahlung["unter"]
    assert "Tipp: Nachfragen." in pr["eintraege"][1]["hinweis"]
    # das Angebot hängt am offenen Befund, steht also nicht noch einmal bei den Dokumenten
    titel = [e["titel"] for e in dok["eintraege"]]
    assert len(titel) == 2 and "Brief ohne Vertrag" in titel[0] and "Übersicht" in titel[1]
    brief, ueb = dok["eintraege"]
    assert [a["key"] for a in brief["aktionen"]] == ["zuordnen", "ignorieren"]
    assert [o["wert"] for o in brief["felder"][0]["optionen"]] == ["v1", "v2"]
    assert [a["key"] for a in ueb["aktionen"]] == ["ignorieren"] and len(ueb["id"]) == 9


def test_dokument_kommt_wenn_der_befund_zu_ist():
    erg = _ergebnis()
    erg["pruefung"]["befunde"][2]["offen"] = False
    assert len(assi.gruppen(erg, HEUTE)[1]["eintraege"]) == 3


def test_kennung_und_antworten():
    assert assi.kennung("paperless:1") == assi.kennung("paperless:1") != assi.kennung("paperless:2")
    assert assi.kennung("") == "d811c9dc5" and assi.kennung("a") == "de40c292c"  # FNV-1a, wie in der Karte
    assert assi.dokument_zu_kennung(_ergebnis(), assi.kennung("paperless:3"))["titel"] == "Police"
    assert assi.befund_antwort("laeuft", None) == {"antwort": "hat_sich_erledigt", "spaeter": None, "notiz": "Läuft noch"}
    assert assi.befund_antwort("anders", {"zustand": "spaeter", "wieder_am": "2027-02-01"})["spaeter"] == "2027-02-01"
    with pytest.raises(ValueError):
        assi.befund_antwort("beendet", None)


def test_vorschlaege_von_claude():
    auf = [{"id": "r1", "text": "Frage?", "antwort": "Antwort.", "vorschlaege": [
        {"art": "befund", "befund": "elementar:v1", "antwort": "gewollt", "text": "Als gewollt merken"},
        {"art": "vertrag", "vertrag": "v1", "felder": {}, "text": "Beitrag eintragen"},
        {"art": "befund", "befund": "fehlt:haftpflicht", "antwort": "gewollt", "text": "entfällt"},
        {"art": "vertrag", "vertrag": "v1", "felder": {}, "text": "weg", "abgelehnt": "2027-01-01T03:00:00"}]}]
    pr, _dok, vor = assi.gruppen(_ergebnis(), HEUTE, False, auf)
    elementar = next(e for e in pr["eintraege"] if e["id"] == "elementar:v1")
    assert "vorschlag:r1:0" in [a["key"] for a in elementar["aktionen"]]
    assert [e["id"] for e in vor["eintraege"]] == ["r1:1"] and vor["key"] == "vorschlaege"
    assert assi.vorschlag_ziele(_ergebnis()["pruefung"]["befunde"], auf) == {
        "r1:0": {"gruppe": "pruefung", "id": "elementar:v1"}, "r1:1": {"gruppe": "vorschlaege", "id": "r1:1"},
        "r1:2": None}


def test_gleiche_vertragsnamen_nur_einmal():
    erg = {"vertraege": [{"id": "a", "name": "Muster"}, {"id": "b", "name": "Muster"}],
           "pruefung": {"befunde": [{"id": "x:1", "schwere": "mittel", "titel": "T", "text": "", "vertraege": ["a", "b"],
                                     "offen": True}]}, "dokumente": []}
    assert assi.gruppen(erg, HEUTE)[0]["eintraege"][0]["unter"] == "Prüfen · Muster"

