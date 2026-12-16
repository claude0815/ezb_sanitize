"""Gemeinsame Hilfen für die Tests. Alle Daten sind erfunden."""

from __future__ import annotations

import codecs
import shutil
import tempfile
import unittest
from pathlib import Path

BEISPIELDATEN = Path(__file__).parent / "beispieldaten"

KOPF = ["PNr", "Sorgebe_Nachname", "Sorgebe_Vorname", "Sorgebe_Email", "Sorgebe_Telefon", "Sorgebe_Mobil", "Klasse"]

#: Erfundene Zeilen mit allen Beispielen aus der Anforderung.
ZEILEN = [
    ["00017", "Müller", "Jürgen", "juergen.mueller@example.org", "0421 / 123456", "0170-123 45 67", "5a"],
    ["00042", "Schäfer", "Anna", " anna.schaefer@example.org ", "+49 170 1234567", "+49 (0)170 1234567", "5a"],
    ["00108", "Weiß", "Ömer", "name@example,org", "+49 0170 1234567", "0049 170 1234567", "6b"],
    ["00109", "Groß", "Lea", "name @example.org", "0043 660 1234567", "+39 06 12345678", "6b"],
    ["01234", "Kühn", "Max", "name(at)example.org", "170 1234567", "49 170 1234567", "7c"],
    ["00001", "Öztürk", "Elif", "Vorname Name <name@example.org>", "0170 1234567 (Mutter)", "0421 123456 App. 12", "7c"],
    ["00002", "Bäcker", "Paul", "name@example", "123456", "0421 123456 / 0170 1234567", "8a"],
    ["00003", "Lindner", "Zoë", "a@example.org, b@example.org", "0421 123456 / 57", "1,70123E+09", "8a"],
    ["00004", "Fröhlich", "Sören", "", "", "", "9b"],
    ["00123", "Becker", "Jörg", "joerg.becker@example.com", "+491701234567", "+436601234567", "10a"],
]

#: Eine Datei, an der nichts zu ändern ist.
SAUBERE_ZEILEN = [
    ["00017", "Müller", "Jürgen", "juergen.mueller@example.org", "+49421123456", "+491701234567", "5a"],
    ["00042", "Schäfer", "Anna", "", "", "+436601234567", "5a"],
    ["00108", "Weiß", "Zoë", "zoe.weiss@example.com", "+390612345678", "", "6b"],
]


def csv_text(zeilen: list[list[str]], kopf: list[str] = KOPF, zeilenende: str = "\r\n") -> str:
    def feld(wert: str) -> str:
        if any(z in wert for z in ';"\r\n'):
            return '"' + wert.replace('"', '""') + '"'
        return wert

    return "".join(";".join(feld(w) for w in z) + zeilenende for z in [kopf] + zeilen)


def csv_bytes(zeilen, kodierung="utf-8", bom=False, zeilenende="\r\n", kopf=KOPF) -> bytes:
    daten = csv_text(zeilen, kopf, zeilenende).encode(kodierung)
    return (codecs.BOM_UTF8 if bom else b"") + daten


class OrdnerTest(unittest.TestCase):
    """Test mit eigenem temporären Ordner."""

    def setUp(self) -> None:
        self._ordner = tempfile.TemporaryDirectory()
        self.ordner = Path(self._ordner.name)

    def tearDown(self) -> None:
        self._ordner.cleanup()

    def datei(self, inhalt: bytes, name: str = "daten.csv") -> Path:
        pfad = self.ordner / name
        pfad.write_bytes(inhalt)
        return pfad

    def beispiel(self, name: str, ziel: str = "daten.csv") -> Path:
        pfad = self.ordner / ziel
        shutil.copyfile(BEISPIELDATEN / name, pfad)
        return pfad

    def dateien(self) -> list[str]:
        return sorted(p.name for p in self.ordner.iterdir())
