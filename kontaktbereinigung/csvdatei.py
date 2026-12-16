"""Einlesen und Schreiben der CSV-Datei.

Die Datei wird nicht mit dem ``csv``-Modul neu erzeugt. Stattdessen merkt
sich der Leser für jedes Feld, an welcher Stelle im Text es steht. Beim
Schreiben werden nur die geänderten Felder ersetzt. Dadurch bleiben
Kodierung, BOM, Anführungszeichen, Zeilenenden, Spalten- und
Zeilenreihenfolge und alle anderen Werte exakt erhalten.

Fehlermeldungen (``CsvFehler``) enthalten nie Werte aus der Datei, nur
Zeilennummern und Spaltennamen.
"""

from __future__ import annotations

import codecs
import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

TRENNZEICHEN = ";"
ANFUEHRUNGSZEICHEN = '"'

#: Spalten, die in der Datei vorhanden sein müssen.
PFLICHTSPALTEN = (
    "PNr",
    "Sorgebe_Nachname",
    "Sorgebe_Vorname",
    "Sorgebe_Email",
    "Sorgebe_Telefon",
    "Sorgebe_Mobil",
)

#: Je nach Export heißen die Spalten auch mit angehängter 2, z. B.
#: „Sorgebe_Email2“. Sie haben dieselbe Bedeutung und werden genauso geprüft.
#: Enthält eine Datei beide Varianten, werden beide geprüft.
SPALTEN_ANHAENGE = ("", "2")

#: Höchstzahl der Zeilennummern, die eine Fehlermeldung aufzählt.
MAX_GEMELDETE_ZEILEN = 20

_UNQUOTIERT = re.compile(r'[^;\r\n]*')
_ZEILENENDE = re.compile(r"\r\n|\r|\n")
_STEUERZEICHEN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class CsvFehler(Exception):
    """Die Datei kann nicht verarbeitet werden. Die Meldung ist für Menschen
    gedacht und enthält keine Werte aus der Datei."""


@dataclass
class Feld:
    wert: str
    start: int  # Position im Text (ohne BOM), einschließlich Anführungszeichen
    ende: int
    gequotet: bool


@dataclass
class Datensatz:
    #: Zeilennummer wie in Excel: Die Kopfzeile ist Zeile 1.
    zeile: int
    felder: list[Feld] = field(default_factory=list)
    #: Völlig leere Zeile. Sie bleibt erhalten, wird aber nicht geprüft.
    leer: bool = False


@dataclass
class CsvDatei:
    pfad: Path
    rohdaten: bytes
    kodierung: str  # "utf-8" oder "cp1252"
    bom: bool
    text: str
    zeilenende: str
    kopf: Datensatz
    #: Gefundene Spalte (Pflichtspalte mit oder ohne Anhang, z. B.
    #: „Sorgebe_Email2“) -> Index in der Zeile
    spalten: dict[str, int]
    #: Datenzeilen in Dateireihenfolge, ohne Kopfzeile
    datensaetze: list[Datensatz]

    @property
    def pruefsumme(self) -> str:
        return pruefsumme(self.rohdaten)

    @property
    def kodierung_anzeige(self) -> str:
        if self.kodierung == "utf-8":
            return "UTF-8 mit BOM" if self.bom else "UTF-8"
        return "Windows-1252"

    def wert(self, datensatz: Datensatz, spalte: str) -> str:
        return datensatz.felder[self.spalten[spalte]].wert

    def wert_passend(self, datensatz: Datensatz, bedeutung: str, anhang: str) -> str:
        """Wert der Spalte ``bedeutung`` mit demselben Anhang (z. B. der
        Nachname zu „Sorgebe_Email2“), sonst einer anderen Variante."""
        for name in [bedeutung + anhang] + [bedeutung + a for a in SPALTEN_ANHAENGE]:
            if name in self.spalten:
                return self.wert(datensatz, name)
        return ""

    def mit_aenderungen(self, aenderungen: Mapping[tuple[int, str], str]) -> bytes:
        """Liefert den Dateiinhalt mit geänderten Werten.

        ``aenderungen`` ordnet (Index in ``datensaetze``, Spaltenname) dem
        neuen Wert zu. Alle übrigen Bytes bleiben unverändert.
        """
        ersetzungen = []
        for (index, spalte), neu in aenderungen.items():
            feld = self.datensaetze[index].felder[self.spalten[spalte]]
            if neu != feld.wert:
                ersetzungen.append((feld, neu, self.datensaetze[index].zeile, spalte))
        ersetzungen.sort(key=lambda e: e[0].start)

        stuecke = []
        position = 0
        for feld, neu, _zeile, _spalte in ersetzungen:
            stuecke.append(self.text[position : feld.start])
            stuecke.append(feld_als_text(neu, feld.gequotet))
            position = feld.ende
        stuecke.append(self.text[position:])

        for _feld, neu, zeile, spalte in ersetzungen:
            try:
                neu.encode(self.kodierung)
            except UnicodeEncodeError:
                raise CsvFehler(
                    f"Zeile {zeile}, Spalte {spalte}: Der neue Wert enthält Zeichen, "
                    f"die in der Kodierung {self.kodierung_anzeige} nicht gespeichert werden können."
                ) from None
        daten = "".join(stuecke).encode(self.kodierung)
        return (codecs.BOM_UTF8 if self.bom else b"") + daten


