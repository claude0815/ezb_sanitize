"""Schreiben von Ergebnis, Backup, Protokoll und Zwischenstand.

Alle Dateien liegen im Ordner der Originaldatei. Das Original wird erst
ersetzt, wenn Backup und Protokoll geschrieben sind, und zwar über eine
temporäre Datei im selben Ordner. So entsteht nie eine halbe Datei.
"""

from __future__ import annotations

import codecs
import csv
import io
import json
import os
import shutil
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .csvdatei import pruefsumme
from .sitzung import Sitzung

DATEIZEIT = "%Y-%m-%d_%H%M%S"
PROTOKOLL_SPALTEN = ("Zeitpunkt", "Zeile", "PNr", "Spalte", "Alt", "Neu", "Art")


class SpeicherFehler(Exception):
    """Speichern nicht möglich. Das Original ist unverändert."""


class DateiGesperrt(SpeicherFehler):
    """Die Datei ist gesperrt (z. B. in Excel geöffnet) oder schreibgeschützt."""


class DateiVeraendert(SpeicherFehler):
    """Die Originaldatei wurde seit dem Einlesen verändert."""


@dataclass
class Speicherergebnis:
    ergebnis: Path
    backup: Path
    protokoll: Path
    #: Hinweis, falls der Zwischenstand nicht gelöscht werden konnte.
    hinweis: str = ""


# ---------------------------------------------------------------------------
# Dateinamen
# ---------------------------------------------------------------------------


def backup_pfad(original: Path, zeit: datetime) -> Path:
    return original.with_name(f"{original.stem}_backup_{zeit.strftime(DATEIZEIT)}{original.suffix}")


def protokoll_pfad(original: Path, zeit: datetime) -> Path:
    return original.with_name(f"{original.stem}_protokoll_{zeit.strftime(DATEIZEIT)}.csv")


def zwischenstand_pfad(original: Path) -> Path:
    return original.with_name(f"{original.stem}_zwischenstand.json")


# ---------------------------------------------------------------------------
# Speichern
# ---------------------------------------------------------------------------


def speichern(sitzung: Sitzung, zeit: datetime | None = None) -> Speicherergebnis:
    """Speichert das Ergebnis. Reihenfolge laut Anforderung:

    1. Prüfen, ob das Original seit dem Einlesen verändert wurde.
    2. Backup schreiben und per Prüfsumme mit dem Original vergleichen.
    3. Protokoll schreiben.
    4. Ergebnis in eine temporäre Datei schreiben und das Original ersetzen.

    Schlägt Schritt 2 bis 4 fehl, werden die in diesem Versuch angelegten
    Dateien wieder entfernt; das Original bleibt unverändert.
    """
    datei = sitzung.datei
    original = datei.pfad
    zeit = zeit or datetime.now()
    neue_bytes = sitzung.ergebnis_bytes()
    protokoll_bytes = _protokoll_bytes(sitzung)

    # Schritt 0: gesperrt? (vor dem Anlegen irgendwelcher Dateien)
    _pruefe_schreibbar(original)

    # Schritt 1: unverändert seit dem Einlesen?
    aktuell = _lesen(original)
    if pruefsumme(aktuell) != datei.pruefsumme:
        raise DateiVeraendert(
            "Die Datei wurde seit dem Einlesen verändert (vielleicht in einem anderen "
            "Programm gespeichert). Es wurde nichts gespeichert. Bitte die Datei neu prüfen."
        )

    angelegt: list[Path] = []
    try:
        # Schritt 2: Backup
        backup = _neu_schreiben(backup_pfad(original, zeit), aktuell)
        angelegt.append(backup)
        if pruefsumme(_lesen(backup)) != datei.pruefsumme:
            raise SpeicherFehler("Das Backup stimmt nicht mit dem Original überein. Es wurde nichts gespeichert.")

        # Schritt 3: Protokoll
        protokoll = _neu_schreiben(protokoll_pfad(original, zeit), protokoll_bytes)
        angelegt.append(protokoll)

        # Schritt 4: Ergebnis
        _atomar_ersetzen(original, neue_bytes)
    except BaseException as fehler:
        _aufraeumen(angelegt, original, datei.pruefsumme)
        if isinstance(fehler, SpeicherFehler):
            raise
        if isinstance(fehler, PermissionError):
            raise DateiGesperrt(_gesperrt_text()) from None
        if isinstance(fehler, OSError):
            raise SpeicherFehler(
                f"Speichern fehlgeschlagen: {_os_text(fehler)}. Die Originaldatei ist unverändert."
            ) from None
        raise

    hinweis = ""
    try:
        zwischenstand_loeschen(original)
    except OSError:
        hinweis = "Der Zwischenstand konnte nicht gelöscht werden. Bitte die Datei von Hand löschen."
    return Speicherergebnis(original, backup, protokoll, hinweis)


