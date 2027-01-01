"""Befunde und offene Dokumente für „Zu entscheiden“ im peBs Assistenten (ab 1.35.0).

Wunsch des Nutzers vom 31.12.2026/1.1.2027: Fragen und Entscheidungen stehen nur noch im Persönlichen Berater (peBs
Assistent). Diese Integration liefert über ``assistent_offen`` zwei Gruppen und nimmt die Antwort über
``assistent_entscheiden`` an:

- ``pruefung``: die Befunde (Reiter „Prüfung“). Die Markierungen am Vertrag im Reiter „Verträge“ („Prüfen“, „keine
  Zahlung …“) sind dieselben Befunde – dort bleiben sie als Anzeige mit Sprung und verschwinden, sobald der Befund
  beantwortet ist.
- ``dokumente``: Dokumente, die eine Entscheidung brauchen (Reiter „Dokumente“) – Vertrag wählen oder ignorieren.

Regel „jedes Thema nur einmal“ (Nutzer, 1.1.2027): Hängt ein Dokument nur deshalb, weil sein Vertrag „nur Angebot
oder Antrag“ oder „unklar“ ist, und steht dazu schon ein offener Befund da (``daten_unbestaetigt``/``daten_status``),
erscheint es nicht noch einmal – ``dokument_status`` nennt dann den Befund, zu dem die Karte springt.

Reine Logik ohne Home Assistant (testbar mit ``python -m pytest tests``). Vorlage: peBs Strom & Wasser 2.3.0.
"""

from __future__ import annotations

from typing import Any

from . import hinweise as hs

GRUPPE_PRUEFUNG = "pruefung"
GRUPPE_DOKUMENTE = "dokumente"
FORM_ZUSTAND = ("zu_pruefen", "zu_klaeren", "wartet", "spaeter", "abgelehnt", "ignoriert")
SCHWERE_NAME = {"hoch": "Wichtig", "mittel": "Prüfen", "info": "Hinweis"}
DOK_BEFUND = {"unbestaetigt": "daten_unbestaetigt", "unklar": "daten_status"}

AKTION_ERLEDIGT = {"key": "erledigt", "name": "Erledigt", "icon": "mdi:check", "haupt": True}
AKTION_NICHTS = {"key": "hat_sich_erledigt", "name": "Nichts zu tun", "icon": "mdi:check-circle-outline"}
AKTION_ANDERS = {"key": "anders", "name": "Anders beantworten …", "icon": "mdi:dots-horizontal", "formular": True}
AKTION_OFFEN = {"key": "offen", "name": "Wieder öffnen", "icon": "mdi:restore"}


def _datum(iso: Any) -> str:
    t = str(iso or "")[:10].split("-")
    return f"{t[2]}.{t[1]}.{t[0]}" if len(t) == 3 else str(iso or "")


def _eur(x: Any) -> str:
    return f"{float(x):,.0f} €".replace(",", ".")


def kennung(schluessel: Any) -> str:
    """Kurze Kennung eines Dokuments (FNV-1a über UTF-8, wie ``dokKennung`` in der Karte) – die Schlüssel
    („drive:/langer/Pfad …“) sind für den Sprung zu lang."""
    h = 0x811C9DC5
    for b in str(schluessel or "").encode("utf-8"):
        h = ((h ^ b) * 0x01000193) & 0xFFFFFFFF
    return f"d{h:08x}"


def _felder(st: str, spaeter: str, notiz: str) -> list[dict[str, Any]]:
    return [
        {"key": "zustand", "name": "Zustand", "typ": "auswahl", "pflicht": True,
         "wert": st if st in FORM_ZUSTAND else "zu_pruefen",
         "optionen": [{"wert": z, "name": hs.STATUS_TEXT.get(z, z)} for z in FORM_ZUSTAND]},
        {"key": "wieder_am", "name": "Später: wieder zeigen am", "typ": "datum", "wert": spaeter,
         "hinweis": "Nur bei „später“. Leer lassen = in 30 Tagen."},
        {"key": "notiz", "name": "Notiz", "typ": "text", "wert": notiz},
    ]


