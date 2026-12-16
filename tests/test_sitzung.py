"""Ablauf ohne Fenster: Rückfragen, Entscheidungen, Protokoll, Zwischenstand."""

import json
import unittest

from kontaktbereinigung.sitzung import Art, Sitzung, ZwischenstandUngueltig
from tests.hilfen import BEISPIELDATEN, OrdnerTest, csv_bytes


def oeffnen(name: str = "beispiel.csv") -> Sitzung:
    return Sitzung.oeffnen(BEISPIELDATEN / name, uhr=lambda: "2026-01-31 14:15:00")


def alle_beantworten(sitzung: Sitzung) -> None:
    """Vorschlag übernehmen, sonst Feld leeren."""
    sitzung.zur_ersten_offenen()
    while sitzung.aktuelle is not None:
        if sitzung.aktuelle.vorschlag:
            assert sitzung.uebernehmen(sitzung.aktuelle.vorschlag).ok
        else:
            sitzung.leeren()


class Pruefen(unittest.TestCase):
    def test_anzahlen(self):
        s = oeffnen()
        self.assertEqual(len(s.automatisch), 11)
        self.assertEqual(len(s.rueckfragen), 12)
        self.assertEqual(s.offene, 12)

    def test_reihenfolge_und_angaben(self):
        s = oeffnen()
        erste = s.rueckfragen[0]
        self.assertEqual((erste.zeile, erste.spalte, erste.pnr, erste.name), (4, "Sorgebe_Email", "00108", "Weiß, Ömer"))
        self.assertEqual(erste.alt, "name@example,org")
        self.assertEqual(erste.vorbelegung, "name@example.org")
        ohne_vorschlag = next(r for r in s.rueckfragen if r.vorschlag is None)
        self.assertEqual(ohne_vorschlag.vorbelegung, ohne_vorschlag.alt)
        schluessel = [(r.zeile, r.spalte) for r in s.rueckfragen]
        self.assertEqual(len(schluessel), len(set(schluessel)))

    def test_werte_ohne_aenderung_werden_nicht_erfasst(self):
        s = oeffnen()
        zeilen = {b.zeile for b in s.automatisch + s.rueckfragen}
        self.assertNotIn(11, zeilen, "Zeile 11 ist bereits sauber")
        self.assertNotIn(10, zeilen, "leere Felder sind in Ordnung")


class Rueckfragen(unittest.TestCase):
    def test_ungueltige_eingabe_bleibt_stehen(self):
        s = oeffnen()
        ergebnis = s.uebernehmen("immer@noch@falsch")
        self.assertFalse(ergebnis.ok)
        self.assertEqual(s.position, 0)
        self.assertIsNone(s.rueckfragen[0].entscheidung)

    def test_eingabe_wird_nach_denselben_regeln_bereinigt(self):
        s = oeffnen()
        while s.aktuelle.spalte == "Sorgebe_Email":
            s.leeren()
        befund = s.aktuelle
        self.assertTrue(s.uebernehmen(" 0170 / 123 45 67 ").ok)
        self.assertEqual(befund.entscheidung.neu, "+491701234567")
        self.assertEqual(befund.entscheidung.art, Art.KORRIGIERT)

    def test_getrennte_nullen_werden_auch_bei_eingabe_abgelehnt(self):
        s = oeffnen()
        while s.aktuelle.spalte == "Sorgebe_Email":
            s.leeren()
        position = s.position
        ergebnis = s.uebernehmen("0 0421 123456")
        self.assertFalse(ergebnis.ok)
        self.assertEqual(s.position, position)
        self.assertIsNone(s.aktuelle.entscheidung)

    def test_email_eingabe_wird_getrimmt(self):
        s = oeffnen()
        befund = s.aktuelle
        self.assertTrue(s.uebernehmen("  neu@example.org ").ok)
        self.assertEqual(befund.entscheidung.neu, "neu@example.org")

    def test_leere_eingabe_heisst_geleert(self):
        s = oeffnen()
        befund = s.aktuelle
        self.assertTrue(s.uebernehmen("").ok)
        self.assertEqual(befund.entscheidung.art, Art.GELEERT)

    def test_unveraendert_lassen_behaelt_wert_exakt(self):
        s = oeffnen()
        befund = s.aktuelle
        s.unveraendert_lassen()
        self.assertEqual(befund.entscheidung.art, Art.UNVERAENDERT)
        self.assertEqual(befund.entscheidung.neu, befund.alt)
        self.assertNotIn((befund.index, befund.spalte), s.neue_werte())

    def test_zurueck_und_neu_entscheiden(self):
        s = oeffnen()
        s.leeren()
        s.leeren()
        s.leeren()
        self.assertEqual(s.position, 3)
        self.assertTrue(s.zurueck())
        self.assertTrue(s.zurueck())
        self.assertEqual(s.position, 1)
        self.assertEqual(s.aktuelle.vorbelegung, "", "bisherige Entscheidung wird angezeigt")
        s.unveraendert_lassen()
        self.assertEqual(s.rueckfragen[1].entscheidung.art, Art.UNVERAENDERT)
        self.assertEqual(s.position, 3, "weiter bei der nächsten offenen Rückfrage")
        s.position = 0
        self.assertFalse(s.zurueck())

    def test_ende_der_rueckfragen(self):
        s = oeffnen()
        alle_beantworten(s)
        self.assertIsNone(s.aktuelle)
        self.assertTrue(s.fertig)
        self.assertTrue(s.zurueck())
        self.assertEqual(s.position, len(s.rueckfragen) - 1)

    def test_ergebnis_erst_wenn_alles_entschieden(self):
        s = oeffnen()
        with self.assertRaises(ValueError):
            s.ergebnis_bytes()


