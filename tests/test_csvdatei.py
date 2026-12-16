"""Einlesen und Schreiben der CSV-Datei (Abschnitt 3 und 7)."""

import codecs
import unittest

from kontaktbereinigung.csvdatei import CsvFehler, dekodiere, lies_datei, zerlege
from tests.hilfen import BEISPIELDATEN, KOPF, ZEILEN, OrdnerTest, csv_bytes


class Kodierung(OrdnerTest):
    def test_utf8_bom_und_windows1252_mit_umlauten(self):
        for kodierung, bom, anzeige in (
            ("utf-8", False, "UTF-8"),
            ("utf-8", True, "UTF-8 mit BOM"),
            ("cp1252", False, "Windows-1252"),
        ):
            with self.subTest(anzeige=anzeige):
                rohdaten = csv_bytes(ZEILEN, kodierung, bom)
                datei = lies_datei(self.datei(rohdaten))
                self.assertEqual(datei.kodierung_anzeige, anzeige)
                namen = [(datei.wert(s, "Sorgebe_Nachname"), datei.wert(s, "Sorgebe_Vorname")) for s in datei.datensaetze]
                self.assertIn(("Weiß", "Ömer"), namen)
                self.assertIn(("Lindner", "Zoë"), namen)
                self.assertIn(("Fröhlich", "Sören"), namen)
                self.assertEqual(datei.mit_aenderungen({}), rohdaten)

    def test_beispieldateien(self):
        for name, anzeige in (
            ("beispiel.csv", "UTF-8 mit BOM"),
            ("beispiel_utf8_ohne_bom.csv", "UTF-8"),
            ("beispiel_windows1252.csv", "Windows-1252"),
        ):
            with self.subTest(name=name):
                datei = lies_datei(BEISPIELDATEN / name)
                self.assertEqual(datei.kodierung_anzeige, anzeige)
                self.assertEqual(datei.wert(datei.datensaetze[2], "Sorgebe_Vorname"), "Ömer")

    def test_unbekannte_kodierung_bricht_ab(self):
        # 0x81 ist weder gültiges UTF-8 noch in Windows-1252 belegt.
        rohdaten = csv_bytes(ZEILEN[:2], "utf-8").replace("Müller".encode(), b"M\x81ller")
        with self.assertRaises(CsvFehler) as fehler:
            dekodiere(rohdaten)
        self.assertIn("Zeile 2", str(fehler.exception))

    def test_utf16_wird_abgelehnt(self):
        rohdaten = codecs.BOM_UTF16_LE + "PNr;x\r\n".encode("utf-16-le")
        with self.assertRaises(CsvFehler) as fehler:
            dekodiere(rohdaten)
        self.assertIn("UTF-16", str(fehler.exception))

    def test_bom_mit_ungueltigem_utf8_bricht_ab(self):
        with self.assertRaises(CsvFehler):
            dekodiere(codecs.BOM_UTF8 + "Müller".encode("cp1252"))

    def test_steuerzeichen_bricht_ab(self):
        with self.assertRaises(CsvFehler):
            dekodiere(b"PNr;Name\r\n1;A\x00B\r\n")


class Aufbau(OrdnerTest):
    def test_spalten_ueber_namen_gefunden(self):
        kopf = ["Klasse", "Sorgebe_Mobil", "Sorgebe_Email", "PNr", "Sorgebe_Telefon", "Sorgebe_Vorname", "Sorgebe_Nachname"]
        zeile = ["5a", "0170 1234567", "a@example.org", "007", "0421 123456", "Anna", "Muster"]
        datei = lies_datei(self.datei(csv_bytes([zeile], kopf=kopf)))
        satz = datei.datensaetze[0]
        self.assertEqual(datei.wert(satz, "PNr"), "007")
        self.assertEqual(datei.wert(satz, "Sorgebe_Mobil"), "0170 1234567")
        self.assertEqual(datei.wert(satz, "Sorgebe_Nachname"), "Muster")

    def test_fehlende_spalte_bricht_ab(self):
        kopf = [k for k in KOPF if k != "Sorgebe_Mobil"]
        with self.assertRaises(CsvFehler) as fehler:
            lies_datei(self.datei(csv_bytes([z[:5] + z[6:] for z in ZEILEN], kopf=kopf)))
        self.assertIn("Sorgebe_Mobil", str(fehler.exception))

    def test_doppelte_spalte_bricht_ab(self):
        kopf = KOPF + ["PNr"]
        with self.assertRaises(CsvFehler) as fehler:
            lies_datei(self.datei(csv_bytes([z + ["1"] for z in ZEILEN], kopf=kopf)))
        self.assertIn("mehrfach", str(fehler.exception))

    def test_komma_statt_semikolon(self):
        with self.assertRaises(CsvFehler) as fehler:
            lies_datei(self.datei(b"PNr,Sorgebe_Nachname,Sorgebe_Vorname\r\n1,A,B\r\n"))
        self.assertIn("nicht mit Semikolon", str(fehler.exception))

    def test_falsche_spaltenzahl_meldet_zeilen_ohne_werte(self):
        text = csv_bytes(ZEILEN[:4]).decode()
        zeilen = text.split("\r\n")
        zeilen[2] += ";GEHEIM-ZUSATZ"
        zeilen[4] = zeilen[4].rsplit(";", 1)[0]
        pfad = self.datei("\r\n".join(zeilen).encode())
        vorher = pfad.read_bytes()
        with self.assertRaises(CsvFehler) as fehler:
            lies_datei(pfad)
        meldung = str(fehler.exception)
        self.assertIn("Zeilen 3, 5", meldung)
        self.assertNotIn("GEHEIM", meldung)
        self.assertNotIn("Schäfer", meldung)
        self.assertEqual(pfad.read_bytes(), vorher, "Datei bleibt unverändert")

    def test_viele_fehlerhafte_zeilen_werden_gekuerzt(self):
        zeilen = [["1", "A"]] * 30
        with self.assertRaises(CsvFehler) as fehler:
            lies_datei(self.datei(csv_bytes(zeilen)))
        self.assertIn("und 10 weitere", str(fehler.exception))

    def test_leere_zeilen_bleiben_erhalten(self):
        rohdaten = csv_bytes(ZEILEN[:2]) + b"\r\n" + csv_bytes(ZEILEN[2:3]).split(b"\r\n", 1)[1]
        datei = lies_datei(self.datei(rohdaten))
        self.assertEqual([s.leer for s in datei.datensaetze], [False, False, True, False])
        self.assertEqual(datei.datensaetze[3].zeile, 5)
        self.assertEqual(datei.mit_aenderungen({}), rohdaten)

    def test_alle_werte_bleiben_text(self):
        zeile = ["000123", "Nachname", "Vorname", "", "", "", "0012"]
        datei = lies_datei(self.datei(csv_bytes([zeile])))
        self.assertEqual(datei.wert(datei.datensaetze[0], "PNr"), "000123")