def befund_eintrag(b: dict[str, Any], namen: dict[str, str], heute: str) -> tuple[dict[str, Any], bool]:
    """Ein Befund als Eintrag – (eintrag, offen)."""
    a = b.get("antwort") or {}
    st = str(a.get("status") or "offen")
    unter = [SCHWERE_NAME.get(b.get("schwere"), "Hinweis"),
             ", ".join(namen.get(v, "") for v in b.get("vertraege") or [] if namen.get(v))]
    if b.get("ersparnis"):
        unter.append(f"Ersparnis bis {_eur(b['ersparnis'])}/Jahr")
    if b.get("frist"):
        unter.append(f"Frist {_datum(b['frist'])}")
    if st != "offen":
        unter.append(hs.STATUS_TEXT.get(st, st) + (f" bis {_datum(a.get('spaeter'))}" if st == "spaeter" else ""))
    text = [str(b.get("text") or "").strip(), f"Tipp: {b['tipp']}" if b.get("tipp") else "",
            f"Notiz: {a['notiz']}" if a.get("notiz") else ""]
    offen = bool(b.get("offen", True))
    e: dict[str, Any] = {"id": str(b["id"]), "datum": str(b.get("erstmals") or heute)[:10],
                         "titel": str(b.get("titel") or ""), "unter": " · ".join(x for x in unter if x),
                         "hinweis": "\n".join(x for x in text if x)}
    if not offen:
        e["aktionen"] = [dict(AKTION_OFFEN)]
        return e, offen
    akt = [dict(AKTION_ERLEDIGT), dict(AKTION_NICHTS)]
    sonder = b.get("aktionen") or {}
    if b.get("regel") == "zahlung" and sonder.get("laeuft"):
        ende = str((sonder.get("beendet") or {}).get("ende") or "")
        akt.append({"key": "laeuft", "name": "Läuft noch", "icon": "mdi:play-circle-outline"})
        akt.append({"key": "beendet", "name": f"Ist beendet (zum {_datum(ende)})" if ende else "Ist beendet",
                    "icon": "mdi:file-document-remove-outline",
                    "frage": "Status „beendet“ beim Vertrag eintragen?"})
    elif b.get("regel") == "ohne_vertrag":
        akt.append({"key": "nicht_aufnehmen", "name": "Nicht aufnehmen", "icon": "mdi:close-circle-outline"})
    akt.append(dict(AKTION_ANDERS))
    e["aktionen"] = akt
    e["felder"] = _felder(st, str(a.get("spaeter") or ""), str(a.get("notiz") or ""))
    return e, offen


def befund_antwort(aktion: str, werte: dict[str, Any] | None) -> dict[str, Any]:
    """Aktion → {antwort, spaeter, notiz} für ``async_beantworten`` – ValueError mit Text für den Nutzer."""
    werte = werte or {}
    if aktion in ("erledigt", "hat_sich_erledigt", "offen"):
        return {"antwort": aktion, "spaeter": None, "notiz": None}
    if aktion == "laeuft":
        return {"antwort": "hat_sich_erledigt", "spaeter": None, "notiz": "Läuft noch"}
    if aktion == "nicht_aufnehmen":
        return {"antwort": "hat_sich_erledigt", "spaeter": None, "notiz": "Nicht aufnehmen"}
    if aktion != "anders":
        raise ValueError(f"Unbekannte Aktion „{aktion}“.")
    zustand = str(werte.get("zustand") or "").strip()
    if zustand not in FORM_ZUSTAND:
        raise ValueError("Bitte einen Zustand wählen.")
    spaeter = str(werte.get("wieder_am") or "").strip()[:10] or None
    return {"antwort": zustand, "spaeter": spaeter if zustand == "spaeter" else None,
            "notiz": str(werte.get("notiz") or "").strip() or None}


def dokument_status(dk: dict[str, Any], je_id: dict[str, dict[str, Any]],
                    offene_befunde: set[str]) -> dict[str, Any]:
    """Wie ``_dokStatus`` in der Karte: art offen | ok | ignoriert, grund; dazu ``befund`` = offener Befund, der
    dieselbe Frage schon stellt (dann steht das Dokument nicht noch einmal da)."""
    if dk.get("ignoriert"):
        return {"art": "ignoriert", "grund": "ignoriert"}
    vs = [je_id[v] for v in dk.get("vertraege") or [] if v in je_id]
    if not vs:
        return {"art": "offen", "grund": "Keinem Vertrag zugeordnet."}
    if dk.get("art") != "uebersicht":
        for status, grund in (("unbestaetigt", "„{n}“ ist nur aus einem Angebot oder Antrag bekannt."),
                              ("unklar", "Vertrag „{n}“ ist unklar.")):
            v = next((x for x in vs if x.get("status") == status), None)
            if v:
                bid = f"{DOK_BEFUND[status]}:{v['id']}"
                return {"art": "offen", "grund": grund.format(n=v.get("name") or ""),
                        "befund": bid if bid in offene_befunde else ""}
    return {"art": "ok", "grund": ""}