class Protokoll(unittest.TestCase):
    def test_arten(self):
        s = oeffnen()
        s.uebernehmen(s.aktuelle.vorschlag)  # korrigiert
        s.leeren()  # geleert
        s.unveraendert_lassen()  # unverändert gelassen
        alle_beantworten(s)
        eintraege = s.protokoll()
        arten = {e.art for e in eintraege}
        self.assertEqual(arten, {Art.AUTOMATISCH, Art.KORRIGIERT, Art.GELEERT, Art.UNVERAENDERT})
        self.assertEqual(len(eintraege), 11 + 12)
        self.assertEqual([(e.zeile, e.spalte) for e in eintraege][:3], [
            (2, "Sorgebe_Telefon"), (2, "Sorgebe_Mobil"), (3, "Sorgebe_Email"),
        ])
        unveraendert = next(e for e in eintraege if e.art == Art.UNVERAENDERT)
        self.assertEqual(unveraendert.alt, unveraendert.neu)

    def test_anzahlen(self):
        s = oeffnen()
        s.unveraendert_lassen()
        alle_beantworten(s)
        anzahl = s.anzahlen()
        self.assertEqual(anzahl[Art.AUTOMATISCH], 11)
        self.assertEqual(anzahl[Art.UNVERAENDERT], 1)
        self.assertEqual(anzahl[Art.KORRIGIERT] + anzahl[Art.GELEERT], 11)
        self.assertEqual(anzahl["offen"], 0)


class Zwischenstand(OrdnerTest):
    def test_entscheidungen_bleiben_erhalten(self):
        s = oeffnen()
        s.uebernehmen(s.aktuelle.vorschlag)
        s.unveraendert_lassen()
        s.leeren()
        self.assertTrue(s.uebernehmen("0421 999999").ok)
        vorher = {(r.zeile, r.spalte): (r.entscheidung.art, r.entscheidung.neu) for r in s.rueckfragen if r.entscheidung}
        daten = json.loads(json.dumps(s.zwischenstand()))

        neu = oeffnen()
        self.assertEqual(neu.zwischenstand_anwenden(daten), 4)
        nachher = {(r.zeile, r.spalte): (r.entscheidung.art, r.entscheidung.neu) for r in neu.rueckfragen if r.entscheidung}
        self.assertEqual(nachher, vorher)
        self.assertEqual(neu.position, 4, "weiter bei der ersten offenen Rückfrage")

    def test_andere_datei_wird_abgelehnt(self):
        s = oeffnen()
        s.leeren()
        daten = s.zwischenstand()
        andere = Sitzung.oeffnen(self.datei(csv_bytes([["1", "A", "B", "x", "", "", ""]])))
        self.assertFalse(andere.zwischenstand_passt(daten))
        with self.assertRaises(ZwischenstandUngueltig):
            andere.zwischenstand_anwenden(daten)

    def test_unpassende_eintraege_werden_uebergangen(self):
        s = oeffnen()
        daten = s.zwischenstand()
        daten["entscheidungen"] = [
            {"zeile": 4, "spalte": "Sorgebe_Email", "art": Art.KORRIGIERT, "neu": "kaputt@", "zeitpunkt": "x"},
            {"zeile": 99, "spalte": "Sorgebe_Email", "art": Art.GELEERT, "neu": "", "zeitpunkt": "x"},
            {"zeile": 5, "spalte": "Sorgebe_Email", "art": "erfunden", "neu": "", "zeitpunkt": "x"},
            {"zeile": "kaputt"},
            {"zeile": 6, "spalte": "Sorgebe_Email", "art": Art.GELEERT, "neu": "", "zeitpunkt": "x"},
        ]
        self.assertEqual(s.zwischenstand_anwenden(daten), 1)


if __name__ == "__main__":
    unittest.main()
