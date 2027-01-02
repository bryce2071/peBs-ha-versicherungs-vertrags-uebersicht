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
from .const import DATEI_URL
from .vertraege import datei_id

GRUPPE_PRUEFUNG = "pruefung"
GRUPPE_DOKUMENTE = "dokumente"
GRUPPE_VORSCHLAEGE = "vorschlaege"  # ab 1.36.0: Vorschläge aus Claudes Antworten auf Rückfragen
FORM_ZUSTAND = ("zu_pruefen", "zu_klaeren", "wartet", "spaeter", "falsch", "abgelehnt", "ignoriert")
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


# ---------------------------------------------------------------- Belege zu jeder Frage (ab 1.41.0)
# Regel des Nutzers vom 2.1.2027: Jede Frage bringt alles mit, was man zum Beantworten braucht – Dokumente zum Öffnen,
# Vertragsdaten, Zahlungen, Quellen. Nie nur ein Name, nie „ansehen kannst du es in der Karte“.

MAX_DOKUMENTE = 8


def _eur2(x: Any) -> str:
    return f"{float(x):,.2f} €".replace(",", "#").replace(".", ",").replace("#", ".")


def datei_felder(dk: dict[str, Any]) -> dict[str, Any]:
    """Womit der Assistent das Dokument im Eintrag zeigt: Paperless-Kennung oder Adresse der Datei aus Synology Drive."""
    s = str(dk.get("schluessel") or "")
    if s.startswith("paperless:") and s[10:].isdigit():
        return {"paperless_id": int(s[10:])}
    if s.startswith("drive:"):
        return {"datei": f"{DATEI_URL}/{datei_id(s)}"}
    return {}


def _dokument_zeilen(vertraege: list[dict[str, Any]], zuerst: dict[str, str]) -> list[dict[str, Any]]:
    """Die Dokumente der Verträge, neueste zuerst; `zuerst` (Schlüssel → Text) steht oben – z. B. die beiden
    Rechnungen, aus denen eine Beitragserhöhung stammt."""
    alle: dict[str, dict[str, Any]] = {}
    for v in vertraege:
        for d in v.get("dokumente") or []:
            if d.get("schluessel") and datei_felder(d):
                alle.setdefault(str(d["schluessel"]), d)
    rest = sorted((k for k in alle if k not in zuerst), key=lambda k: str(alle[k].get("datum") or ""), reverse=True)
    aus = []
    for k in [*(k for k in zuerst if k in alle), *rest][:MAX_DOKUMENTE]:
        d = alle[k]
        aus.append({"id": f"dok:{kennung(k)}", "datum": str(d.get("datum") or "")[:10], "titel": str(d.get("titel") or k),
                    "text": zuerst.get(k, ""), "angaben": [["Art", str(d.get("art") or "")]], **datei_felder(d)})
    return aus


def _vertrag_tabelle(vertraege: list[dict[str, Any]]) -> list[dict[str, Any]]:
    aus: list[dict[str, Any]] = []
    for v in vertraege[:4]:
        vor = f"{v.get('name')}: " if len(vertraege) > 1 else ""
        beitrag = f"{_eur2(v['beitrag'])} {v.get('zahlweise') or ''}".strip() if v.get("beitrag") is not None else ""
        if v.get("jahresbeitrag") is not None:
            beitrag = f"{beitrag} ({_eur2(v['jahresbeitrag'])} im Jahr)".strip()
        for name, wert in (("Versicherer", v.get("versicherer")), ("Produkt", v.get("produkt")),
                           ("Vertragsnummer", v.get("nummer")), ("Beitrag", beitrag), ("Status", v.get("status")),
                           ("Person", ", ".join(v.get("personen_namen") or [])), ("Objekt", v.get("objekt")),
                           ("Beginn", _datum(v.get("beginn")) if v.get("beginn") else ""),
                           ("Ablauf", _datum(v.get("ablauf")) if v.get("ablauf") else ""),
                           ("Kündigen bis", _datum(v.get("kuendigen_bis")) if v.get("kuendigen_bis") else ""),
                           ("Zuletzt bezahlt", _datum((v.get("zahlung") or {}).get("letzte"))
                            if (v.get("zahlung") or {}).get("letzte") else "")):
            if wert:
                aus.append({"name": vor + name, "wert": str(wert)})
    return aus


