"""Prüf- und Bereinigungsregeln für E-Mail-Adressen und Telefonnummern.

Dieses Modul ist rein: Es liest und schreibt keine Dateien, öffnet kein
Fenster und greift nicht auf das Netzwerk zu. Es kann deshalb ohne
Oberfläche getestet werden.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# ---------------------------------------------------------------------------
# Einstellungen
# ---------------------------------------------------------------------------

#: Ländervorwahl, die eine Nummer mit führender 0 erhält.
LAENDERVORWAHL = "+49"

#: Ortsvorwahl ohne 0 (Bremen). Nummern ohne 0 und ohne + am Anfang erhalten
#: sie automatisch; Nummern, die schon mit ihr beginnen, nur die
#: Ländervorwahl. Leer ("") schaltet diese Ergänzung ab.
ORTSVORWAHL = "421"

#: Länge einer Ortsnummer ohne Vorwahl, die ergänzt wird. Längere Nummern
#: sind z. B. Mobilnummern ohne 0 und werden nicht ergänzt.
ORTSNUMMER_MIN_ZIFFERN = 5
ORTSNUMMER_MAX_ZIFFERN = 8

#: Erlaubte Anzahl Ziffern nach der Ländervorwahl bei deutschen Nummern.
DE_MIN_ZIFFERN = 6
DE_MAX_ZIFFERN = 12

#: Erlaubte Anzahl Ziffern nach dem „+“ bei Nummern anderer Länder
#: (einschließlich Ländervorwahl).
INT_MIN_ZIFFERN = 8
INT_MAX_ZIFFERN = 15

#: Vorschlag: Nummern mit diesen Anfängen und Längen sind vermutlich
#: Mobilnummern, bei denen die führende 0 fehlt.
MOBIL_ANFAENGE = ("15", "16", "17")
MOBIL_LAENGEN = (10, 11)

#: Vorschlag: Mindestlänge einer Nummer, die mit der Ländervorwahl ohne „+“
#: beginnt (z. B. 491701234567).
OHNE_PLUS_MIN_ZIFFERN = 11

#: Zeichen, an denen ein Feld mehrere Nummern enthalten kann.
NUMMERN_TRENNER = "/,;|\r\n"

#: Höchstlängen einer E-Mail-Adresse.
EMAIL_MAX_LOKAL = 64
EMAIL_MAX_GESAMT = 254

# ---------------------------------------------------------------------------

ZIFFERN = "0123456789"

_ZIFFER = re.compile(r"[0-9]")
_NICHT_ZIFFER = re.compile(r"[^0-9]")
_NULL_IN_KLAMMERN = re.compile(r"\(\s*0\s*\)")
_BUCHSTABEN = re.compile(r"[^\W\d_]+")
_BUCHSTABE_AN_ZIFFER = re.compile(r"\d[^\W\d_]|[^\W\d_]\d")
_EXCEL_ZAHL = re.compile(r"[0-9]+(?:[.,][0-9]+)?[eE]\+?[0-9]+")
#: Zeichen, die beim Zerlegen an Buchstaben am Rand eines Teils übrig bleiben.
_RANDZEICHEN = " \t\r\n.:,;/|-–—_"

# Teil vor dem @: Buchstaben, Ziffern und die in Adressen üblichen
# Sonderzeichen (RFC 5322 „atext“), Punkte nur zwischen den Zeichen.
_LOKAL_ZEICHEN = re.compile(r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~.-]+")
_DOMAIN_ABSCHNITT = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?")
_ENDUNG = re.compile(r"[A-Za-z]{2,}")


@dataclass(frozen=True)
class Pruefergebnis:
    """Ergebnis der Prüfung eines einzelnen Werts.

    ``wert`` ist der bereinigte Wert. Er darf nur übernommen werden, wenn
    ``ok`` wahr ist. Andernfalls nennt ``gruende`` die Ursachen für die
    Rückfrage, und ``vorschlag`` enthält einen gültigen Vorschlag oder None.
    """

    wert: str
    gruende: tuple[str, ...] = ()
    vorschlag: str | None = None

    @property
    def ok(self) -> bool:
        return not self.gruende


# ---------------------------------------------------------------------------
# E-Mail
# ---------------------------------------------------------------------------


def pruefe_email(wert: str) -> Pruefergebnis:
    """Prüft eine E-Mail-Adresse. Leerzeichen am Rand werden entfernt."""
    adresse = wert.strip()
    gruende = email_gruende(adresse)
    if not gruende:
        return Pruefergebnis(adresse)
    return Pruefergebnis(adresse, tuple(gruende), _vorschlag_email(adresse))


def email_gruende(adresse: str) -> list[str]:
    """Liefert die Gründe, warum ``adresse`` ungültig ist (leer = gültig)."""
    if adresse == "":
        return []

    gruende: list[str] = []
    anzahl_at = adresse.count("@")
    if anzahl_at > 1 and re.search(r"[\s,;]", adresse):
        gruende.append("enthält vermutlich mehrere Adressen")
    if any(z.isspace() for z in adresse):
        gruende.append("enthält Leerzeichen")
    if not adresse.isascii():
        gruende.append("enthält Umlaute oder andere unzulässige Sonderzeichen")
    if anzahl_at == 0:
        gruende.append("enthält kein @")
        return gruende
    if anzahl_at > 1:
        if "enthält vermutlich mehrere Adressen" not in gruende:
            gruende.append("enthält mehr als ein @")
        return gruende

    lokal, domain = adresse.split("@")
    gruende.extend(_lokal_gruende(lokal))
    gruende.extend(_domain_gruende(domain))
    if len(adresse) > EMAIL_MAX_GESAMT:
        gruende.append(f"länger als {EMAIL_MAX_GESAMT} Zeichen")
    return _ohne_doppelte(gruende)


def _lokal_gruende(lokal: str) -> list[str]:
    if lokal == "":
        return ["vor dem @ steht nichts"]
    gruende = []
    if len(lokal) > EMAIL_MAX_LOKAL:
        gruende.append(f"vor dem @ stehen mehr als {EMAIL_MAX_LOKAL} Zeichen")
    if lokal.startswith(".") or lokal.endswith("."):
        gruende.append("Punkt am Anfang oder Ende des Teils vor dem @")
    if ".." in lokal:
        gruende.append("doppelte Punkte")
    if lokal.isascii() and not any(z.isspace() for z in lokal):
        if not _LOKAL_ZEICHEN.fullmatch(lokal):
            gruende.append("unzulässige Zeichen vor dem @")
    return gruende


def _domain_gruende(domain: str) -> list[str]:
    if domain == "":
        return ["nach dem @ steht nichts"]
    if "." not in domain:
        if "," in domain:
            return ["Komma statt Punkt in der Domain"]
        return ["Domain ohne Punkt (z. B. fehlt „.de“)"]
    gruende = []
    abschnitte = domain.split(".")
    if any(a == "" for a in abschnitte):
        gruende.append("doppelte Punkte oder Punkt am Anfang oder Ende der Domain")
    zeichen_ok = all(a == "" or _DOMAIN_ABSCHNITT.fullmatch(a) for a in abschnitte)
    if not zeichen_ok and domain.isascii() and not any(z.isspace() for z in domain):
        gruende.append("unzulässige Zeichen in der Domain")
    endung = abschnitte[-1]
    if endung and _DOMAIN_ABSCHNITT.fullmatch(endung) and not _ENDUNG.fullmatch(endung):
        gruende.append("Endung der Domain muss aus mindestens zwei Buchstaben bestehen")
    return gruende


def _vorschlag_email(adresse: str) -> str | None:
    """Versucht übliche Tippfehler zu beheben. Nur gültige Vorschläge."""
    kandidat = adresse
    # „Vorname Name <name@example.org>“
    treffer = re.fullmatch(r"[^<>]*<([^<>]*)>\s*", kandidat)
    if treffer:
        kandidat = treffer.group(1)
    kandidat = re.sub(r"^\s*mailto:", "", kandidat, flags=re.IGNORECASE)
    kandidat = re.sub(r"\s*[(\[{]\s*at\s*[)\]}]\s*", "@", kandidat, flags=re.IGNORECASE)
    kandidat = re.sub(r"\s*[(\[{]\s*(?:dot|punkt)\s*[)\]}]\s*", ".", kandidat, flags=re.IGNORECASE)
    kandidat = re.sub(r"\s+", "", kandidat)
    kandidat = kandidat.replace(",", ".")
    kandidat = re.sub(r"\.{2,}", ".", kandidat)
    kandidat = re.sub(r"@{2,}", "@", kandidat)
    kandidat = kandidat.rstrip(".")
    if kandidat and kandidat != adresse and not email_gruende(kandidat):
        return kandidat
    return None


# ---------------------------------------------------------------------------
# Telefon
# ---------------------------------------------------------------------------


def bereinige_telefon(wert: str) -> str:
    """Bringt eine Nummer in die Form ``+<Ländervorwahl><Nummer>``.

    Prüft nicht, ob das Ergebnis vollständig ist (siehe ``ist_vollstaendig``).
    Die führende 0 wird nur durch die Ländervorwahl ersetzt, sie geht nie
    ersatzlos verloren. Nummern ohne 0 und ohne + erhalten die Ortsvorwahl,
    wenn sie die Länge einer Ortsnummer haben.
    """
    text = wert.strip()
    if not text:
        return ""
    plus = text.startswith("+")
    ziffern = _NICHT_ZIFFER.sub("", text)
    if plus or ziffern.startswith("00"):
        # Bei Nummern mit Ländervorwahl gehört ein „(0)“ nicht zur Nummer.
        ziffern = _NICHT_ZIFFER.sub("", _NULL_IN_KLAMMERN.sub("", text))
    nummer = ("+" if plus else "") + ziffern

    if nummer.startswith("00"):
        nummer = "+" + nummer[2:]
    elif nummer.startswith("0"):
        nummer = LAENDERVORWAHL + nummer[1:]
    if nummer.startswith(LAENDERVORWAHL + "0"):
        nummer = LAENDERVORWAHL + nummer[len(LAENDERVORWAHL) + 1 :]
    if nummer and not nummer.startswith("+"):
        nummer = _ortsvorwahl_ergaenzen(nummer)
    return nummer


def _ortsvorwahl_ergaenzen(ziffern: str) -> str:
    """Ergänzt eine Ortsnummer ohne 0 und ohne + um die Vorwahl.

    ``123456`` wird zu ``+49421123456``, ``421 123456`` zu ``+49421123456``.
    Passt die Länge nicht zu einer Ortsnummer, bleibt die Nummer unverändert
    und führt zu einer Rückfrage.
    """
    if not ORTSVORWAHL:
        return ziffern
    if ziffern.startswith(ORTSVORWAHL):
        teilnehmer, vorne = ziffern[len(ORTSVORWAHL) :], LAENDERVORWAHL
    else:
        teilnehmer, vorne = ziffern, LAENDERVORWAHL + ORTSVORWAHL
    if teilnehmer.startswith("0"):
        return ziffern
    if ORTSNUMMER_MIN_ZIFFERN <= len(teilnehmer) <= ORTSNUMMER_MAX_ZIFFERN:
        return vorne + ziffern
    return ziffern


def ist_vollstaendig(nummer: str) -> bool:
    """True, wenn ``nummer`` eine vollständige bereinigte Nummer ist."""
    return nummer.startswith("+") and _unvollstaendig_grund(nummer) is None


def _unvollstaendig_grund(nummer: str) -> str | None:
    if nummer in ("", "+"):
        return "enthält keine Ziffern"
    if not nummer.startswith("+"):
        if ORTSVORWAHL:
            return (
                "beginnt weder mit 0 noch mit +, und die Länge passt nicht zu einer "
                f"Ortsnummer ({ORTSNUMMER_MIN_ZIFFERN} bis {ORTSNUMMER_MAX_ZIFFERN} Ziffern): "
                "Vorwahl oder führende 0 fehlt"
            )
        return "beginnt weder mit 0 noch mit +: Vorwahl oder führende 0 fehlt"
    ziffern = nummer[1:]
    if not (ziffern.isascii() and ziffern.isdigit()):
        return "enthält unzulässige Zeichen"
    if ziffern.startswith("0"):
        return "nach dem + folgt eine 0"
    if nummer.startswith(LAENDERVORWAHL):
        national = nummer[len(LAENDERVORWAHL) :]
        if national.startswith("0"):
            return f"nach {LAENDERVORWAHL} folgt eine 0"
        return _laengen_grund(len(national), DE_MIN_ZIFFERN, DE_MAX_ZIFFERN, f"nach {LAENDERVORWAHL}")
    return _laengen_grund(len(ziffern), INT_MIN_ZIFFERN, INT_MAX_ZIFFERN, "nach dem +")


def _laengen_grund(anzahl: int, minimum: int, maximum: int, wo: str) -> str | None:
    if anzahl < minimum:
        return f"zu kurz: {anzahl} Ziffern {wo}, erwartet {minimum} bis {maximum}"
    if anzahl > maximum:
        return f"zu lang: {anzahl} Ziffern {wo}, erwartet {minimum} bis {maximum}"
    return None


def pruefe_telefon(wert: str) -> Pruefergebnis:
    """Bereinigt eine Telefonnummer und prüft, ob eine Rückfrage nötig ist."""
    text = wert.strip()
    if not text:
        return Pruefergebnis("")
    nummer = bereinige_telefon(text)

    if _EXCEL_ZAHL.fullmatch(text):
        return Pruefergebnis(
            nummer,
            ("von Excel in eine Zahl umgewandelt (z. B. 1,70123E+09), dabei sind Ziffern verloren gegangen",),
        )

    buchstaben = any(z.isalpha() for z in text)
    an_ziffern = bool(_BUCHSTABE_AN_ZIFFER.search(text))
    if buchstaben and not an_ziffern:
        # Buchstaben sind nur ein Zusatz wie „(Mutter)“ oder „Tel.:“, wenn
        # genau ein Teil des Felds Ziffern enthält. Dann zählt nur dieser Teil.
        teile = _nummernteile(text)
        if len(teile) == 1:
            return pruefe_telefon(teile[0])

    gruende: list[str] = []
    if an_ziffern:
        gruende.append("Buchstaben stehen direkt an Ziffern (vielleicht O statt 0 oder l statt 1)")
    elif buchstaben:
        gruende.append("enthält Buchstaben")
    ungewoehnlich = any(z.isdigit() and z not in ZIFFERN for z in text)
    if ungewoehnlich:
        gruende.append("enthält ungewöhnliche Ziffernzeichen")
    if "+" in text[1:]:
        gruende.append("„+“ steht nicht am Anfang")
    mehrere = _mehrere_nummern(text)
    if mehrere:
        gruende.append("enthält vermutlich mehrere Nummern")
    getrennt = _getrennte_nullen(text)
    if getrennt:
        gruende.append(
            "beginnt mit zwei getrennten Nullen: unklar, ob „00“ für eine Auslandsvorwahl "
            "gemeint ist oder eine 0 zu viel dasteht"
        )
    if not (buchstaben or mehrere or getrennt):
        grund = _unvollstaendig_grund(nummer)
        if grund:
            gruende.append(grund)

    if not gruende:
        return Pruefergebnis(nummer)
    vorschlag = None
    if not (mehrere or ungewoehnlich or getrennt or an_ziffern):
        vorschlag = _vorschlag_telefon(text, nummer, buchstaben)
    return Pruefergebnis(nummer, tuple(gruende), vorschlag)


def _nummernteile(text: str) -> list[str]:
    """Zerlegt das Feld an Buchstaben und liefert die Teile mit Ziffern."""
    teile = (teil.strip(_RANDZEICHEN) for teil in _BUCHSTABEN.split(text))
    return [teil for teil in teile if any(z.isdigit() for z in teil)]


def _getrennte_nullen(text: str) -> bool:
    """Beginnt die Nummer mit 00, obwohl die beiden Nullen im Feld durch
    andere Zeichen getrennt sind (z. B. „0 0421 123456“)?

    Nach der Bereinigung würde daraus eine Auslandsnummer (hier +421…),
    obwohl ebenso gut eine 0 zu viel dastehen kann.
    """
    if text.startswith("+") or not _NICHT_ZIFFER.sub("", text).startswith("00"):
        return False
    erste = _ZIFFER.search(text)
    return not text.startswith("00", erste.start())


def _mehrere_nummern(text: str) -> bool:
    """Steht vor einem Trennzeichen schon eine vollständige Nummer und folgen
    danach weitere Ziffern?"""
    for i, zeichen in enumerate(text):
        if zeichen in NUMMERN_TRENNER:
            if ist_vollstaendig(bereinige_telefon(text[:i])) and re.search(r"[0-9]", text[i + 1 :]):
                return True
    return False


def _vorschlag_telefon(text: str, nummer: str, buchstaben: bool) -> str | None:
    if buchstaben:
        kandidaten = [e.wert for e in map(pruefe_telefon, _nummernteile(text)) if e.ok]
        return kandidaten[0] if len(kandidaten) == 1 else None

    if ist_vollstaendig(nummer):
        return nummer
    if not (nummer.isascii() and nummer.isdigit()):
        return None
    if nummer.startswith(MOBIL_ANFAENGE) and len(nummer) in MOBIL_LAENGEN:
        kandidat = LAENDERVORWAHL + nummer
    elif nummer.startswith(LAENDERVORWAHL[1:]) and len(nummer) >= OHNE_PLUS_MIN_ZIFFERN:
        kandidat = "+" + nummer
    else:
        return None
    kandidat = bereinige_telefon(kandidat)
    return kandidat if ist_vollstaendig(kandidat) else None


# ---------------------------------------------------------------------------


def _ohne_doppelte(gruende: list[str]) -> list[str]:
    return list(dict.fromkeys(gruende))


#: Welche Prüfung für welche Spalte gilt.
PRUEFUNG_JE_SPALTE = {
    "Sorgebe_Email": pruefe_email,
    "Sorgebe_Telefon": pruefe_telefon,
    "Sorgebe_Mobil": pruefe_telefon,
}
