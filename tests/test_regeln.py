"""Prüf- und Bereinigungsregeln (Abschnitte 4 und 5 der Anforderung)."""

import random
import unittest
from unittest import mock

from kontaktbereinigung import regeln
from kontaktbereinigung.regeln import bereinige_telefon, ist_vollstaendig, pruefe_email, pruefe_telefon


class EmailTabelle(unittest.TestCase):
    """Tabelle aus Abschnitt 4."""

    FAELLE = {
        "name@example,org": "name@example.org",
        "name @example.org": "name@example.org",
        "name(at)example.org": "name@example.org",
        "Vorname Name <name@example.org>": "name@example.org",
        "name@example": None,
        "a@example.org, b@example.org": None,
    }

    def test_tabelle(self):
        for eingabe, vorschlag in self.FAELLE.items():
            with self.subTest(eingabe=eingabe):
                ergebnis = pruefe_email(eingabe)
                self.assertFalse(ergebnis.ok, "muss eine Rückfrage auslösen")
                self.assertEqual(ergebnis.vorschlag, vorschlag)


class Email(unittest.TestCase):
    def test_leeres_feld_ist_in_ordnung(self):
        self.assertTrue(pruefe_email("").ok)
        self.assertEqual(pruefe_email("").wert, "")

    def test_leerzeichen_am_rand_werden_entfernt(self):
        ergebnis = pruefe_email("  name@example.org \t")
        self.assertTrue(ergebnis.ok)
        self.assertEqual(ergebnis.wert, "name@example.org")

    def test_nur_leerzeichen_wird_leer(self):
        ergebnis = pruefe_email("   ")
        self.assertTrue(ergebnis.ok)
        self.assertEqual(ergebnis.wert, "")

    def test_gueltige_adressen(self):
        for adresse in [
            "name@example.org",
            "vorname.nachname@example.de",
            "Vorname.Nachname@Example.ORG",
            "a@b.co",
            "name+schule@sub.example-domain.de",
            "o'brien@example.ie",
            "x_y-z@example.travel",
            "1234@example.org",
        ]:
            with self.subTest(adresse=adresse):
                ergebnis = pruefe_email(adresse)
                self.assertTrue(ergebnis.ok, ergebnis.gruende)
                self.assertEqual(ergebnis.wert, adresse, "Schreibweise bleibt erhalten")

    def test_ungueltige_adressen(self):
        for adresse, grund in [
            ("nameexample.org", "kein @"),
            ("na@me@example.org", "mehr als ein @"),
            ("name @example.org", "Leerzeichen"),
            ("müller@example.org", "Umlaute"),
            ("name@exämple.org", "Umlaute"),
            (".name@example.org", "Punkt am Anfang oder Ende"),
            ("name.@example.org", "Punkt am Anfang oder Ende"),
            ("vor..name@example.org", "doppelte Punkte"),
            ("name@example", "ohne Punkt"),
            ("name@example..org", "doppelte Punkte"),
            ("name@.example.org", "Punkt am Anfang oder Ende der Domain"),
            ("name@example.o", "mindestens zwei Buchstaben"),
            ("name@example.123", "mindestens zwei Buchstaben"),
            ("name@exa_mple.org", "unzulässige Zeichen in der Domain"),
            ("name@-example.org", "unzulässige Zeichen in der Domain"),
            ("na(me@example.org", "unzulässige Zeichen vor dem @"),
            ("@example.org", "vor dem @ steht nichts"),
            ("name@", "nach dem @ steht nichts"),
            ("a@example.org, b@example.org", "mehrere Adressen"),
            ("a@example.org;b@example.org", "mehrere Adressen"),
        ]:
            with self.subTest(adresse=adresse):
                ergebnis = pruefe_email(adresse)
                self.assertFalse(ergebnis.ok)
                self.assertTrue(any(grund in g for g in ergebnis.gruende), ergebnis.gruende)

    def test_laengengrenzen(self):
        self.assertTrue(pruefe_email("a" * 64 + "@example.org").ok)
        self.assertFalse(pruefe_email("a" * 65 + "@example.org").ok)
        domain = ".".join(["b" * 60] * 4) + ".de"  # 246 Zeichen
        lokal_ok = "a" * (254 - 1 - len(domain))
        self.assertTrue(pruefe_email(f"{lokal_ok}@{domain}").ok)
        ergebnis = pruefe_email(f"{lokal_ok}a@{domain}")
        self.assertFalse(ergebnis.ok)
        self.assertIn("länger als 254 Zeichen", ergebnis.gruende)

    def test_vorschlaege_sind_immer_gueltig(self):
        for eingabe in [
            "name@example,org",
            "name@@example.org",
            "name[at]example.org",
            "name (at) example (dot) org",
            "mailto:name@example.org x",
            "name@example.org.",
            '"Name, Vorname" <name@example.org>',
            "name@example..org",
        ]:
            with self.subTest(eingabe=eingabe):
                ergebnis = pruefe_email(eingabe)
                self.assertFalse(ergebnis.ok)
                self.assertIsNotNone(ergebnis.vorschlag)
                self.assertTrue(pruefe_email(ergebnis.vorschlag).ok)

    def test_kein_vorschlag_fuer_mehrere_adressen(self):
        for eingabe in ["a@example.org; b@example.org", "a@example.org / b@example.org", "a@example.org b@example.org"]:
            with self.subTest(eingabe=eingabe):
                self.assertIsNone(pruefe_email(eingabe).vorschlag)