def _krypto_zeilen(erg: dict[str, Any]) -> list[dict[str, Any]]:
    posten = [p for p in (erg.get("krypto") or {}).get("posten") or [] if isinstance(p, dict)]
    return [{"id": f"kauf:{i}", "datum": str(p.get("datum") or "")[:10], "titel": f"Kauf {float(p.get('menge') or 0):.8f}",
             "betrag": p.get("kosten_eur") if isinstance(p.get("kosten_eur"), (int, float)) else None,
             "angaben": [["Steuerfrei ab", _datum(p.get("steuerfrei_ab"))]] if p.get("steuerfrei_ab") else []}
            for i, p in enumerate(sorted(posten, key=lambda p: str(p.get("datum") or ""))[:12])]


def befund_belege(b: dict[str, Any], erg: dict[str, Any]) -> dict[str, Any]:
    """Alles, worauf der Befund beruht: `tabelle` (Vertragsdaten), `details` (Dokumente bzw. Zahlungen, jede Datei
    einzeln zu öffnen), `quellen` (anklickbar, ab peBs Assistent 1.119.0). Genau ein Dokument → direkt am Eintrag."""
    je_id = {v["id"]: v for v in erg.get("vertraege") or []}
    vs = [je_id[i] for i in b.get("vertraege") or [] if i in je_id]
    zuerst: dict[str, str] = {}
    a = b.get("aenderung") or {}
    for v in vs if a else []:
        for p in v.get("verlauf") or []:
            if p.get("dokument") and p.get("datum") in (a.get("bis"), a.get("von")):
                zuerst[str(p["dokument"])] = (f"{'Neuer' if p['datum'] == a['bis'] else 'Alter'} Beitrag: "
                                              f"{_eur2(p['jahresbeitrag'])} im Jahr ab {_datum(p['datum'])}")
    zuerst = dict(sorted(zuerst.items(), key=lambda x: not x[1].startswith("Neuer")))
    zeilen = _dokument_zeilen(vs, zuerst)
    if not vs and str(b.get("regel") or "").startswith("fsa"):  # Freistellungsauftrag: Unterlagen dieser Bank
        bank = str(b.get("id") or "").rsplit(":", 1)[-1].lower()
        zeilen = _dokument_zeilen([{"dokumente": [d for d in erg.get("dokumente") or [] if len(bank) > 2 and bank in
                                                  f"{d.get('titel')} {d.get('versicherer')}".lower()]}], {})
    dok_anzahl = len(zeilen)
    regel = b.get("regel")
    if regel == "ohne_vertrag":
        r = next((r for r in (erg.get("konto") or {}).get("ohne_vertrag") or []
                  if f"ohne_vertrag:{r.get('schluessel')}" == b.get("id")), {})
        zeilen += [{"id": f"zahl:{i}", "datum": z["datum"], "titel": f"Zahlung an {r.get('empfaenger') or ''}".strip(),
                    "betrag": z["betrag"]} for i, z in enumerate(reversed(r.get("zahlungen") or []))]
    elif str(regel or "").startswith("krypto"):
        zeilen += _krypto_zeilen(erg)
    aus: dict[str, Any] = {}
    if tab := _vertrag_tabelle(vs):
        aus.update(tabelle=tab, tabelle_titel="Vertrag" if len(vs) == 1 else "Verträge")
    if dok_anzahl == 1 and len(zeilen) == 1:
        aus.update({k: zeilen[0][k] for k in ("paperless_id", "datei") if k in zeilen[0]})
    elif zeilen:
        aus["details"] = zeilen
        aus["details_titel"] = (f"{dok_anzahl} Dokumente zum Ansehen" if dok_anzahl else
                                f"{len(zeilen)} Zahlungen" if regel == "ohne_vertrag" else "Einzelheiten")
    if q := [{"titel": x["name"], "url": x["url"]} for x in b.get("quellen") or []
             if isinstance(x, dict) and x.get("name") and x.get("url")]:
        aus["quellen"] = q
    if bez := b.get("bezuege"):
        aus["bezuege"] = list(bez)
    return aus


def _felder(st: str, spaeter: str, notiz: str) -> list[dict[str, Any]]:
    return [
        {"key": "zustand", "name": "Zustand", "typ": "auswahl", "pflicht": True,
         "wert": st if st in FORM_ZUSTAND else "zu_pruefen",
         "optionen": [{"wert": z, "name": hs.STATUS_TEXT.get(z, z)} for z in FORM_ZUSTAND]},
        {"key": "wieder_am", "name": "Später: wieder zeigen am", "typ": "datum", "wert": spaeter,
         "hinweis": "Nur bei „später“. Leer lassen = in 30 Tagen."},
        {"key": "notiz", "name": "Notiz", "typ": "text", "wert": notiz},
        {"key": "eigene_antwort", "name": "Eigene Antwort (statt Zustand)", "typ": "text", "wert": "",
         "hinweis": "Freier Text, z. B. „ist längst bezahlt“. Er wird gedeutet (erledigt, stimmt nicht …); "
                    "gelingt das nicht, steht der Hinweis auf „zu klären“."},
    ]