def _protokoll_bytes(sitzung: Sitzung) -> bytes:
    puffer = io.StringIO(newline="")
    schreiber = csv.writer(puffer, delimiter=";", lineterminator=sitzung.datei.zeilenende)
    schreiber.writerow(PROTOKOLL_SPALTEN)
    for e in sitzung.protokoll():
        schreiber.writerow([e.zeitpunkt, e.zeile, e.pnr, e.spalte, e.alt, e.neu, e.art])
    # UTF-8 mit BOM: kann jeden Wert aufnehmen und wird von Excel erkannt.
    return codecs.BOM_UTF8 + puffer.getvalue().encode("utf-8")


def _pruefe_schreibbar(pfad: Path) -> None:
    try:
        with open(pfad, "r+b"):
            pass
    except PermissionError:
        raise DateiGesperrt(_gesperrt_text()) from None
    except FileNotFoundError:
        raise DateiVeraendert("Die Originaldatei ist nicht mehr vorhanden. Es wurde nichts gespeichert.") from None
    except OSError as fehler:
        raise SpeicherFehler(f"Die Datei kann nicht geöffnet werden: {_os_text(fehler)}.") from None


def _lesen(pfad: Path) -> bytes:
    try:
        return pfad.read_bytes()
    except PermissionError:
        raise DateiGesperrt(_gesperrt_text()) from None
    except FileNotFoundError:
        raise DateiVeraendert("Die Originaldatei ist nicht mehr vorhanden. Es wurde nichts gespeichert.") from None


def _neu_schreiben(pfad: Path, daten: bytes) -> Path:
    """Schreibt eine neue Datei, ohne eine vorhandene zu überschreiben."""
    kandidat = pfad
    nummer = 2
    while True:
        try:
            with open(kandidat, "xb") as datei:
                datei.write(daten)
                datei.flush()
                os.fsync(datei.fileno())
            return kandidat
        except FileExistsError:
            kandidat = pfad.with_name(f"{pfad.stem}_{nummer}{pfad.suffix}")
            nummer += 1


def _atomar_ersetzen(ziel: Path, daten: bytes) -> None:
    """Schreibt in eine temporäre Datei im selben Ordner und ersetzt damit
    das Ziel in einem Schritt. Rechte einer vorhandenen Zieldatei bleiben."""
    fd, tmp_name = tempfile.mkstemp(prefix=f".{ziel.name}.", suffix=".tmp", dir=ziel.parent)
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as datei:
            datei.write(daten)
            datei.flush()
            os.fsync(datei.fileno())
        try:
            shutil.copymode(ziel, tmp)
        except OSError:
            pass
        os.replace(tmp, ziel)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise
    _ordner_sync(ziel.parent)


def _ordner_sync(ordner: Path) -> None:
    if os.name != "posix":
        return
    try:
        fd = os.open(ordner, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def _aufraeumen(angelegt: list[Path], original: Path, original_summe: str) -> None:
    """Entfernt Backup und Protokoll eines fehlgeschlagenen Versuchs, aber nur,
    wenn das Original nachweislich unverändert ist."""
    try:
        unveraendert = pruefsumme(original.read_bytes()) == original_summe
    except OSError:
        unveraendert = False
    if not unveraendert:
        return
    for pfad in angelegt:
        try:
            pfad.unlink()
        except OSError:
            pass


def _gesperrt_text() -> str:
    return (
        "Die Datei ist gesperrt oder schreibgeschützt, vielleicht weil sie in Excel oder einem "
        "anderen Programm geöffnet ist. Bitte die Datei dort schließen und erneut versuchen. "
        "Ihre Eingaben bleiben erhalten."
    )


def _os_text(fehler: OSError) -> str:
    return fehler.strerror or type(fehler).__name__


# ---------------------------------------------------------------------------
# Zwischenstand
# ---------------------------------------------------------------------------


class ZwischenstandBeschaedigt(Exception):
    pass


def zwischenstand_speichern(sitzung: Sitzung) -> Path:
    ziel = zwischenstand_pfad(sitzung.datei.pfad)
    text = json.dumps(sitzung.zwischenstand(), ensure_ascii=False, indent=2)
    _atomar_ersetzen(ziel, text.encode("utf-8"))
    return ziel


def zwischenstand_laden(original: Path) -> dict | None:
    """Liefert den Zwischenstand oder None, wenn keiner vorhanden ist."""
    pfad = zwischenstand_pfad(original)
    try:
        text = pfad.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError):
        raise ZwischenstandBeschaedigt("Der Zwischenstand kann nicht gelesen werden.") from None
    try:
        daten = json.loads(text)
    except ValueError:
        raise ZwischenstandBeschaedigt("Der Zwischenstand ist beschädigt.") from None
    if not isinstance(daten, dict):
        raise ZwischenstandBeschaedigt("Der Zwischenstand ist beschädigt.")
    return daten


def zwischenstand_loeschen(original: Path) -> None:
    try:
        zwischenstand_pfad(original).unlink()
    except FileNotFoundError:
        pass