class TelefonTabellen(unittest.TestCase):
    """Tabellen aus Abschnitt 5."""

    AUTOMATISCH = {
        "0421 / 123456": "+49421123456",
        "0170-123 45 67": "+491701234567",
        "+49 170 1234567": "+491701234567",
        "+49 (0)170 1234567": "+491701234567",
        "+49 0170 1234567": "+491701234567",
        "0049 170 1234567": "+491701234567",
        "0043 660 1234567": "+436601234567",
        "+39 06 12345678": "+390612345678",
    }

    RUECKFRAGEN = [
        ("170 1234567", "führende 0 fehlt", "+491701234567"),
        ("49 170 1234567", "weder mit 0 noch mit +", "+491701234567"),
        # „0170 1234567 (Mutter)“ wird abweichend von der Anforderung ohne
        # Rückfrage bereinigt, siehe Klasse Zusatztext.
        ("0421 123456 App. 12", "Buchstaben", "+49421123456"),
        # „123456“ erhält abweichend von der Anforderung ohne Rückfrage die
        # Ortsvorwahl, siehe Klasse Ortsvorwahl.
        ("0421 123456 / 0170 1234567", "mehrere Nummern", None),
        ("0421 123456 / 57", "mehrere Nummern", None),
        ("1,70123E+09", "Excel", None),
    ]

    def test_automatische_bereinigung(self):
        for eingabe, erwartet in self.AUTOMATISCH.items():
            with self.subTest(eingabe=eingabe):
                ergebnis = pruefe_telefon(eingabe)
                self.assertTrue(ergebnis.ok, ergebnis.gruende)
                self.assertEqual(ergebnis.wert, erwartet)

    def test_rueckfragen(self):
        for eingabe, grund, vorschlag in self.RUECKFRAGEN:
            with self.subTest(eingabe=eingabe):
                ergebnis = pruefe_telefon(eingabe)
                self.assertFalse(ergebnis.ok)
                self.assertTrue(any(grund in g for g in ergebnis.gruende), ergebnis.gruende)
                self.assertEqual(ergebnis.vorschlag, vorschlag)


