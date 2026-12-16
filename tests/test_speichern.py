"""Speichern, Backup, Protokoll und Zwischenstand (Abschnitt 7)."""

import codecs
import csv
import io
import os
import re
import unittest
from datetime import datetime
from unittest import mock

from kontaktbereinigung import speichern as sp
from kontaktbereinigung.csvdatei import lies_datei
from kontaktbereinigung.sitzung import Art, Sitzung
from tests.hilfen import SAUBERE_ZEILEN, ZEILEN, OrdnerTest, csv_bytes
from tests.test_sitzung import alle_beantworten

ZEIT = datetime(2026, 1, 31, 14, 15, 0)


class Speichern(OrdnerTest):
    def bereinigen(self, pfad):
        sitzung = Sitzung.oeffnen(pfad)
        alle_beantworten(sitzung)
        return sitzung, sp.speichern(sitzung, ZEIT)

    def test_dateien_und_namen(self):
        pfad = self.beispiel("beispiel.csv")
        _, ergebnis = self.bereinigen(pfad)
        self.assertEqual(ergebnis.ergebnis, pfad)
        self.assertEqual(ergebnis.backup.name, "daten_backup_2026-01-31_141500.csv")
        self.assertEqual(ergebnis.protokoll.name, "daten_protokoll_2026-01-31_141500.csv")
        self.assertEqual(
            self.dateien(),
            ["daten.csv", "daten_backup_2026-01-31_141500.csv", "daten_protokoll_2026-01-31_141500.csv"],
        )

    def test_backup_ist_byteweise_identisch(self):
        for name in ("beispiel.csv", "beispiel_windows1252.csv", "beispiel_utf8_ohne_bom.csv"):
            with self.subTest(name=name):
                pfad = self.beispiel(name, f"x_{name}")
                original = pfad.read_bytes()
                _, ergebnis = self.bereinigen(pfad)
                self.assertEqual(ergebnis.backup.read_bytes(), original)
                self.assertNotEqual(pfad.read_bytes(), original)

    def test_ergebnis_inhalt(self):
        pfad = self.beispiel("beispiel_windows1252.csv")
        self.bereinigen(pfad)
        datei = lies_datei(pfad)
        self.assertEqual(datei.kodierung, "cp1252", "Kodierung bleibt")
        self.assertFalse(datei.bom)
        werte = {(datei.wert(s, "PNr"), spalte): datei.wert(s, spalte) for s in datei.datensaetze for spalte in datei.spalten}
        self.assertEqual(werte[("00017", "Sorgebe_Telefon")], "+49421123456")
        self.assertEqual(werte[("00042", "Sorgebe_Email")], "anna.schaefer@example.org")
        self.assertEqual(werte[("01234", "Sorgebe_Mobil")], "+491701234567")
        self.assertEqual(werte[("00003", "Sorgebe_Mobil")], "", "ohne Vorschlag geleert")
        self.assertEqual(werte[("00003", "Sorgebe_Vorname")], "Zoë")
        self.assertEqual([datei.wert(s, "PNr") for s in datei.datensaetze], [z[0] for z in ZEILEN])
        self.assertTrue(pfad.read_bytes().endswith(b"\r\n"))

    def test_fuehrende_nullen_in_pnr_bleiben(self):
        pfad = self.beispiel("beispiel.csv")
        self.bereinigen(pfad)
        inhalt = pfad.read_bytes().decode("utf-8-sig")
        for pnr in ("00017", "00042", "00108", "01234", "00001", "00123"):
            self.assertIn("\r\n" + pnr + ";", inhalt)

    def test_kodierung_bom_und_zeilenenden_bleiben(self):
        for kodierung, bom, ende in (("utf-8", True, "\r\n"), ("utf-8", False, "\n"), ("cp1252", False, "\r\n")):
            with self.subTest(kodierung=kodierung, bom=bom, ende=repr(ende)):
                original = csv_bytes(ZEILEN, kodierung, bom, ende)
                pfad = self.datei(original, f"d_{kodierung}_{bom}_{len(ende)}.csv")
                self.bereinigen(pfad)
                neu = pfad.read_bytes()
                self.assertEqual(neu.startswith(codecs.BOM_UTF8), bom)
                text = neu.decode(kodierung)
                self.assertEqual(text.count(ende), len(ZEILEN) + 1)
                if ende == "\n":
                    self.assertNotIn("\r", text)
                self.assertIn("Weiß;Ömer", text)

    def test_unbearbeitete_zeilen_bleiben_identisch(self):
        pfad = self.beispiel("beispiel.csv")
        vorher = pfad.read_bytes().split(b"\r\n")
        self.bereinigen(pfad)
        nachher = pfad.read_bytes().split(b"\r\n")
        self.assertEqual(len(vorher), len(nachher))
        self.assertEqual(vorher[0], nachher[0], "Kopfzeile")
        self.assertEqual(vorher[10], nachher[10], "Zeile ohne Änderungsbedarf")
        self.assertEqual(vorher[11], nachher[11], "bereits saubere Zeile")

    def test_datei_ohne_aenderungsbedarf_bleibt_identisch(self):
        pfad = self.beispiel("beispiel_sauber.csv")
        original = pfad.read_bytes()
        sitzung = Sitzung.oeffnen(pfad)
        self.assertEqual((len(sitzung.automatisch), len(sitzung.rueckfragen)), (0, 0))
        ergebnis = sp.speichern(sitzung, ZEIT)
        self.assertEqual(pfad.read_bytes(), original)
        protokoll = ergebnis.protokoll.read_bytes().decode("utf-8-sig")
        self.assertEqual(protokoll, "Zeitpunkt;Zeile;PNr;Spalte;Alt;Neu;Art\r\n")

    def test_zweiter_durchlauf_aendert_nichts(self):
        for name in ("beispiel.csv", "beispiel_windows1252.csv", "beispiel_utf8_ohne_bom.csv"):
            with self.subTest(name=name):
                pfad = self.beispiel(name, f"zwei_{name}")
                self.bereinigen(pfad)
                bereinigt = pfad.read_bytes()
                zweite = Sitzung.oeffnen(pfad)
                self.assertEqual(zweite.automatisch, [])
                self.assertEqual(zweite.rueckfragen, [])
                sp.speichern(zweite, datetime(2026, 2, 1, 9, 0, 0))
                self.assertEqual(pfad.read_bytes(), bereinigt)

    def test_protokoll(self):
        pfad = self.beispiel("beispiel.csv")
        sitzung = Sitzung.oeffnen(pfad, uhr=lambda: "2026-01-31 14:15:00")
        sitzung.unveraendert_lassen()
        alle_beantworten(sitzung)
        ergebnis = sp.speichern(sitzung, ZEIT)
        rohdaten = ergebnis.protokoll.read_bytes()
        self.assertTrue(rohdaten.startswith(codecs.BOM_UTF8))
        zeilen = list(csv.reader(io.StringIO(rohdaten.decode("utf-8-sig"), newline=""), delimiter=";"))
        self.assertEqual(zeilen[0], ["Zeitpunkt", "Zeile", "PNr", "Spalte", "Alt", "Neu", "Art"])
        self.assertEqual(zeilen[1], ["2026-01-31 14:15:00", "2", "00017", "Sorgebe_Telefon", "0421 / 123456", "+49421123456", "automatisch"])
        self.assertIn(["2026-01-31 14:15:00", "3", "00042", "Sorgebe_Email", " anna.schaefer@example.org ", "anna.schaefer@example.org", "automatisch"], zeilen)
        self.assertIn(["2026-01-31 14:15:00", "4", "00108", "Sorgebe_Email", "name@example,org", "name@example,org", "unverändert gelassen"], zeilen)
        self.assertIn(["2026-01-31 14:15:00", "9", "00003", "Sorgebe_Mobil", "1,70123E+09", "", "geleert"], zeilen)
        self.assertIn(["2026-01-31 14:15:00", "6", "01234", "Sorgebe_Telefon", "170 1234567", "+491701234567", "korrigiert"], zeilen)
        # Ein entfernter Zusatz wie „(Mutter)“ bleibt im Protokoll (und im Backup) erhalten.
        self.assertIn(["2026-01-31 14:15:00", "7", "00001", "Sorgebe_Telefon", "0170 1234567 (Mutter)", "+491701234567", "automatisch"], zeilen)
        self.assertIn(["2026-01-31 14:15:00", "8", "00002", "Sorgebe_Telefon", "123456", "+49421123456", "automatisch"], zeilen)
        self.assertEqual({z[6] for z in zeilen[1:]}, {Art.AUTOMATISCH, Art.KORRIGIERT, Art.GELEERT, Art.UNVERAENDERT})
        self.assertFalse(any(z[1] in ("10", "11") for z in zeilen[1:]), "Werte ohne Änderung nicht protokolliert")

    def test_vorhandenes_backup_wird_nicht_ueberschrieben(self):
        pfad = self.beispiel("beispiel.csv")
        fremd = self.datei(b"fremd", "daten_backup_2026-01-31_141500.csv")
        _, ergebnis = self.bereinigen(pfad)
        self.assertEqual(fremd.read_bytes(), b"fremd")
        self.assertEqual(ergebnis.backup.name, "daten_backup_2026-01-31_141500_2.csv")