def vorschlag_id(auftrag: Any, nr: int) -> str:
    return f"{auftrag}:{nr}"


def offene_vorschlaege(auftraege: list[dict[str, Any]] | None) -> list[tuple[dict[str, Any], int, dict[str, Any]]]:
    """(Rückfrage, Nummer, Vorschlag) für alle Vorschläge, die weder übernommen noch abgelehnt sind (ab 1.36.0)."""
    aus = []
    for a in auftraege or []:
        if not a.get("antwort"):
            continue
        for nr, v in enumerate(a.get("vorschlaege") or []):
            if isinstance(v, dict) and not v.get("uebernommen") and not v.get("abgelehnt"):
                aus.append((a, nr, v))
    return aus


def vorschlag_eintrag(auftrag: dict[str, Any], nr: int, v: dict[str, Any], heute: str) -> dict[str, Any]:
    frage = str(auftrag.get("text") or "").strip()
    antwort = str(auftrag.get("antwort") or "").strip()
    return {
        "id": vorschlag_id(auftrag.get("id"), nr), "datum": str(auftrag.get("beendet") or heute)[:10],
        "titel": str(v.get("text") or "Vorschlag von Claude"), "unter": "Vorschlag von Claude",
        "hinweis": "\n".join(x for x in (f"Deine Frage: {frage[:300]}" if frage else "",
                                         f"Claude: {antwort[:900]}{'…' if len(antwort) > 900 else ''}" if antwort else "",
                                         f"Dazu: {v['notiz']}" if v.get("notiz") else "") if x),
        "aktionen": [{"key": "uebernehmen", "name": "Übernehmen", "icon": "mdi:check", "haupt": True},
                     {"key": "nicht", "name": "Nicht übernehmen", "icon": "mdi:close"}],
    }


def vorschlag_ziele(befunde: list[dict[str, Any]] | None,
                    auftraege: list[dict[str, Any]] | None) -> dict[str, dict[str, str] | None]:
    """Wohin die Karte von einem offenen Vorschlag springt: {Kennung: {gruppe, id}} – None = entfällt (der Befund dazu
    ist schon beantwortet). Regel „jedes Thema nur einmal“: Ein Vorschlag zu einem offenen Befund ist dort eine
    zusätzliche Antwort und steht nicht noch einmal unter ``vorschlaege``."""
    stand = {str(b.get("id")): bool(b.get("offen", True)) for b in befunde or [] if b.get("id")}
    aus: dict[str, dict[str, str] | None] = {}
    for a, nr, v in offene_vorschlaege(auftraege):
        vid = vorschlag_id(a.get("id"), nr)
        bid = str(v.get("befund")) if v.get("art") == "befund" else ""
        if bid in stand:
            aus[vid] = {"gruppe": GRUPPE_PRUEFUNG, "id": bid} if stand[bid] else None
        else:
            aus[vid] = {"gruppe": GRUPPE_VORSCHLAEGE, "id": vid}
    return aus


def befund_eintrag(b: dict[str, Any], namen: dict[str, str], heute: str,
                   vorschlaege: list[tuple[dict[str, Any], int, dict[str, Any]]] | None = None,
                   personen: list[dict[str, Any]] | None = None) -> tuple[dict[str, Any], bool]:
    """Ein Befund als Eintrag – (eintrag, offen). ``vorschlaege``: Claudes offene Vorschläge zu diesem Befund."""
    a = b.get("antwort") or {}
    st = str(a.get("status") or "offen")
    unter = [SCHWERE_NAME.get(b.get("schwere"), "Hinweis"),
             ", ".join(dict.fromkeys(namen[v] for v in b.get("vertraege") or [] if namen.get(v)))]  # gleiche Namen einmal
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
    elif b.get("regel") == "daten_person":  # ab 1.41.0: hier antworten statt „in der Karte zuordnen“
        akt += [{"key": f"person:{p['id']}", "name": p["name"], "icon": "mdi:account-outline"} for p in personen or []]
    elif b.get("regel") in ("daten_unbestaetigt", "daten_status"):
        akt.append({"key": "status:aktiv", "name": "Ja, der Vertrag läuft", "icon": "mdi:play-circle-outline"})
        akt.append({"key": "status:beendet", "icon": "mdi:file-document-remove-outline",
                    "name": "Nicht abgeschlossen" if b["regel"] == "daten_unbestaetigt" else "Ist beendet"})
    elif b.get("regel") == "ohne_vertrag":
        akt.append({"key": "hochladen", "name": "Dokument hochladen", "icon": "mdi:upload", "art": "hochladen"})
        akt.append({"key": "nicht_aufnehmen", "name": "Nicht aufnehmen", "icon": "mdi:close-circle-outline"})
    for auftrag, nr, v in vorschlaege or []:  # ab 1.36.0
        akt.append({"key": f"vorschlag:{vorschlag_id(auftrag.get('id'), nr)}", "icon": "mdi:lightbulb-on-outline",
                    "name": f"Claudes Vorschlag: {str(v.get('text') or '')[:120]}"})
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
    eigen = " ".join(str(werte.get("eigene_antwort") or "").split())[:60]
    if eigen:  # eigene Antwort geht vor dem Zustand
        return {"antwort": "eigen:" + eigen, "spaeter": str(werte.get("wieder_am") or "").strip()[:10] or None,
                "notiz": str(werte.get("notiz") or "").strip() or None}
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
                            if uebersicht else "\nDas Dokument steht direkt hier („Dokument anzeigen“)."),
        **datei_felder(dk),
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


