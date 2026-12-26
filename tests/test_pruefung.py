"""Prüfregeln: doppelt, verzichtbar, Ratenzuschlag, Preissprung, Antworten, Sparpotenzial."""

from conftest import HEUTE

from custom_components.pebs_versicherungen import pruefung, vertraege


def _v(i, **kw):
    v = {"id": i, "name": kw.pop("name", i), "nummer": i, "status": "aktiv", "sparten": ["kfz"], "personen": [],
         "beginn": "2020-01-01", "jahresbeitrag": 400.0, "zahlweise": "jährlich", "aenderungen": [], "verlauf": [],
         "werte": {}, "art": "versicherung", "kategorie": "fahrzeug", "hauptsparte": "kfz"}
    v.update(kw)
    return v


def test_doppelte_kfz():
    vs = [_v("a", objekt="XY-AB 123", jahresbeitrag=450.0), _v("b", objekt="XY-AB 123", jahresbeitrag=390.0)]
    erg = pruefung.pruefen(vs, {}, None, None, {}, HEUTE)
    b = next(b for b in erg["befunde"] if b["regel"] == "doppelt_kfz")
    assert b["schwere"] == "hoch" and b["ersparnis"] == 390.0


def test_glas_verzichtbar_und_ratenzuschlag():
    box = _v("box", sparten=["wohngebaeude", "glas", "haftpflicht"], kategorie="haus", hauptsparte="wohngebaeude",
             zahlweise="monatlich", jahresbeitrag=1200.0,
             teile={"wohngebaeude": {"jahresbeitrag": 1020.0}, "glas": {"jahresbeitrag": 80.0},
                    "haftpflicht": {"jahresbeitrag": 100.0}})
    erg = pruefung.pruefen([box], {"wohneigentum": True}, None, None, {}, HEUTE)
    regeln = {b["regel"]: b for b in erg["befunde"]}
    assert regeln["verzichtbar"]["ersparnis"] == 80.0
    assert round(regeln["zahlweise"]["ersparnis"], 2) == round(1200 * 0.08 / 1.08, 2)


def test_preissprung_und_antwort():
    a = {"von": "2025-12-01", "bis": "2026-10-01", "alt": 400.0, "neu": 600.0, "differenz": 200.0, "prozent": 50.0,
         "prozent_pa": 60.0, "zahlweise_alt": "jährlich", "zahlweise_neu": "jährlich", "dokument": "paperless:1"}
    v = _v("k", aenderungen=[a], jahresbeitrag=600.0)
    erg = pruefung.pruefen([v], {}, None, None, {}, HEUTE)
    b = next(b for b in erg["befunde"] if b["regel"] == "preis")
    assert b["schwere"] == "hoch" and b["mehrkosten"] == 200.0
    erg2 = pruefung.pruefen([v], {}, None, None, {b["id"]: {"art": "gewollt"}}, HEUTE)
    assert not next(x for x in erg2["befunde"] if x["id"] == b["id"])["offen"]


def test_sonderkuendigung_nur_bei_der_eigenen_erhoehung():
    def a(von, bis, alt, neu):
        return {"von": von, "bis": bis, "alt": alt, "neu": neu, "differenz": neu - alt,
                "prozent": (neu / alt - 1) * 100, "zahlweise_alt": "jährlich", "zahlweise_neu": "jährlich"}

    v = _v("k", aenderungen=[a("2025-03-01", "2025-12-10", 200.0, 240.0), a("2025-12-10", "2026-12-20", 240.0, 290.0)],
           jahresbeitrag=290.0, kuendigen_bis="2027-11-30",
           sonderkuendigung={"grund": "x", "zugang_ca": "2026-12-20", "frist_bis": "2027-01-20"})
    befunde = pruefung.pruefen([v], {}, None, None, {}, "2026-12-27")["befunde"]
    alt, neu = sorted((b for b in befunde if b["regel"] == "preis"), key=lambda b: b["id"])
    assert neu["frist"] == "2027-01-20" and "20.01.2027" in neu["tipp"]
    assert alt["frist"] == "2027-11-30" and "abgelaufen" in alt["tipp"] and "20.01.2027" not in alt["tipp"]
    for b in (alt, neu):
        assert "Inflation 2025: etwa 2,2 %" in b["text"] and "0.0" not in b["text"]


def test_inflation_text():
    assert pruefung._inflation_text("2023-05-01", "2025-05-01") == " Inflation 2023 bis 2025: etwa 2,2 % pro Jahr."
    assert pruefung._inflation_text("2015-01-01", "2015-12-01") == ""


def test_sparpotenzial_je_vertrag_gedeckelt():
    rs = _v("rs", sparten=["rechtsschutz"], kategorie="haftung", hauptsparte="rechtsschutz", jahresbeitrag=650.0,
            zahlweise="vierteljährlich")
    erg = pruefung.pruefen([rs], {}, None, None, {}, HEUTE)
    summe = sum(b["ersparnis"] or 0 for b in erg["befunde"] if b["offen"])
    assert erg["sparpotenzial"] <= 650.0 and erg["sparpotenzial"] == round(min(summe, 650.0), 2)


def test_bewertung():
    v = _v("h", sparten=["haftpflicht"], hauptsparte="haftpflicht")
    assert pruefung.bewertung(v)["stufe"] == "existenziell"
    assert vertraege  # Modul geladen
