"""Datenschutz: keine Netzwerkmodule, nur Standardbibliothek, keine Werte auf der Konsole."""

import ast
import io
import socket
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from kontaktbereinigung import speichern as sp
from kontaktbereinigung.csvdatei import CsvFehler, lies_datei
from kontaktbereinigung.fehlerausgabe import fehler_ohne_werte
from kontaktbereinigung.sitzung import Sitzung
from tests.hilfen import OrdnerTest, ZEILEN, csv_bytes
from tests.test_sitzung import alle_beantworten

PROJEKT = Path(__file__).resolve().parent.parent
EIGENE_PAKETE = {"kontaktbereinigung", "tests", "bereinigen"}

#: In unserem Code verbotene Importe (jeweils samt Untermodulen).
NETZWERKMODULE = {
    "socket", "ssl", "http", "urllib", "ftplib", "smtplib", "poplib", "imaplib", "nntplib",
    "telnetlib", "xmlrpc", "socketserver", "asyncio", "webbrowser", "select", "selectors",
    "wsgiref", "requests", "urllib3", "httpx", "aiohttp",
}

#: Module, die zur Laufzeit nicht geladen sein dürfen. (pathlib lädt
#: urllib.parse für Pfad-URIs; das ist reine Textverarbeitung.)
NETZWERK_ZUR_LAUFZEIT = [
    "socket", "ssl", "http.client", "urllib.request", "ftplib", "smtplib", "poplib", "imaplib",
    "socketserver", "asyncio", "webbrowser", "xmlrpc.client",
]


def python_dateien():
    for pfad in sorted(PROJEKT.rglob("*.py")):
        if not any(teil.startswith(".") for teil in pfad.relative_to(PROJEKT).parts):
            yield pfad


def programmdateien():
    """Der Programmcode ohne Tests."""
    return [PROJEKT / "bereinigen.py"] + sorted((PROJEKT / "kontaktbereinigung").glob("*.py"))


def importe(pfad: Path):
    baum = ast.parse(pfad.read_text(encoding="utf-8"), filename=str(pfad))
    for knoten in ast.walk(baum):
        if isinstance(knoten, ast.Import):
            for name in knoten.names:
                yield name.name
        elif isinstance(knoten, ast.ImportFrom) and knoten.level == 0 and knoten.module:
            yield knoten.module
        elif isinstance(knoten, ast.Call) and getattr(knoten.func, "id", None) == "__import__":
            yield "__import__"


class Importe(unittest.TestCase):
    def test_keine_netzwerkmodule(self):
        self.assertGreaterEqual(len(programmdateien()), 7)
        for pfad in programmdateien():
            for modul in importe(pfad):
                with self.subTest(datei=pfad.name, modul=modul):
                    self.assertNotIn(modul.split(".")[0], NETZWERKMODULE)
                    self.assertNotEqual(modul, "__import__")

    def test_nur_standardbibliothek(self):
        for pfad in python_dateien():
            for modul in importe(pfad):
                wurzel = modul.split(".")[0]
                with self.subTest(datei=pfad.name, modul=modul):
                    self.assertTrue(wurzel in sys.stdlib_module_names or wurzel in EIGENE_PAKETE, modul)

    def test_zur_laufzeit_wird_kein_netzwerkmodul_geladen(self):
        programm = (
            "import sys\n"
            "import kontaktbereinigung.regeln, kontaktbereinigung.csvdatei, kontaktbereinigung.sitzung\n"
            "import kontaktbereinigung.speichern, kontaktbereinigung.fehlerausgabe\n"
            "try:\n    import kontaktbereinigung.fenster\nexcept ImportError:\n    pass\n"
            f"print([m for m in {NETZWERK_ZUR_LAUFZEIT!r} if m in sys.modules])\n"
        )
        ausgabe = subprocess.run(
            [sys.executable, "-c", programm], cwd=PROJEKT, capture_output=True, text=True, check=True
        ).stdout
        self.assertEqual(ausgabe.strip(), "[]")


class KeinNetzwerkzugriff(OrdnerTest):
    def test_kompletter_ablauf_ohne_netz(self):
        def verboten(*_a, **_k):
            raise AssertionError("Netzwerkzugriff")

        with mock.patch.object(socket, "socket", verboten), mock.patch.object(
            socket, "create_connection", verboten
        ), mock.patch.object(socket, "getaddrinfo", verboten):
            pfad = self.datei(csv_bytes(ZEILEN, "utf-8", True))
            sitzung = Sitzung.oeffnen(pfad)
            sitzung.leeren()
            sp.zwischenstand_speichern(sitzung)
            sitzung = Sitzung.oeffnen(pfad)
            sitzung.zwischenstand_anwenden(sp.zwischenstand_laden(pfad))
            alle_beantworten(sitzung)
            sp.speichern(sitzung)


class KeineWerteInMeldungen(OrdnerTest):
    GEHEIM = "Geheimnachname"

    def test_fehlermeldungen_der_datei(self):
        faelle = [
            csv_bytes([["1", self.GEHEIM, "x", "", "", ""]]),  # falsche Spaltenzahl
            csv_bytes([["1", self.GEHEIM, "x", "", "", "", ""]]).replace(b"x", b"\"x\"y"),  # Anführungszeichen
            csv_bytes([["1", self.GEHEIM, "x", "", "", "", ""]]).replace(b"x", b"\x81"),  # Kodierung
            csv_bytes([["1", self.GEHEIM, "x", "", "", "", ""]]).replace(b"x", b"\x01"),  # Steuerzeichen
        ]
        for nummer, rohdaten in enumerate(faelle):
            with self.subTest(fall=nummer):
                with self.assertRaises(CsvFehler) as fehler:
                    lies_datei(self.datei(rohdaten, f"f{nummer}.csv"))
                self.assertNotIn(self.GEHEIM, str(fehler.exception))
                self.assertNotIn("\\x", str(fehler.exception))

    def test_unerwartete_fehler_ohne_meldungstext(self):
        try:
            raise ValueError(f"Wert {self.GEHEIM} kaputt")
        except ValueError:
            typ, wert, tb = sys.exc_info()
        ausgabe = io.StringIO()
        fehler_ohne_werte(typ, wert, tb, ausgabe)
        text = ausgabe.getvalue()
        self.assertIn("ValueError", text)
        self.assertIn("test_offline.py", text)
        self.assertNotIn(self.GEHEIM, text)

    def test_ablauf_schreibt_nichts_auf_die_konsole(self):
        pfad = self.datei(csv_bytes(ZEILEN))
        with mock.patch("sys.stdout", new_callable=io.StringIO) as aus, mock.patch(
            "sys.stderr", new_callable=io.StringIO
        ) as err:
            sitzung = Sitzung.oeffnen(pfad)
            alle_beantworten(sitzung)
            sp.speichern(sitzung)
        self.assertEqual(aus.getvalue() + err.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