def gruppen(ergebnis: dict[str, Any] | None, heute: str, mit_verworfen: bool = False,
            auftraege: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    erg = ergebnis or {}
    vertraege = erg.get("vertraege") or []
    je_id = {v["id"]: v for v in vertraege}
    namen = {v["id"]: str(v.get("name") or "") for v in vertraege}
    befunde = (erg.get("pruefung") or {}).get("befunde") or []
    offen_b: list[dict[str, Any]] = []
    zu_b: list[dict[str, Any]] = []
    rang = {"hoch": 0, "mittel": 1}
    vorschl = offene_vorschlaege(auftraege)
    ziele = vorschlag_ziele(befunde, auftraege)
    je_befund: dict[str, list] = {}
    for x in vorschl:
        if x[2].get("art") == "befund":
            je_befund.setdefault(str(x[2].get("befund")), []).append(x)
    for b in sorted(befunde, key=lambda x: rang.get(x.get("schwere"), 2)):
        e, offen = befund_eintrag(b, namen, heute, je_befund.get(str(b.get("id"))), erg.get("personen"))
        if offen:
            e.update(befund_belege(b, erg))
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
                 "Unter jedem Befund stehen die Vertragsdaten, die Dokumente zum Öffnen, Zahlungen und Quellen.\n"
                 "Fehlt eine Zahlung, gibt es zusätzlich „Läuft noch“ und „Ist beendet“.\n"
                 "Abgeschlossenes verschwindet hier, im Reiter „Prüfung“ und am Vertrag; „Wieder öffnen“ holt es zurück.",
         "leer": "Keine offenen Befunde.", "eintraege": offen_b, "verworfen": zu_b if mit_verworfen else []},
        {"key": GRUPPE_DOKUMENTE, "titel": "Versicherungen & Verträge: Dokumente", "icon": "mdi:folder-open-outline",
         "text": "Dokumente, die noch zu keinem Vertrag gehören (Reiter „Dokumente“).\n"
                 "Vertrag wählen oder ignorieren. Eine Zuordnung später ändern geht weiter in der Karte.",
         "leer": "Alle Dokumente sind zugeordnet.", "eintraege": doks, "verworfen": []},
        {"key": GRUPPE_VORSCHLAEGE, "titel": "Versicherungen & Verträge: Vorschläge von Claude",
         "icon": "mdi:lightbulb-on-outline",
         "text": "Vorschläge aus Claudes Antworten auf deine Rückfragen: Angaben am Vertrag, Zuordnung eines Dokuments.\n"
                 "„Übernehmen“ trägt den Vorschlag ein; „Nicht übernehmen“ lässt alles, wie es ist.\n"
                 "Ein Vorschlag zu einem offenen Befund steht oben an diesem Befund, nicht hier.",
         "leer": "Keine offenen Vorschläge.",
         "eintraege": [vorschlag_eintrag(a, nr, v, heute) for a, nr, v in vorschl
                       if (ziele.get(vorschlag_id(a.get("id"), nr)) or {}).get("gruppe") == GRUPPE_VORSCHLAEGE],
         "verworfen": []},
    ]


def dokument_zu_kennung(ergebnis: dict[str, Any] | None, eid: str) -> dict[str, Any] | None:
    return next((dk for dk in (ergebnis or {}).get("dokumente") or [] if kennung(dk.get("schluessel")) == eid), None)
