"""peBs-Verbund (ab 1.25.0): Befunde für die Zentrale im peBs Assistenten – erfundene Verträge."""

import ast
import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from custom_components.pebs_versicherungen import verbund

VERTRAG = {"id": "v1", "name": "Muster KV", "versicherer": "Muster Versicherung AG", "nummer": "KV 123-456 789",
           "nummern": ["KV123456789", "999 000 111"], "jahresbeitrag": 1200.0, "status": "aktiv",
           "dokumente": [{"schluessel": "paperless:41"}, {"schluessel": "drive:/Versicherungen/x.pdf"}]}


def test_bezuege_und_eintraege():
    assert verbund.vertrag_bezuege(VERTRAG) == ["vertragsnr:KV123456789", "vertragsnr:999000111", "paperless:41",
                                                "haendler:muster versicherung ag"]
    b = {"id": "preis:v1:2026-04-01", "regel": "preis", "schwere": "mittel", "titel": "Muster KV: Beitrag +12 %",
         "text": "Der Jahresbeitrag stieg …", "vertraege": ["v1"], "aenderung": {"bis": "2026-04-01"}}
    b["bezuege"] = verbund.befund_bezuege(b, {"v1": VERTRAG})
    e = verbund.eintraege([b], {"v1": VERTRAG})[0]
    assert e["thema"] == "preiserhoehung" and e["status"] == "offen" and e["datum"] == "2026-04-01"
    assert e["link"]["parameter"] == {"pebs_befund": "preis:v1:2026-04-01"}
    assert e["schluessel"] == verbund.wg_schluessel(verbund.QUELLE_NAME, "befund:preis:v1:2026-04-01")
    assert verbund.wg_schluessel("peBs Kontoauszüge", "hinweis:neu:777e94a5") == "w1hgpxyn"  # wie in den Karten
    # Antworten: gewollt/geändert = erledigt, Notiz = offen, aus der Zentrale „ignoriert“ bleibt ignoriert
    assert verbund.status({**b, "antwort": {"art": "gewollt"}}) == "erledigt"
    assert verbund.status({**b, "antwort": {"art": "notiz"}}) == "offen"
    assert verbund.status({**b, "antwort": {"art": "gewollt", "verbund": {"status": "ignoriert"}}}) == "ignoriert"
    # andere Regeln behalten ihren Namen als Thema
    assert verbund.eintraege([{**b, "regel": "zahlung"}], {})[0]["thema"] == "zahlung"


def test_suchen():
    t = verbund.suchen([VERTRAG], ["vertragsnr:kv-123 456 789", "paperless:41", "buchung:x"])
    assert [x["id"] for x in t] == ["v1"] and t[0]["link"]["parameter"] == {"pebs_vertrag": "v1"}
    assert "1200,00 € im Jahr" in t[0]["text"] and t[0]["bezug"] == "vertragsnr:kv-123 456 789"
    assert verbund.suchen([VERTRAG], ["paperless:42", "vertragsnr:1"]) == []


def _methode(name):
    """Eine Methode des Koordinators ohne Home Assistant (nur sie wird übersetzt)."""
    pfad = Path(verbund.__file__).with_name("koordinator.py")
    baum = ast.parse(pfad.read_text(encoding="utf-8"))
    knoten = next(n for n in ast.walk(baum) if isinstance(n, ast.AsyncFunctionDef) and n.name == name)
    raum = {"verbund": verbund, "Any": Any}
    exec(compile(ast.Module([knoten], []), str(pfad), "exec"), raum)  # noqa: S102 – eigener Quelltext
    return raum[name]


def test_korrektur():
    """Ab 1.28.0: im peBs Assistenten „Keine Versicherung“, anderer Vertrag, Rückgängig."""
    vertraege = [{"id": "v1", "name": "Hausrat", "dokumente": [{"schluessel": "paperless:5"}]},
                 {"id": "v2", "name": "Alt", "status": "beendet", "dokumente": []}]

    async def zuordnen(dokument, vid):
        if vid:
            u.daten["eingaben"]["zuordnung"][dokument] = vid
        else:
            u.daten["eingaben"]["zuordnung"].pop(dokument, None)

    u = SimpleNamespace(daten={"belege": {"paperless:5": {"relevant": True}}, "eingaben": {"zuordnung": {}}},
                        ergebnis={"vertraege": vertraege}, async_dokument_zuordnen=zuordnen)
    los = lambda **d: asyncio.run(_methode("async_verbund_korrektur")(u, d))  # noqa: E731
    [p] = los(paperless_id=5)["posten"]
    assert p["aktuell"] == "v1" and [w["wert"] for w in p["wahl"]] == ["v1", "v2"] and not p["weg"]
    assert los(paperless_id=5, aktion="aendern", wert="v2")["ok"]
    assert los(paperless_id=5, aktion="weg")["ok"] and u.daten["eingaben"]["zuordnung"]["paperless:5"] == "ignorieren"
    assert los(paperless_id=5)["posten"][0]["weg"]
    assert los(paperless_id=5, aktion="zurueck")["ok"] and u.daten["eingaben"]["zuordnung"]["paperless:5"] == "v2"
    assert not los(paperless_id=5, aktion="aendern", wert="v9")["ok"] and not los(paperless_id=6, aktion="weg")["ok"]
