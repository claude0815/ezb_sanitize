"""Ablauf einer Prüfung ohne Fenster: Befunde, Rückfragen, Entscheidungen.

Die Oberfläche ruft nur Methoden dieser Klasse auf. Dadurch lässt sich der
gesamte Ablauf ohne Fenster testen.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

from .csvdatei import CsvDatei, anhang, bedeutung, lies_datei
from .regeln import PRUEFUNG_JE_SPALTE, Pruefergebnis

ZEITFORMAT = "%Y-%m-%d %H:%M:%S"
ZWISCHENSTAND_VERSION = 1


class Art:
    """Werte der Spalte „Art“ im Protokoll."""

    AUTOMATISCH = "automatisch"
    KORRIGIERT = "korrigiert"
    GELEERT = "geleert"
    UNVERAENDERT = "unverändert gelassen"

    ENTSCHEIDUNGEN = (KORRIGIERT, GELEERT, UNVERAENDERT)


@dataclass
class Entscheidung:
    art: str
    neu: str
    zeitpunkt: str


@dataclass
class Befund:
    """Ein Wert, der nicht unverändert in Ordnung ist."""

    index: int  # Index in CsvDatei.datensaetze
    zeile: int
    spalte: str
    pnr: str
    name: str
    alt: str
    #: Bei automatischer Bereinigung der neue Wert, sonst None.
    automatisch: str | None = None
    gruende: tuple[str, ...] = ()
    vorschlag: str | None = None
    entscheidung: Entscheidung | None = None
    zeitpunkt: str = ""

    @property
    def ist_rueckfrage(self) -> bool:
        return self.automatisch is None

    @property
    def neu(self) -> str | None:
        """Der Wert, der gespeichert wird, oder None, solange offen."""
        if self.automatisch is not None:
            return self.automatisch
        return self.entscheidung.neu if self.entscheidung else None

    @property
    def art(self) -> str | None:
        if self.automatisch is not None:
            return Art.AUTOMATISCH
        return self.entscheidung.art if self.entscheidung else None

    @property
    def vorbelegung(self) -> str:
        """Inhalt des Eingabefelds: bisherige Entscheidung, sonst Vorschlag,
        sonst bisheriger Wert."""
        if self.entscheidung is not None:
            return self.entscheidung.neu
        return self.vorschlag if self.vorschlag is not None else self.alt


@dataclass
class ProtokollEintrag:
    zeitpunkt: str
    zeile: int
    pnr: str
    spalte: str
    alt: str
    neu: str
    art: str


class ZwischenstandUngueltig(Exception):
    """Der Zwischenstand passt nicht zur Datei oder ist beschädigt."""


def jetzt() -> str:
    return datetime.now().strftime(ZEITFORMAT)


class Sitzung:
    def __init__(self, datei: CsvDatei, uhr: Callable[[], str] = jetzt):
        self.datei = datei
        self.uhr = uhr
        self.automatisch: list[Befund] = []
        self.rueckfragen: list[Befund] = []
        self.position = 0
        self._pruefen()

    @classmethod
    def oeffnen(cls, pfad: str | Path, uhr: Callable[[], str] = jetzt) -> "Sitzung":
        return cls(lies_datei(pfad), uhr)

    # -- Prüfen -------------------------------------------------------------

    def _pruefen(self) -> None:
        datei = self.datei
        zeitpunkt = self.uhr()
        spalten = sorted(
            (s for s in datei.spalten if bedeutung(s) in PRUEFUNG_JE_SPALTE), key=lambda s: datei.spalten[s]
        )
        for index, satz in enumerate(datei.datensaetze):
            if satz.leer:
                continue
            for spalte in spalten:
                alt = datei.wert(satz, spalte)
                ergebnis = _pruefung(spalte)(alt)
                satz_anhang = anhang(spalte)
                if ergebnis.ok and ergebnis.wert == alt:
                    continue
                befund = Befund(
                    index=index,
                    zeile=satz.zeile,
                    spalte=spalte,
                    pnr=datei.wert_passend(satz, "PNr", satz_anhang),
                    name=_name(
                        datei.wert_passend(satz, "Sorgebe_Nachname", satz_anhang),
                        datei.wert_passend(satz, "Sorgebe_Vorname", satz_anhang),
                    ),
                    alt=alt,
                    zeitpunkt=zeitpunkt,
                )
                if ergebnis.ok:
                    befund.automatisch = ergebnis.wert
                    self.automatisch.append(befund)
                else:
                    befund.gruende = ergebnis.gruende
                    befund.vorschlag = ergebnis.vorschlag
                    self.rueckfragen.append(befund)

    # -- Rückfragen ---------------------------------------------------------

    @property
    def aktuelle(self) -> Befund | None:
        if 0 <= self.position < len(self.rueckfragen):
            return self.rueckfragen[self.position]
        return None

    @property
    def offene(self) -> int:
        return sum(1 for r in self.rueckfragen if r.entscheidung is None)

    @property
    def fertig(self) -> bool:
        return self.offene == 0

    def pruefe_eingabe(self, befund: Befund, eingabe: str) -> Pruefergebnis:
        return _pruefung(befund.spalte)(eingabe)

    def uebernehmen(self, eingabe: str) -> Pruefergebnis:
        """Prüft die Eingabe für die aktuelle Rückfrage nach denselben Regeln.

        Ist sie gültig, wird sie übernommen und zur nächsten offenen
        Rückfrage gewechselt. Andernfalls bleibt die Rückfrage stehen.
        """
        befund = self._aktuelle_pruefen()
        ergebnis = self.pruefe_eingabe(befund, eingabe)
        if ergebnis.ok:
            if ergebnis.wert == "":
                art = Art.GELEERT
            elif ergebnis.wert == befund.alt:
                art = Art.UNVERAENDERT
            else:
                art = Art.KORRIGIERT
            self._entscheiden(befund, art, ergebnis.wert)
        return ergebnis

    def leeren(self) -> None:
        self._entscheiden(self._aktuelle_pruefen(), Art.GELEERT, "")

    def unveraendert_lassen(self) -> None:
        befund = self._aktuelle_pruefen()
        self._entscheiden(befund, Art.UNVERAENDERT, befund.alt)

    def zurueck(self) -> bool:
        if self.position > 0:
            self.position -= 1
            return True
        return False

    def zur_ersten_offenen(self) -> None:
        """Springt zur ersten offenen Rückfrage oder hinter die letzte."""
        self.position = self._naechste_offene(0)

    def _entscheiden(self, befund: Befund, art: str, neu: str) -> None:
        befund.entscheidung = Entscheidung(art, neu, self.uhr())
        nach = self._naechste_offene(self.position + 1)
        self.position = nach if nach < len(self.rueckfragen) else self._naechste_offene(0)

    def _naechste_offene(self, ab: int) -> int:
        for i in range(ab, len(self.rueckfragen)):
            if self.rueckfragen[i].entscheidung is None:
                return i
        return len(self.rueckfragen)

    def _aktuelle_pruefen(self) -> Befund:
        befund = self.aktuelle
        if befund is None:
            raise IndexError("keine aktuelle Rückfrage")
        return befund

    # -- Ergebnis -----------------------------------------------------------

    def anzahlen(self) -> dict[str, int]:
        anzahl = {Art.AUTOMATISCH: len(self.automatisch)}
        for art in Art.ENTSCHEIDUNGEN:
            anzahl[art] = sum(1 for r in self.rueckfragen if r.art == art)
        anzahl["offen"] = self.offene
        anzahl["rueckfragen"] = len(self.rueckfragen)
        return anzahl

    def aenderungen(self) -> list[Befund]:
        """Alle Befunde mit Ergebnis, sortiert nach Zeile und Spalte."""
        befunde = [b for b in self.automatisch + self.rueckfragen if b.art is not None]
        return sorted(befunde, key=lambda b: (b.index, self.datei.spalten[b.spalte]))

    def neue_werte(self) -> dict[tuple[int, str], str]:
        """Werte, die in der Datei ersetzt werden."""
        return {
            (b.index, b.spalte): b.neu
            for b in self.aenderungen()
            if b.art != Art.UNVERAENDERT and b.neu is not None
        }

    def ergebnis_bytes(self) -> bytes:
        if not self.fertig:
            raise ValueError("Es sind noch Rückfragen offen.")
        return self.datei.mit_aenderungen(self.neue_werte())

    def protokoll(self) -> list[ProtokollEintrag]:
        eintraege = []
        for b in self.aenderungen():
            zeitpunkt = b.zeitpunkt if b.entscheidung is None else b.entscheidung.zeitpunkt
            eintraege.append(ProtokollEintrag(zeitpunkt, b.zeile, b.pnr, b.spalte, b.alt, b.neu or "", b.art or ""))
        return eintraege

    # -- Zwischenstand ------------------------------------------------------

    def zwischenstand(self) -> dict:
        return {
            "version": ZWISCHENSTAND_VERSION,
            "datei": self.datei.pfad.name,
            "pruefsumme_sha256": self.datei.pruefsumme,
            "gespeichert": self.uhr(),
            "entscheidungen": [
                {
                    "zeile": r.zeile,
                    "spalte": r.spalte,
                    "art": r.entscheidung.art,
                    "neu": r.entscheidung.neu,
                    "zeitpunkt": r.entscheidung.zeitpunkt,
                }
                for r in self.rueckfragen
                if r.entscheidung is not None
            ],
        }

    def zwischenstand_passt(self, daten: dict) -> bool:
        return isinstance(daten, dict) and daten.get("pruefsumme_sha256") == self.datei.pruefsumme

    def zwischenstand_anwenden(self, daten: dict) -> int:
        """Übernimmt die Entscheidungen aus einem Zwischenstand.

        Zuordnung über Zeilennummer und Spalte. Entscheidungen, die nicht
        mehr passen, werden übergangen. Liefert die Zahl der übernommenen.
        """
        if not self.zwischenstand_passt(daten):
            raise ZwischenstandUngueltig("Die Datei wurde seit dem Zwischenstand verändert.")
        eintraege = daten.get("entscheidungen")
        if not isinstance(eintraege, list):
            raise ZwischenstandUngueltig("Der Zwischenstand ist beschädigt.")

        nach_schluessel = {(r.zeile, r.spalte): r for r in self.rueckfragen}
        uebernommen = 0
        for eintrag in eintraege:
            try:
                befund = nach_schluessel.get((int(eintrag["zeile"]), str(eintrag["spalte"])))
                art, neu = str(eintrag["art"]), str(eintrag["neu"])
                zeitpunkt = str(eintrag.get("zeitpunkt") or self.uhr())
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
            if befund is None or not self._entscheidung_gueltig(befund, art, neu):
                continue
            befund.entscheidung = Entscheidung(art, neu, zeitpunkt)
            uebernommen += 1
        self.zur_ersten_offenen()
        return uebernommen

    def _entscheidung_gueltig(self, befund: Befund, art: str, neu: str) -> bool:
        if art == Art.GELEERT:
            return neu == ""
        if art == Art.UNVERAENDERT:
            return neu == befund.alt
        if art == Art.KORRIGIERT:
            ergebnis = self.pruefe_eingabe(befund, neu)
            return ergebnis.ok and ergebnis.wert == neu and neu not in ("", befund.alt)
        return False


def _pruefung(spalte: str) -> Callable[[str], Pruefergebnis]:
    """Prüfregel einer Spalte, auch mit Anhang („Sorgebe_Email2“)."""
    return PRUEFUNG_JE_SPALTE[bedeutung(spalte)]


def _name(nachname: str, vorname: str) -> str:
    nachname, vorname = nachname.strip(), vorname.strip()
    if nachname and vorname:
        return f"{nachname}, {vorname}"
    return nachname or vorname
