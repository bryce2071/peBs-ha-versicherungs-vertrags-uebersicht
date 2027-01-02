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



def test_jede_frage_bringt_ihre_belege_mit():
    """Ab 1.41.0 (Regel vom 2.1.2027): Dokumente, Vertragsdaten, Zahlungen und Quellen stehen in der Frage."""
    erg = _ergebnis()
    drive = "drive:/Ordner/Rechnung alt.pdf"
    erg["personen"] = [{"id": "person.mia", "name": "Mia"}]
    erg["vertraege"][0].update(beitrag=10.0, zahlweise="monatlich", jahresbeitrag=120.0, dokumente=[
        {"schluessel": "paperless:3", "titel": "Police", "datum": "2026-01-01", "art": "police"},
        {"schluessel": "paperless:9", "titel": "Rechnung neu", "datum": "2026-12-01", "art": "rechnung"},
        {"schluessel": drive, "titel": "Rechnung alt", "datum": "2025-12-01", "art": "rechnung"}],
        verlauf=[{"datum": "2025-12-01", "jahresbeitrag": 100.0, "dokument": drive},
                 {"datum": "2026-12-01", "jahresbeitrag": 120.0, "dokument": "paperless:9"}])
    erg["konto"] = {"ohne_vertrag": [{"schluessel": "77", "empfaenger": "Muster AG", "zahlungen": [
        {"datum": "2026-11-01", "betrag": 5.0}, {"datum": "2026-12-01", "betrag": 5.0}]}]}
    erg["pruefung"]["befunde"] += [
        {"id": "preis:v1:2026-12-01", "regel": "preis", "schwere": "mittel", "titel": "teurer", "text": "", "offen": True,
         "vertraege": ["v1"], "aenderung": {"von": "2025-12-01", "bis": "2026-12-01"},
         "quellen": [{"name": "Gesetz", "url": "https://example.org"}]},
        {"id": "ohne_vertrag:77", "regel": "ohne_vertrag", "schwere": "mittel", "titel": "?", "text": "", "offen": True,
         "vertraege": []},
        {"id": "daten_person:v1", "regel": "daten_person", "schwere": "info", "titel": "für wen?", "text": "",
         "offen": True, "vertraege": ["v1"]}]
    pr, dok, _ = assi.gruppen(erg, HEUTE)
    je = {e["id"]: e for e in pr["eintraege"]}
    z = je["preis:v1:2026-12-01"]["details"]
    assert [x.get("paperless_id") for x in z] == [9, None, 3] and z[1]["datei"].startswith("/api/pebs_versicherungen/")
    assert "120,00 €" in z[0]["text"] and je["preis:v1:2026-12-01"]["quellen"][0]["url"]
    assert [x["betrag"] for x in je["ohne_vertrag:77"]["details"]] == [5.0, 5.0]
    assert "person:person.mia" in [a["key"] for a in je["daten_person:v1"]["aktionen"]]
    assert all(e.get("paperless_id") or e.get("datei") for e in dok["eintraege"])
    assert "in der Karte" not in str([e["hinweis"] for e in dok["eintraege"]])