def bedeutung(spalte: str) -> str:
    """Pflichtspalte, für die eine gefundene Spalte steht:
    „Sorgebe_Email2“ -> „Sorgebe_Email“."""
    for anhang in SPALTEN_ANHAENGE:
        if anhang and spalte.endswith(anhang) and spalte[: -len(anhang)] in PFLICHTSPALTEN:
            return spalte[: -len(anhang)]
    return spalte


def anhang(spalte: str) -> str:
    """Anhang einer gefundenen Spalte: „Sorgebe_Email2“ -> „2“."""
    return spalte[len(bedeutung(spalte)) :]


def pruefsumme(daten: bytes) -> str:
    return hashlib.sha256(daten).hexdigest()


def feld_als_text(wert: str, gequotet: bool = False) -> str:
    """Schreibt einen Wert so, wie er in der CSV-Datei stehen muss."""
    if gequotet or any(z in wert for z in (TRENNZEICHEN, ANFUEHRUNGSZEICHEN, "\r", "\n")):
        return ANFUEHRUNGSZEICHEN + wert.replace('"', '""') + ANFUEHRUNGSZEICHEN
    return wert


# ---------------------------------------------------------------------------
# Einlesen
# ---------------------------------------------------------------------------


def lies_datei(pfad: str | Path) -> CsvDatei:
    pfad = Path(pfad)
    rohdaten = pfad.read_bytes()
    return lies_bytes(rohdaten, pfad)


def lies_bytes(rohdaten: bytes, pfad: Path) -> CsvDatei:
    text, kodierung, bom = dekodiere(rohdaten)
    saetze = zerlege(text)
    if not saetze or saetze[0].leer:
        raise CsvFehler("Die erste Zeile ist leer. Sie muss die Spaltennamen enthalten.")
    kopf, daten = saetze[0], saetze[1:]
    spalten = _finde_spalten(kopf)

    falsche = [s.zeile for s in daten if not s.leer and len(s.felder) != len(kopf.felder)]
    if falsche:
        raise CsvFehler(
            f"{_zeilen_text(falsche)} {'hat' if len(falsche) == 1 else 'haben'} nicht "
            f"{len(kopf.felder)} Spalten wie die Kopfzeile. Die Datei wurde nicht verändert. "
            "Bitte die Zeilen prüfen (z. B. ein Semikolon zu viel oder zu wenig)."
        )

    treffer = _ZEILENENDE.search(text)
    zeilenende = treffer.group(0) if treffer else "\r\n"
    return CsvDatei(pfad, rohdaten, kodierung, bom, text, zeilenende, kopf, spalten, daten)


def dekodiere(rohdaten: bytes) -> tuple[str, str, bool]:
    """Erkennt die Kodierung: UTF-8 mit oder ohne BOM, sonst Windows-1252.

    Liefert (Text ohne BOM, Kodierung, BOM vorhanden).
    """
    for kennung in (codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE, codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE):
        if rohdaten.startswith(kennung):
            raise CsvFehler(
                "Die Datei ist als UTF-16 oder UTF-32 gespeichert. Unterstützt werden UTF-8 "
                "und Windows-1252. Bitte in Excel als „CSV UTF-8 (durch Trennzeichen getrennt)“ speichern."
            )

    if rohdaten.startswith(codecs.BOM_UTF8):
        try:
            text = rohdaten[len(codecs.BOM_UTF8) :].decode("utf-8")
        except UnicodeDecodeError as fehler:
            zeile = _zeile_an(rohdaten, fehler.start + len(codecs.BOM_UTF8))
            raise CsvFehler(
                f"Die Datei ist als UTF-8 gekennzeichnet, enthält in Zeile {zeile} aber "
                "ungültige Zeichen. Die Zeichenkodierung ist nicht eindeutig."
            ) from None
        kodierung, bom = "utf-8", True
    else:
        try:
            text = rohdaten.decode("utf-8")
            kodierung = "utf-8"
        except UnicodeDecodeError:
            try:
                text = rohdaten.decode("cp1252")
                kodierung = "cp1252"
            except UnicodeDecodeError as fehler:
                zeile = _zeile_an(rohdaten, fehler.start)
                raise CsvFehler(
                    "Die Zeichenkodierung wurde nicht erkannt: Die Datei ist weder UTF-8 noch "
                    f"Windows-1252 (erstes unbekanntes Zeichen in Zeile {zeile})."
                ) from None
        bom = False

    steuer = _STEUERZEICHEN.search(text)
    if steuer:
        zeile = text.count("\n", 0, steuer.start()) + 1
        raise CsvFehler(
            f"Die Datei enthält in Zeile {zeile} Steuerzeichen und ist vermutlich keine "
            "Textdatei in UTF-8 oder Windows-1252."
        )
    return text, kodierung, bom