class Telefon(unittest.TestCase):
    def test_leeres_feld_ist_in_ordnung(self):
        for wert in ("", "  "):
            ergebnis = pruefe_telefon(wert)
            self.assertTrue(ergebnis.ok)
            self.assertEqual(ergebnis.wert, "")

    def test_konstanten_am_anfang_des_moduls(self):
        self.assertEqual(regeln.LAENDERVORWAHL, "+49")
        self.assertEqual(regeln.ORTSVORWAHL, "421")
        self.assertEqual((regeln.ORTSNUMMER_MIN_ZIFFERN, regeln.ORTSNUMMER_MAX_ZIFFERN), (5, 8))
        self.assertEqual((regeln.DE_MIN_ZIFFERN, regeln.DE_MAX_ZIFFERN), (6, 12))
        self.assertEqual((regeln.INT_MIN_ZIFFERN, regeln.INT_MAX_ZIFFERN), (8, 15))

    def test_laendervorwahl_kommt_aus_der_konstante(self):
        with mock.patch.object(regeln, "LAENDERVORWAHL", "+43"):
            self.assertEqual(bereinige_telefon("0660 1234567"), "+436601234567")
            self.assertEqual(bereinige_telefon("+43 0660 1234567"), "+436601234567")

    def test_null_nach_ländervorwahl_nur_bei_49_entfernen(self):
        self.assertEqual(bereinige_telefon("+49 0421 123456"), "+49421123456")
        self.assertEqual(bereinige_telefon("+39 06 12345678"), "+390612345678")
        self.assertEqual(bereinige_telefon("0039 06 12345678"), "+390612345678")

    def test_null_in_klammern_nur_bei_laendervorwahl(self):
        self.assertEqual(bereinige_telefon("+43 (0) 660 1234567"), "+436601234567")
        self.assertEqual(bereinige_telefon("0043 (0)660 1234567"), "+436601234567")
        # ohne Ländervorwahl ist die 0 die Verkehrsausscheidungsziffer und bleibt
        self.assertEqual(bereinige_telefon("(0)421 123456"), "+49421123456")
        self.assertEqual(bereinige_telefon("(0421) 123456"), "+49421123456")

    def test_laengengrenzen_deutsch(self):
        self.assertTrue(pruefe_telefon("+49" + "4" * 6).ok)
        self.assertIn("zu kurz", pruefe_telefon("+49" + "4" * 5).gruende[0])
        self.assertTrue(pruefe_telefon("+49" + "4" * 12).ok)
        self.assertIn("zu lang", pruefe_telefon("+49" + "4" * 13).gruende[0])

    def test_laengengrenzen_international(self):
        self.assertTrue(pruefe_telefon("+3" + "1" * 7).ok)  # 8 Ziffern
        self.assertIn("zu kurz", pruefe_telefon("+3" + "1" * 6).gruende[0])
        self.assertTrue(pruefe_telefon("+3" + "1" * 14).ok)  # 15 Ziffern
        self.assertIn("zu lang", pruefe_telefon("+3" + "1" * 15).gruende[0])

    def test_null_nach_plus_ist_unvollstaendig(self):
        self.assertFalse(ist_vollstaendig("+0421123456"))
        self.assertFalse(pruefe_telefon("000421 123456").ok)
        self.assertFalse(pruefe_telefon("+49 00421 123456").ok)

    def test_ohne_0_und_plus_und_ohne_ortsnummernlaenge_kein_49(self):
        for eingabe in ("1234", "123456789", "1701234567", "4912345678901"):
            with self.subTest(eingabe=eingabe):
                ergebnis = pruefe_telefon(eingabe)
                self.assertFalse(ergebnis.ok)
                self.assertFalse(ergebnis.wert.startswith("+"))

    def test_plus_nicht_am_anfang(self):
        ergebnis = pruefe_telefon("0170+1234567")
        self.assertFalse(ergebnis.ok)
        self.assertIn("„+“ steht nicht am Anfang", ergebnis.gruende)
        ergebnis = pruefe_telefon("(+49) 170 1234567")
        self.assertFalse(ergebnis.ok)
        self.assertEqual(ergebnis.vorschlag, "+491701234567")

    def test_mehrere_nummern_mit_allen_trennzeichen(self):
        for trenner in "/,;|\n":
            eingabe = f"0421 123456{trenner}0170 1234567"
            with self.subTest(trenner=trenner):
                ergebnis = pruefe_telefon(eingabe)
                self.assertIn("enthält vermutlich mehrere Nummern", ergebnis.gruende)
                self.assertIsNone(ergebnis.vorschlag)

    def test_trennzeichen_innerhalb_einer_nummer(self):
        for eingabe in ("0421/123456", "04 21 / 12 34 56", "0170 / 1234567", "0421 123456 /"):
            with self.subTest(eingabe=eingabe):
                self.assertTrue(pruefe_telefon(eingabe).ok)

    def test_getrennte_nullen_am_anfang(self):
        """„0 0421 …“ würde sonst still zur Auslandsnummer +421… werden."""
        for eingabe in ("0 0421 123456", "0-0170 1234567", "0/0049 170 1234567", "(0) 0421 123456", "0 0 421 123456"):
            with self.subTest(eingabe=eingabe):
                ergebnis = pruefe_telefon(eingabe)
                self.assertFalse(ergebnis.ok)
                self.assertTrue(any("getrennten Nullen" in g for g in ergebnis.gruende), ergebnis.gruende)
                self.assertIsNone(ergebnis.vorschlag)

    def test_zusammenhaengende_nullen_bleiben_automatisch(self):
        for eingabe, erwartet in (
            ("0043 660 1234567", "+436601234567"),
            ("(0043) 660 1234567", "+436601234567"),
            ("00 43 660 1234567", "+436601234567"),
            ("0049 (0)170 1234567", "+491701234567"),
            ("(0)421 123456", "+49421123456"),
        ):
            with self.subTest(eingabe=eingabe):
                ergebnis = pruefe_telefon(eingabe)
                self.assertTrue(ergebnis.ok, ergebnis.gruende)
                self.assertEqual(ergebnis.wert, erwartet)

    def test_getrennte_nullen_ergeben_keinen_vorschlag_aus_teilen(self):
        ergebnis = pruefe_telefon("Mutter: 0 0421 123456")
        self.assertFalse(ergebnis.ok)
        self.assertIsNone(ergebnis.vorschlag)

    def test_buchstaben_zwei_nummern_kein_vorschlag(self):
        ergebnis = pruefe_telefon("Mutter 0170 1234567 Vater 0171 7654321")
        self.assertFalse(ergebnis.ok)
        self.assertIsNone(ergebnis.vorschlag)

    def test_vorschlagsregeln(self):
        self.assertEqual(pruefe_telefon("1512345678").vorschlag, "+491512345678")
        self.assertEqual(pruefe_telefon("16012345678").vorschlag, "+4916012345678")
        self.assertIsNone(pruefe_telefon("170123456").vorschlag)  # 9 Ziffern
        self.assertIsNone(pruefe_telefon("170123456789").vorschlag)  # 12 Ziffern
        self.assertIsNone(pruefe_telefon("4912345678").vorschlag)  # nur 10 Ziffern
        self.assertEqual(pruefe_telefon("49421123456").vorschlag, "+49421123456")
        self.assertEqual(pruefe_telefon("49 0170 1234567").vorschlag, "+491701234567")

    def test_excel_zahlen(self):
        for eingabe in ("1,70123E+09", "4,91701E+11", "1.70123e+10", "1E+10"):
            with self.subTest(eingabe=eingabe):
                ergebnis = pruefe_telefon(eingabe)
                self.assertFalse(ergebnis.ok)
                self.assertIsNone(ergebnis.vorschlag)

    def test_ungewoehnliche_ziffern_gehen_nicht_verloren(self):
        ergebnis = pruefe_telefon("0170 123456７")  # breite Ziffer
        self.assertFalse(ergebnis.ok)
        self.assertIsNone(ergebnis.vorschlag)

    def test_vorschlaege_sind_vollstaendig(self):
        for eingabe, _grund, vorschlag in TelefonTabellen.RUECKFRAGEN:
            if vorschlag:
                self.assertTrue(pruefe_telefon(vorschlag).ok)