def dokument_eintrag(dk: dict[str, Any], grund: str, vertraege: list[dict[str, Any]], heute: str) -> dict[str, Any]:
    unter = [str(dk.get("art") or ""), str(dk.get("versicherer") or ""), str(dk.get("quelle") or "")]
    uebersicht = dk.get("art") == "uebersicht"
    e: dict[str, Any] = {
        "id": kennung(dk.get("schluessel")), "datum": str(dk.get("datum") or heute)[:10],
        "titel": f"Wozu gehört das Dokument „{dk.get('titel') or dk.get('schluessel')}“?",
        "unter": " · ".join(x for x in unter if x),
        "hinweis": grund + ("\nEine Übersicht nennt viele Verträge – sie lässt sich nur ignorieren."
                            if uebersicht else "\nVertrag wählen oder ignorieren. Ansehen kannst du das Dokument "
                                               "in der Karte im Reiter „Dokumente“."),
        "aktionen": [],
    }
    if not uebersicht:
        e["aktionen"].append({"key": "zuordnen", "name": "Vertrag wählen …", "icon": "mdi:link-variant", "haupt": True,
                              "formular": True})
        e["felder"] = [{"key": "vertrag", "name": "Vertrag", "typ": "auswahl", "pflicht": True, "wert": "",
                        "optionen": [{"wert": v["id"], "name": str(v.get("name") or v["id"])
                                      + (f" ({v['nummer']})" if v.get("nummer") else "")}
                                     for v in vertraege if v.get("quelle") != "krypto"]}]
    e["aktionen"].append({"key": "ignorieren", "name": "Ignorieren", "icon": "mdi:eye-off-outline"})
    return e


def gruppen(ergebnis: dict[str, Any] | None, heute: str, mit_verworfen: bool = False) -> list[dict[str, Any]]:
    erg = ergebnis or {}
    vertraege = erg.get("vertraege") or []
    je_id = {v["id"]: v for v in vertraege}
    namen = {v["id"]: str(v.get("name") or "") for v in vertraege}
    befunde = (erg.get("pruefung") or {}).get("befunde") or []
    offen_b: list[dict[str, Any]] = []
    zu_b: list[dict[str, Any]] = []
    rang = {"hoch": 0, "mittel": 1}
    for b in sorted(befunde, key=lambda x: rang.get(x.get("schwere"), 2)):
        e, offen = befund_eintrag(b, namen, heute)
        (offen_b if offen else zu_b).append(e)
    offene = {str(b["id"]) for b in befunde if b.get("offen", True)}
    doks: list[dict[str, Any]] = []
    for dk in erg.get("dokumente") or []:
        st = dokument_status(dk, je_id, offene)
        if st["art"] == "offen" and not st.get("befund"):
            doks.append(dokument_eintrag(dk, st["grund"], vertraege, heute))
    return [
        {"key": GRUPPE_PRUEFUNG, "titel": "Versicherungen & Verträge: Prüfung", "icon": "mdi:clipboard-check-outline",
         "text": "Befunde aus peBs Versicherungen & Verträge (Reiter „Prüfung“ und Markierungen am Vertrag).\n"
                 "„Erledigt“ und „Nichts zu tun“ schließen ab; „Anders beantworten …“ bietet zu prüfen, zu klären, "
                 "wartet auf Antwort, später, nein – mache ich nicht und ignoriert, dazu eine Notiz.\n"
                 "Fehlt eine Zahlung, gibt es zusätzlich „Läuft noch“ und „Ist beendet“.\n"
                 "Abgeschlossenes verschwindet hier, im Reiter „Prüfung“ und am Vertrag; „Wieder öffnen“ holt es zurück.",
         "leer": "Keine offenen Befunde.", "eintraege": offen_b, "verworfen": zu_b if mit_verworfen else []},
        {"key": GRUPPE_DOKUMENTE, "titel": "Versicherungen & Verträge: Dokumente", "icon": "mdi:folder-open-outline",
         "text": "Dokumente, die noch zu keinem Vertrag gehören (Reiter „Dokumente“).\n"
                 "Vertrag wählen oder ignorieren. Eine Zuordnung später ändern geht weiter in der Karte.",
         "leer": "Alle Dokumente sind zugeordnet.", "eintraege": doks, "verworfen": []},
    ]


def dokument_zu_kennung(ergebnis: dict[str, Any] | None, eid: str) -> dict[str, Any] | None:
    return next((dk for dk in (ergebnis or {}).get("dokumente") or [] if kennung(dk.get("schluessel")) == eid), None)
