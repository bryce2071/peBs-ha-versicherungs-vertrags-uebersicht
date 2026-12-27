"""Befunde abhaken wie „Zu tun“ im peBs Assistenten (ab 1.30.0) – erfundene Antworten."""

from __future__ import annotations

from custom_components.pebs_versicherungen import hinweise as hs
from custom_components.pebs_versicherungen import verbund

HEUTE = "2026-12-27"
ZEIT = "2026-12-27T18:00:00+01:00"


def test_alte_antworten_und_vorschlaege_von_claude():
    # „Ist so gewollt“ = nichts zu tun, „Habe ich geändert“ = erledigt – auch als Vorschlag von Claude
    assert hs.status_sauber("gewollt") == "hat_sich_erledigt" and hs.status_sauber("geaendert") == "erledigt"
    assert hs.antwort_neu("gewollt", None, HEUTE, ZEIT) == {"status": "hat_sich_erledigt", "zeit": ZEIT, "von": "hand"}
    alt = {"a": {"art": "gewollt", "notiz": "Läuft noch", "zeit": ZEIT}, "b": {"art": "geaendert", "notiz": "", "zeit": ZEIT},
           "c": {"art": "notiz", "notiz": "merken", "zeit": ZEIT},
           "d": {"art": "gewollt", "notiz": "In X ignoriert", "zeit": ZEIT, "verbund": {"von": "x", "status": "ignoriert"}}}
    assert hs.umstellen(alt) == 4
    assert alt["a"] == {"status": "hat_sich_erledigt", "notiz": "Läuft noch", "zeit": ZEIT}
    assert alt["b"]["status"] == "erledigt" and alt["c"]["status"] == "offen" and alt["d"]["status"] == "ignoriert"


def test_stand_im_verbund():
    def s(a):
        return verbund.status({"antwort": a}, HEUTE)
    assert s(None) == "offen" and s({"status": "zu_klaeren"}) == "offen"
    assert s({"status": "hat_sich_erledigt"}) == "erledigt" and s({"status": "abgelehnt"}) == "ignoriert"
    assert s({"status": "offen", "spaeter": "2027-03-01"}) == "spaeter"
    assert s({"art": "geaendert"}) == "erledigt"  # altes Format
    # mit Stand (so steht es am Befund)
    assert verbund.status({"antwort": hs.stand({"status": "ignoriert"}, HEUTE)}) == "ignoriert"