class Zusatztext(unittest.TestCase):
    """Buchstaben neben einer eindeutigen Nummer sind nur ein Zusatz und werden
    ohne Rückfrage entfernt (abweichend von der Anforderung so gewünscht)."""

    def test_zusatz_wird_ohne_rueckfrage_entfernt(self):
        for eingabe, erwartet in (
            ("0170 1234567 (Mutter)", "+491701234567"),
            ("Mutter: 0421/123456", "+49421123456"),
            ("Tel.: +49 170 1234567", "+491701234567"),
            ("Handy 0170-123 45 67 privat", "+491701234567"),
            ("0043 660 1234567 (Vater, Österreich)", "+436601234567"),
            ("dienstl. 0421 123456", "+49421123456"),
        ):
            with self.subTest(eingabe=eingabe):
                ergebnis = pruefe_telefon(eingabe)
                self.assertTrue(ergebnis.ok, ergebnis.gruende)
                self.assertEqual(ergebnis.wert, erwartet)

    def test_weitere_ziffern_neben_dem_zusatz(self):
        ergebnis = pruefe_telefon("0421 123456 App. 12")
        self.assertFalse(ergebnis.ok)
        self.assertEqual(ergebnis.vorschlag, "+49421123456")
        ergebnis = pruefe_telefon("Mutter 0170 1234567 Vater 0171 7654321")
        self.assertFalse(ergebnis.ok)
        self.assertIsNone(ergebnis.vorschlag)

    def test_buchstaben_direkt_an_ziffern(self):
        """O statt 0 oder l statt 1 darf nicht still eine Ziffer kosten."""
        for eingabe in ("0170 123456O", "0170 12345l7", "O170 1234567", "Handy0170 1234567"):
            with self.subTest(eingabe=eingabe):
                ergebnis = pruefe_telefon(eingabe)
                self.assertFalse(ergebnis.ok)
                self.assertTrue(any("direkt an Ziffern" in g for g in ergebnis.gruende), ergebnis.gruende)
                self.assertIsNone(ergebnis.vorschlag)

    def test_nummer_im_zusatz_wird_normal_geprueft(self):
        ergebnis = pruefe_telefon("Mutter 170 1234567")
        self.assertFalse(ergebnis.ok)
        self.assertTrue(any("führende 0 fehlt" in g for g in ergebnis.gruende))
        self.assertEqual(ergebnis.vorschlag, "+491701234567")
        self.assertFalse(pruefe_telefon("Mutter: 0421 123456 / 0170 1234567").ok)

    def test_nur_text_ohne_ziffern(self):
        for eingabe in ("k.A.", "siehe Mutter", "keine"):
            with self.subTest(eingabe=eingabe):
                ergebnis = pruefe_telefon(eingabe)
                self.assertFalse(ergebnis.ok)
                self.assertIsNone(ergebnis.vorschlag)