def zerlege(text: str) -> list[Datensatz]:
    """Zerlegt den Text in Datensätze und merkt sich die Position jedes Felds.

    Regeln wie bei Excel: Felder in Anführungszeichen dürfen Semikolons,
    Zeilenumbrüche und verdoppelte Anführungszeichen enthalten.
    """
    saetze: list[Datensatz] = []
    laenge = len(text)
    i = 0
    while i < laenge:
        satz = Datensatz(zeile=len(saetze) + 1)
        if text[i] in "\r\n":
            satz.leer = True
            i = _nach_zeilenende(text, i)
            saetze.append(satz)
            continue
        while True:
            start = i
            if i < laenge and text[i] == ANFUEHRUNGSZEICHEN:
                wert, i = _lies_gequotet(text, i, satz.zeile)
                if i < laenge and text[i] not in ";\r\n":
                    raise CsvFehler(
                        f"Zeile {satz.zeile}: Nach einem schließenden Anführungszeichen folgt "
                        "weiterer Text. Die Anführungszeichen in dieser Zeile sind fehlerhaft."
                    )
                satz.felder.append(Feld(wert, start, i, True))
            else:
                ende = _UNQUOTIERT.match(text, i).end()
                satz.felder.append(Feld(text[i:ende], start, ende, False))
                i = ende
            if i < laenge and text[i] == TRENNZEICHEN:
                i += 1
                continue
            break
        i = _nach_zeilenende(text, i)
        saetze.append(satz)
    return saetze


def _lies_gequotet(text: str, i: int, zeile: int) -> tuple[str, int]:
    teile = []
    i += 1
    while True:
        ende = text.find(ANFUEHRUNGSZEICHEN, i)
        if ende == -1:
            raise CsvFehler(
                f"Zeile {zeile}: Ein Anführungszeichen wird bis zum Dateiende nicht geschlossen."
            )
        teile.append(text[i:ende])
        if text.startswith('""', ende):
            teile.append(ANFUEHRUNGSZEICHEN)
            i = ende + 2
            continue
        return "".join(teile), ende + 1


def _nach_zeilenende(text: str, i: int) -> int:
    if text.startswith("\r\n", i):
        return i + 2
    if i < len(text) and text[i] in "\r\n":
        return i + 1
    return i


def _finde_spalten(kopf: Datensatz) -> dict[str, int]:
    namen = [f.wert.strip().casefold() for f in kopf.felder]
    spalten: dict[str, int] = {}
    fehlend, doppelt = [], []
    for spalte in PFLICHTSPALTEN:
        vorhanden = False
        for name in (spalte + a for a in SPALTEN_ANHAENGE):
            treffer = [i for i, n in enumerate(namen) if n == name.casefold()]
            if len(treffer) > 1:
                doppelt.append(name)
            elif treffer:
                spalten[name] = treffer[0]
            vorhanden = vorhanden or bool(treffer)
        if not vorhanden:
            fehlend.append(spalte)

    meldungen = []
    if fehlend:
        meldungen.append(
            "Folgende Spalten fehlen (mit oder ohne angehängte 2): " + ", ".join(fehlend) + "."
        )
        if len(kopf.felder) == 1 and any(z in kopf.felder[0].wert for z in ",\t"):
            meldungen.append("Die Datei ist offenbar nicht mit Semikolon getrennt.")
    if doppelt:
        meldungen.append("Folgende Spalten kommen mehrfach vor: " + ", ".join(doppelt) + ".")
    if meldungen:
        meldungen.append("Erwartet wird eine erste Zeile mit: " + TRENNZEICHEN.join(PFLICHTSPALTEN))
        raise CsvFehler(" ".join(meldungen))
    return spalten


def _zeilen_text(zeilen: list[int]) -> str:
    gezeigt = ", ".join(str(z) for z in zeilen[:MAX_GEMELDETE_ZEILEN])
    rest = len(zeilen) - MAX_GEMELDETE_ZEILEN
    if rest > 0:
        gezeigt += f" und {rest} weitere"
    return ("Zeile " if len(zeilen) == 1 else "Die Zeilen ") + gezeigt


def _zeile_an(rohdaten: bytes, position: int) -> int:
    return rohdaten.count(b"\n", 0, position) + 1
