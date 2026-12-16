"""Spaltennamen mit angehängter 2 (z. B. „Sorgebe_Email2“), je nach Export."""

import csv
import io
import json

from kontaktbereinigung import speichern as sp
from kontaktbereinigung.csvdatei import CsvFehler, PFLICHTSPALTEN, lies_datei
from kontaktbereinigung.sitzung import Sitzung
from tests.hilfen import KOPF, ZEILEN, OrdnerTest, csv_bytes
from tests.test_sitzung import alle_beantworten

KOPF2 = [k + "2" if k in PFLICHTSPALTEN else k for k in KOPF]


def zweiter_satz(zeile: list[str]) -> list[str]:
    """Erfundene Daten eines zweiten Sorgeberechtigten (ohne PNr und Klasse)."""
    return [f"Zweit{zeile[1]}", zeile[2], zeile[3], zeile[4], zeile[5]]


class Einlesen(OrdnerTest):
    def test_alle_spalten_mit_2(self):
        datei = lies_datei(self.datei(csv_bytes(ZEILEN, kopf=KOPF2)))
        self.assertEqual(set(datei.spalten), {k + "2" for k in PFLICHTSPALTEN})
        self.assertEqual(datei.wert(datei.datensaetze[0], "PNr2"), "00017")

    def test_gemischt_und_ohne_rücksicht_auf_schreibweise(self):
        kopf = ["PNr", "Sorgebe_Nachname2", "sorgebe_vorname2", "Sorgebe_Email", "SORGEBE_TELEFON2", "Sorgebe_Mobil", "Klasse"]
        datei = lies_datei(self.datei(csv_bytes(ZEILEN, kopf=kopf)))
        self.assertEqual(
            set(datei.spalten),
            {"PNr", "Sorgebe_Nachname2", "Sorgebe_Vorname2", "Sorgebe_Email", "Sorgebe_Telefon2", "Sorgebe_Mobil"},
        )

    def test_fehlende_spalte_nennt_beide_varianten(self):
        kopf = [k for k in KOPF2 if k != "Sorgebe_Mobil2"]
        with self.assertRaises(CsvFehler) as fehler:
            lies_datei(self.datei(csv_bytes([z[:5] + z[6:] for z in ZEILEN], kopf=kopf)))
        self.assertIn("mit oder ohne angehängte 2", str(fehler.exception))
        self.assertIn("Sorgebe_Mobil", str(fehler.exception))

    def test_doppelte_spalte_mit_2(self):
        kopf = KOPF2 + ["Sorgebe_Email2"]
        with self.assertRaises(CsvFehler) as fehler:
            lies_datei(self.datei(csv_bytes([z + ["x"] for z in ZEILEN], kopf=kopf)))
        self.assertIn("Sorgebe_Email2", str(fehler.exception))
        self.assertIn("mehrfach", str(fehler.exception))


class NurMit2(OrdnerTest):
    def test_gleiche_pruefung_wie_ohne_2(self):
        ohne = Sitzung.oeffnen(self.datei(csv_bytes(ZEILEN), "ohne.csv"))
        mit = Sitzung.oeffnen(self.datei(csv_bytes(ZEILEN, kopf=KOPF2), "mit.csv"))
        self.assertEqual(
            [(b.zeile, b.spalte + "2", b.alt, b.automatisch, b.gruende, b.vorschlag) for b in ohne.automatisch + ohne.rueckfragen],
            [(b.zeile, b.spalte, b.alt, b.automatisch, b.gruende, b.vorschlag) for b in mit.automatisch + mit.rueckfragen],
        )
        erste = mit.rueckfragen[0]
        self.assertEqual((erste.spalte, erste.pnr, erste.name), ("Sorgebe_Email2", "00108", "Weiß, Ömer"))

    def test_speichern_und_zweiter_durchlauf(self):
        pfad = self.datei(csv_bytes(ZEILEN, "utf-8", True, kopf=KOPF2))
        sitzung = Sitzung.oeffnen(pfad)
        alle_beantworten(sitzung)
        ergebnis = sp.speichern(sitzung)
        protokoll = list(csv.reader(io.StringIO(ergebnis.protokoll.read_bytes().decode("utf-8-sig"), newline=""), delimiter=";"))
        self.assertIn(["8", "00002", "Sorgebe_Telefon2", "123456", "+49421123456", "automatisch"], [z[1:] for z in protokoll])
        self.assertEqual(pfad.read_bytes().split(b"\r\n")[0], b"\xef\xbb\xbf" + ";".join(KOPF2).encode(), "Kopfzeile unverändert")

        zweite = Sitzung.oeffnen(pfad)
        self.assertEqual(zweite.automatisch + zweite.rueckfragen, [])


class BeideVarianten(OrdnerTest):
    KOPF_BEIDE = KOPF[:6] + [k + "2" for k in PFLICHTSPALTEN[1:]] + ["Klasse"]

    def setUp(self):
        super().setUp()
        zeilen = [z[:6] + zweiter_satz(z) + [z[6]] for z in ZEILEN]
        self.pfad = self.datei(csv_bytes(zeilen, kopf=self.KOPF_BEIDE))

    def test_beide_saetze_werden_geprueft(self):
        s = Sitzung.oeffnen(self.pfad)
        self.assertEqual((len(s.automatisch), len(s.rueckfragen)), (22, 24))
        email2 = next(r for r in s.rueckfragen if r.spalte == "Sorgebe_Email2")
        self.assertEqual((email2.zeile, email2.pnr, email2.name), (4, "00108", "ZweitWeiß, Ömer"), "Name aus dem zweiten Satz")
        email1 = next(r for r in s.rueckfragen if r.spalte == "Sorgebe_Email")
        self.assertEqual(email1.name, "Weiß, Ömer")
        self.assertEqual(
            [r.spalte for r in s.rueckfragen if r.zeile == 4],
            ["Sorgebe_Email", "Sorgebe_Email2"],
            "Reihenfolge wie in der Datei",
        )

    def test_zwischenstand_unterscheidet_die_saetze(self):
        erste = Sitzung.oeffnen(self.pfad)
        erste.leeren()  # Zeile 4, Sorgebe_Email
        erste.unveraendert_lassen()  # Zeile 4, Sorgebe_Email2
        daten = json.loads(json.dumps(erste.zwischenstand()))
        zweite = Sitzung.oeffnen(self.pfad)
        self.assertEqual(zweite.zwischenstand_anwenden(daten), 2)
        entschieden = {(r.zeile, r.spalte): r.entscheidung.art for r in zweite.rueckfragen if r.entscheidung}
        self.assertEqual(entschieden, {(4, "Sorgebe_Email"): "geleert", (4, "Sorgebe_Email2"): "unverändert gelassen"})

    def test_speichern(self):
        s = Sitzung.oeffnen(self.pfad)
        alle_beantworten(s)
        sp.speichern(s)
        datei = lies_datei(self.pfad)
        satz = datei.datensaetze[0]
        self.assertEqual(datei.wert(satz, "Sorgebe_Telefon"), "+49421123456")
        self.assertEqual(datei.wert(satz, "Sorgebe_Telefon2"), "+49421123456")
        self.assertEqual(datei.wert(satz, "Sorgebe_Nachname2"), "ZweitMüller")