class Ortsvorwahl(unittest.TestCase):
    """Nummern, die nicht mit +, 0 oder 421 beginnen, erhalten ohne Rückfrage
    +49421; Nummern, die mit 421 beginnen, +49 (abweichend von der
    Anforderung so gewünscht)."""

    def test_ortsnummern_werden_ergaenzt(self):
        for eingabe, erwartet in (
            ("123456", "+49421123456"),
            ("36 12 34", "+49421361234"),
            ("12345", "+4942112345"),
            ("12345678", "+4942112345678"),
            ("Mutter: 123456", "+49421123456"),
            ("421 123456", "+49421123456"),
            ("421/12345678", "+4942112345678"),
            ("(421) 36 12 34", "+49421361234"),
        ):
            with self.subTest(eingabe=eingabe):
                ergebnis = pruefe_telefon(eingabe)
                self.assertTrue(ergebnis.ok, ergebnis.gruende)
                self.assertEqual(ergebnis.wert, erwartet)

    def test_unpassende_laengen_bleiben_rueckfrage(self):
        for eingabe, vorschlag in (
            ("1234", None),  # zu kurz für eine Ortsnummer
            ("123456789", None),  # zu lang für eine Ortsnummer
            ("170 1234567", "+491701234567"),  # Mobilnummer ohne 0
            ("49 170 1234567", "+491701234567"),  # Ländervorwahl ohne +
            ("421 1234", None),  # nach 421 zu kurz
            ("421 0123456", None),  # nach 421 folgt eine 0
        ):
            with self.subTest(eingabe=eingabe):
                ergebnis = pruefe_telefon(eingabe)
                self.assertFalse(ergebnis.ok)
                self.assertEqual(ergebnis.vorschlag, vorschlag)

    def test_mehrere_ortsnummern(self):
        self.assertIn("enthält vermutlich mehrere Nummern", pruefe_telefon("123456 / 654321").gruende)

    def test_zufaellige_ortsnummern(self):
        zufall = random.Random(421)
        for _ in range(1000):
            laenge = zufall.randint(1, 12)
            ziffern = str(zufall.randint(1, 9)) + "".join(str(zufall.randint(0, 9)) for _ in range(laenge - 1))
            ergebnis = bereinige_telefon(ziffern)
            with self.subTest(ziffern=ziffern):
                if ziffern.startswith("421"):
                    rest = ziffern[3:]
                    passt = 5 <= len(rest) <= 8 and not rest.startswith("0")
                    self.assertEqual(ergebnis, "+49" + ziffern if passt else ziffern)
                else:
                    self.assertEqual(ergebnis, "+49421" + ziffern if 5 <= len(ziffern) <= 8 else ziffern)

    def test_ortsvorwahl_kommt_aus_der_konstante(self):
        with mock.patch.object(regeln, "ORTSVORWAHL", "30"):
            self.assertEqual(bereinige_telefon("123456"), "+4930123456")
            self.assertEqual(bereinige_telefon("30 123456"), "+4930123456")
        with mock.patch.object(regeln, "ORTSVORWAHL", ""):
            self.assertFalse(pruefe_telefon("123456").ok)