class FehlerBeimSpeichern(OrdnerTest):
    def vorbereiten(self):
        pfad = self.beispiel("beispiel.csv")
        sitzung = Sitzung.oeffnen(pfad)
        alle_beantworten(sitzung)
        return pfad, pfad.read_bytes(), sitzung

    def test_fehler_beim_ersetzen_laesst_original_unversehrt(self):
        pfad, original, sitzung = self.vorbereiten()
        with mock.patch("kontaktbereinigung.speichern.os.replace", side_effect=OSError(28, "Kein Platz")):
            with self.assertRaises(sp.SpeicherFehler) as fehler:
                sp.speichern(sitzung, ZEIT)
        self.assertIn("unverändert", str(fehler.exception))
        self.assertEqual(pfad.read_bytes(), original)
        self.assertEqual(self.dateien(), ["daten.csv"], "keine Reste von Backup, Protokoll oder temporärer Datei")

    def test_fehler_beim_schreiben_der_temporaeren_datei(self):
        pfad, original, sitzung = self.vorbereiten()
        with mock.patch("kontaktbereinigung.speichern.os.fsync", side_effect=[None, None, OSError(5, "E/A-Fehler")]):
            with self.assertRaises(sp.SpeicherFehler):
                sp.speichern(sitzung, ZEIT)
        self.assertEqual(pfad.read_bytes(), original)
        self.assertEqual(self.dateien(), ["daten.csv"])

    def test_fehler_beim_protokoll(self):
        pfad, original, sitzung = self.vorbereiten()
        echt = sp._neu_schreiben
        aufrufe = []

        def neu_schreiben(ziel, daten):
            aufrufe.append(ziel)
            if len(aufrufe) == 2:
                raise OSError(13, "kaputt")
            return echt(ziel, daten)

        with mock.patch("kontaktbereinigung.speichern._neu_schreiben", side_effect=neu_schreiben):
            with self.assertRaises(sp.SpeicherFehler):
                sp.speichern(sitzung, ZEIT)
        self.assertEqual(pfad.read_bytes(), original)
        self.assertEqual(self.dateien(), ["daten.csv"])

    def test_abbruch_mitten_im_schreiben(self):
        """Auch ein harter Abbruch (z. B. Strg+C) hinterlässt keine halbe Datei."""
        pfad, original, sitzung = self.vorbereiten()
        with mock.patch("kontaktbereinigung.speichern.os.replace", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                sp.speichern(sitzung, ZEIT)
        self.assertEqual(pfad.read_bytes(), original)
        self.assertEqual(self.dateien(), ["daten.csv"])

    def test_gesperrte_datei_und_erneut_versuchen(self):
        pfad, original, sitzung = self.vorbereiten()
        with mock.patch("kontaktbereinigung.speichern.os.replace", side_effect=PermissionError(13, "gesperrt")):
            with self.assertRaises(sp.DateiGesperrt) as fehler:
                sp.speichern(sitzung, ZEIT)
        self.assertIn("Excel", str(fehler.exception))
        self.assertEqual(pfad.read_bytes(), original)
        self.assertEqual(self.dateien(), ["daten.csv"])
        # Eingaben sind noch da: erneut versuchen gelingt.
        ergebnis = sp.speichern(sitzung, ZEIT)
        self.assertEqual(ergebnis.backup.read_bytes(), original)
        self.assertNotEqual(pfad.read_bytes(), original)

    def test_gesperrt_bevor_etwas_geschrieben_wird(self):
        pfad, original, sitzung = self.vorbereiten()
        with mock.patch("kontaktbereinigung.speichern.open", side_effect=PermissionError(13, "gesperrt"), create=True):
            with self.assertRaises(sp.DateiGesperrt):
                sp.speichern(sitzung, ZEIT)
        self.assertEqual(self.dateien(), ["daten.csv"])

    def test_original_inzwischen_veraendert(self):
        pfad, original, sitzung = self.vorbereiten()
        pfad.write_bytes(original + b"\r\n")
        with self.assertRaises(sp.DateiVeraendert):
            sp.speichern(sitzung, ZEIT)
        self.assertEqual(pfad.read_bytes(), original + b"\r\n")
        self.assertEqual(self.dateien(), ["daten.csv"])

    def test_original_geloescht(self):
        pfad, _original, sitzung = self.vorbereiten()
        pfad.unlink()
        with self.assertRaises(sp.DateiVeraendert):
            sp.speichern(sitzung, ZEIT)
        self.assertEqual(self.dateien(), [])

    @unittest.skipUnless(os.name == "posix", "Dateirechte nur unter POSIX prüfbar")
    def test_dateirechte_bleiben(self):
        pfad, _original, sitzung = self.vorbereiten()
        os.chmod(pfad, 0o640)
        sp.speichern(sitzung, ZEIT)
        self.assertEqual(os.stat(pfad).st_mode & 0o777, 0o640)


class ZwischenstandDatei(OrdnerTest):
    def test_abbrechen_und_fortsetzen(self):
        pfad = self.beispiel("beispiel.csv")
        erste = Sitzung.oeffnen(pfad)
        erste.uebernehmen(erste.aktuelle.vorschlag)
        erste.unveraendert_lassen()
        erste.leeren()
        erste.zurueck()
        erste.zurueck()
        erste.leeren()  # Entscheidung geändert
        vorher = [(r.zeile, r.spalte, r.entscheidung.art, r.entscheidung.neu) for r in erste.rueckfragen if r.entscheidung]
        ziel = sp.zwischenstand_speichern(erste)
        self.assertEqual(ziel.name, "daten_zwischenstand.json")
        self.assertEqual(pfad.read_bytes(), self.beispiel_bytes(), "Original unverändert")

        zweite = Sitzung.oeffnen(pfad)
        daten = sp.zwischenstand_laden(pfad)
        self.assertTrue(zweite.zwischenstand_passt(daten))
        self.assertEqual(zweite.zwischenstand_anwenden(daten), 3)
        nachher = [(r.zeile, r.spalte, r.entscheidung.art, r.entscheidung.neu) for r in zweite.rueckfragen if r.entscheidung]
        self.assertEqual(nachher, vorher)
        self.assertEqual(vorher[1][2], Art.GELEERT)

        alle_beantworten(zweite)
        sp.speichern(zweite, ZEIT)
        self.assertFalse(sp.zwischenstand_pfad(pfad).exists(), "nach dem Speichern gelöscht")

    def beispiel_bytes(self):
        from tests.hilfen import BEISPIELDATEN

        return (BEISPIELDATEN / "beispiel.csv").read_bytes()

    def test_veraenderte_datei(self):
        pfad = self.beispiel("beispiel.csv")
        erste = Sitzung.oeffnen(pfad)
        erste.leeren()
        sp.zwischenstand_speichern(erste)
        pfad.write_bytes(pfad.read_bytes().replace(b"Lea", b"Lia"))
        zweite = Sitzung.oeffnen(pfad)
        self.assertFalse(zweite.zwischenstand_passt(sp.zwischenstand_laden(pfad)))

    def test_kein_und_beschaedigter_zwischenstand(self):
        pfad = self.beispiel("beispiel.csv")
        self.assertIsNone(sp.zwischenstand_laden(pfad))
        sp.zwischenstand_pfad(pfad).write_text("{kaputt", encoding="utf-8")
        with self.assertRaises(sp.ZwischenstandBeschaedigt):
            sp.zwischenstand_laden(pfad)

    def test_zwischenstand_enthaelt_keine_unnoetigen_daten(self):
        pfad = self.beispiel("beispiel.csv")
        s = Sitzung.oeffnen(pfad)
        s.unveraendert_lassen()
        text = sp.zwischenstand_speichern(s).read_text(encoding="utf-8")
        self.assertIn('"pruefsumme_sha256"', text)
        self.assertIn('"zeile": 4', text)
        self.assertNotIn("Weiß", text, "keine Namen im Zwischenstand")
        self.assertTrue(re.search(r'"pruefsumme_sha256": "[0-9a-f]{64}"', text))


class SaubereDatei(OrdnerTest):
    def test_saubere_zeilen_sind_wirklich_sauber(self):
        sitzung = Sitzung.oeffnen(self.datei(csv_bytes(SAUBERE_ZEILEN)))
        self.assertEqual(sitzung.automatisch + sitzung.rueckfragen, [])


if __name__ == "__main__":
    unittest.main()