class Zerlegen(unittest.TestCase):
    def test_anfuehrungszeichen(self):
        text = 'a;"b;c";"d ""e""";"f\r\ng"\r\nh;;""\r\n'
        saetze = zerlege(text)
        self.assertEqual([f.wert for f in saetze[0].felder], ["a", "b;c", 'd "e"', "f\r\ng"])
        self.assertEqual([f.wert for f in saetze[1].felder], ["h", "", ""])
        self.assertEqual(saetze[1].zeile, 2)

    def test_letzte_zeile_ohne_zeilenende(self):
        saetze = zerlege("a;b\nc;d")
        self.assertEqual([[f.wert for f in s.felder] for s in saetze], [["a", "b"], ["c", "d"]])

    def test_zeilenenden_lf_und_cr(self):
        for ende in ("\n", "\r", "\r\n"):
            with self.subTest(ende=repr(ende)):
                saetze = zerlege(f"a;b{ende}c;d{ende}")
                self.assertEqual(len(saetze), 2)

    def test_nicht_geschlossenes_anfuehrungszeichen(self):
        with self.assertRaises(CsvFehler) as fehler:
            zerlege('a;b\r\nc;"d\r\n')
        self.assertIn("Zeile 2", str(fehler.exception))

    def test_text_nach_anfuehrungszeichen(self):
        with self.assertRaises(CsvFehler):
            zerlege('a;"b"c\r\n')


class Schreiben(OrdnerTest):
    def test_nur_geaenderte_felder_werden_ersetzt(self):
        rohdaten = (
            'PNr;Sorgebe_Nachname;Sorgebe_Vorname;Sorgebe_Email;Sorgebe_Telefon;Sorgebe_Mobil;Notiz\n'
            '"00017";"Müller";Jürgen;"a@example.org";"0421 123456";0170 1234567;"x;y"\n'
            '00018;Weiß;Anna;;;;\n'
        ).encode("cp1252")
        datei = lies_datei(self.datei(rohdaten))
        neu = datei.mit_aenderungen({(0, "Sorgebe_Telefon"): "+49421123456", (0, "Sorgebe_Mobil"): "+491701234567"})
        erwartet = rohdaten.replace(b'"0421 123456"', b'"+49421123456"').replace(
            b"0170 1234567", b"+491701234567"
        )
        self.assertEqual(neu, erwartet)

    def test_wert_mit_sonderzeichen_wird_gequotet(self):
        datei = lies_datei(self.datei(csv_bytes(ZEILEN[:1])))
        neu = datei.mit_aenderungen({(0, "Sorgebe_Email"): 'a;b"c'})
        self.assertIn(b'"a;b""c"', neu)
        nochmal = lies_datei(self.datei(neu, "zwei.csv"))
        self.assertEqual(nochmal.wert(nochmal.datensaetze[0], "Sorgebe_Email"), 'a;b"c')

    def test_nicht_kodierbarer_wert(self):
        datei = lies_datei(self.datei(csv_bytes(ZEILEN[:1], "cp1252")))
        with self.assertRaises(CsvFehler) as fehler:
            datei.mit_aenderungen({(0, "Sorgebe_Email"): "₽"})
        self.assertIn("Zeile 2", str(fehler.exception))


if __name__ == "__main__":
    unittest.main()