class FuehrendeNull(unittest.TestCase):
    """Die führende 0 wird nur durch +49 ersetzt und geht nie ersatzlos verloren."""

    def test_zufaellige_nationale_nummern(self):
        zufall = random.Random(4711)
        trenner = ["", " ", "-", "/", " / ", "(", ")", "."]
        for _ in range(2000):
            ziffern = "0" + str(zufall.randint(1, 9)) + "".join(
                str(zufall.randint(0, 9)) for _ in range(zufall.randint(3, 11))
            )
            eingabe = "".join(z + (zufall.choice(trenner) if zufall.random() < 0.3 else "") for z in ziffern)
            ergebnis = bereinige_telefon(eingabe)
            with self.subTest(eingabe=eingabe):
                self.assertTrue(ergebnis.startswith("+49"))
                self.assertEqual(ergebnis[3:], ziffern[1:], "nur die führende 0 wird ersetzt")

    def test_ziffern_nach_der_vorwahl_bleiben_erhalten(self):
        """Nur 0, 00 oder (0) am Anfang werden ersetzt, alle übrigen Ziffern
        bleiben vollständig und in derselben Reihenfolge erhalten."""
        erwartung = {
            "+": "+{}",
            "0": "+49{}",
            "00": "+{}",
            "+49 ": "+49{}",
            "+49 0": "+49{}",
            "+49 (0) ": "+49{}",
            "0049 ": "+49{}",
            "0049 (0)": "+49{}",
        }
        zufall = random.Random(815)
        for _ in range(500):
            ziffern = str(zufall.randint(1, 9)) + "".join(str(zufall.randint(0, 9)) for _ in range(zufall.randint(0, 14)))
            if ziffern.startswith("490"):
                continue  # Regel 4 entfernt hier die 0 nach +49, siehe eigener Test
            for praefix, muster in erwartung.items():
                with self.subTest(eingabe=praefix + ziffern):
                    self.assertEqual(bereinige_telefon(praefix + ziffern), muster.format(ziffern))

    def test_bereinigung_ist_idempotent(self):
        for eingabe in list(TelefonTabellen.AUTOMATISCH) + ["0421 123456", "+44 20 7946 0958"]:
            erstes = pruefe_telefon(eingabe)
            zweites = pruefe_telefon(erstes.wert)
            with self.subTest(eingabe=eingabe):
                self.assertTrue(zweites.ok)
                self.assertEqual(zweites.wert, erstes.wert)


if __name__ == "__main__":
    unittest.main()
