# Kontaktdaten prüfen und bereinigen

Kleines Programm mit Fenster, das eine CSV-Datei mit Kontaktdaten von
Sorgeberechtigten prüft:

- E-Mail-Adressen werden auf übliche Schreibweise geprüft.
- Telefon- und Mobilnummern werden einheitlich ins internationale Format
  gebracht, z. B. `0170-123 45 67` → `+491701234567`.
- Bei unklaren Fällen fragt das Programm nach und macht, wenn möglich, einen
  Vorschlag. Vorschläge werden nie ohne Bestätigung übernommen.

Die Originaldatei wird erst verändert, wenn Sie am Ende auf „Speichern“
klicken. Vorher wird ein Backup angelegt.

## Installation

1. **Python 3.10 oder neuer** installieren.
   - Windows und macOS: von [python.org](https://www.python.org/downloads/).
     Unter Windows bei der Installation „tcl/tk and IDLE“ angehakt lassen.
   - Linux: Python ist meist vorhanden.
2. **tkinter** (für das Fenster) muss vorhanden sein. Fehlt es, nennt das
   Programm beim Start den passenden Befehl, zum Beispiel:
   - Debian, Ubuntu, Mint: `sudo apt install python3-tk`
   - Fedora: `sudo dnf install python3-tkinter`
   - macOS mit Homebrew: `brew install python-tk`
3. Diesen Ordner herunterladen oder kopieren. Weitere Pakete sind nicht nötig:
   Das Programm verwendet nur die Python-Standardbibliothek.

## Start

Im Ordner des Programms:

```bash
python bereinigen.py
```

Unter Windows ggf. `py bereinigen.py`, unter macOS und Linux ggf.
`python3 bereinigen.py`. Optional kann die Datei gleich mitgegeben werden:
`python bereinigen.py pfad/zu/daten.csv`.

## Ablauf

1. **Datei auswählen.**
2. **Prüfen.** Das Programm zeigt, wie viele Werte automatisch bereinigt
   werden und wie viele Rückfragen es gibt.
3. **Rückfragen beantworten.** Für jeden unklaren Wert:
   - **Übernehmen** (auch mit Enter): Die Eingabe wird nach denselben Regeln
     bereinigt und geprüft. Ist sie weiter ungültig, bleibt die Rückfrage stehen.
   - **Feld leeren**
   - **Unverändert lassen:** Der ursprüngliche Wert bleibt exakt erhalten.
   - **Zurück** zur vorherigen Rückfrage
   - **Abbrechen und später weitermachen:** Die Entscheidungen werden als
     Zwischenstand gespeichert. Das Schließen des Fensters wirkt genauso.
4. **Zusammenfassung** mit allen Änderungen und „Speichern“.
5. **Abschluss** mit den Pfaden von Ergebnis, Backup und Protokoll.

## Eingabedatei

- Trennzeichen Semikolon, erste Zeile mit den Spaltennamen:
  `PNr;Sorgebe_Nachname;Sorgebe_Vorname;Sorgebe_Email;Sorgebe_Telefon;Sorgebe_Mobil`
- Die Spalten werden über ihren Namen gefunden (Reihenfolge egal). Weitere
  Spalten sind erlaubt und bleiben unverändert.
- Je nach Export heißen die Spalten auch mit angehängter 2, z. B.
  `Sorgebe_Email2` oder `PNr2`. Sie haben dieselbe Bedeutung und werden genauso
  geprüft. Stehen beide Varianten in einer Datei (`Sorgebe_Email` und
  `Sorgebe_Email2`), werden beide geprüft; Rückfragen zur `2`-Spalte zeigen den
  Namen aus `Sorgebe_Nachname2` und `Sorgebe_Vorname2`.
- Zeichenkodierung UTF-8 (mit oder ohne BOM) oder Windows-1252. Andere
  Kodierungen werden abgelehnt, statt zu raten.
- Alle Werte bleiben Text, führende Nullen (z. B. in `PNr`) bleiben erhalten.
- Enthält eine Zeile zu viele oder zu wenige Spalten, meldet das Programm die
  Zeilennummern und bricht ab, ohne etwas zu verändern.

## Dateien

Alle Dateien liegen im Ordner der Originaldatei, z. B. für `daten.csv`:

| Datei | Zweck |
|---|---|
| `daten.csv` | Ergebnis, ersetzt das Original |
| `daten_backup_2026-01-31_141500.csv` | byteweise Kopie des Originals |
| `daten_protokoll_2026-01-31_141500.csv` | Änderungsprotokoll (`Zeitpunkt;Zeile;PNr;Spalte;Alt;Neu;Art`) |
| `daten_zwischenstand.json` | nur nach einem Abbruch vorhanden |

Kodierung, BOM, Trennzeichen, Zeilenenden, Anführungszeichen sowie Spalten-
und Zeilenreihenfolge bleiben wie im Original. Nur die geänderten Felder werden
ersetzt; alles andere bleibt byteweise gleich.

## Datenschutz

- Das Programm arbeitet **vollständig offline**: keine Netzwerkzugriffe, keine
  Telemetrie, keine Update-Prüfung, keine Abfrage von E-Mail-Domains. Ein
  automatischer Test stellt sicher, dass der Code keine Netzwerkmodule lädt.
- Auf der Konsole und in Fehlermeldungen stehen nie Werte aus der Datei, nur
  Zeilennummern und Spaltennamen. Im Fenster werden die Werte angezeigt.
- **Ergebnis, Backup, Protokoll und Zwischenstand enthalten schutzwürdige
  personenbezogene Daten.** Bitte nur an einem geschützten Ort ablegen, nicht
  unverschlüsselt weitergeben und Backup, Protokoll und Zwischenstand löschen,
  sobald sie nicht mehr gebraucht werden.
- Die `.gitignore` verhindert, dass CSV-Dateien und Zwischenstände
  versehentlich in Git landen. Ausnahme sind die erfundenen Beispieldaten in
  `tests/beispieldaten/`.

### Hinweis zu Excel

Excel wandelt Nummern wie `+491701234567` beim Öffnen einer CSV-Datei oft in
eine Zahl um (`4,91702E+11`). Wird die Datei danach aus Excel gespeichert, sind
Ziffern verloren. Die bereinigte Datei daher nicht in Excel bearbeiten und
speichern, oder sie über „Daten › Aus Text/CSV“ importieren und die
Telefonspalten als Text festlegen. Das Programm erkennt solche zerstörten Werte
(z. B. `1,70123E+09`) und fragt nach.

## Regeln im Überblick

**E-Mail** (`Sorgebe_Email`): Leerzeichen am Rand werden entfernt. Gültig ist
genau eine Adresse mit genau einem `@`, ohne Leerzeichen und Umlaute, ohne
Punkt am Anfang oder Ende des Teils vor dem `@`, ohne doppelte Punkte, mit
mindestens einem Punkt in der Domain und einer Endung aus mindestens zwei
Buchstaben, höchstens 64 Zeichen vor dem `@` und 254 Zeichen insgesamt.

**Telefon** (`Sorgebe_Telefon`, `Sorgebe_Mobil`):

1. Alles außer Ziffern entfernen, außer einem `+` ganz am Anfang. Bei Nummern
   mit Ländervorwahl auch ein `(0)`.
2. `00` am Anfang wird zu `+`.
3. Eine einzelne `0` am Anfang wird zu `+49`.
4. Eine `0` direkt nach `+49` wird entfernt.
5. Eine Nummer ohne `0` und ohne `+` am Anfang ist eine Bremer Ortsnummer:
   `123456` wird zu `+49421123456`, `421 123456` (Vorwahl ohne 0) zu
   `+49421123456`. Das gilt nur, wenn die Ortsnummer 5 bis 8 Ziffern hat.

Zusätze in Buchstaben wie `(Mutter)`, `Tel.:` oder `privat` werden ohne
Rückfrage entfernt, wenn daneben genau eine eindeutige Nummer steht:
`0170 1234567 (Mutter)` → `+491701234567`. Der ursprüngliche Wert bleibt im
Protokoll und im Backup erhalten.

Nachgefragt wird, wenn

- die Nummer nach der Bereinigung nicht vollständig ist,
- neben den Buchstaben weitere Ziffern stehen (`0421 123456 App. 12`) oder
  das Feld nur Text enthält (`k.A.`),
- ein Buchstabe direkt an einer Ziffer steht (`0170 123456O`, vielleicht O
  statt 0),
- das Feld vermutlich mehrere Nummern enthält,
- ein `+` nicht am Anfang steht oder
- die beiden Nullen eines `00` durch andere Zeichen getrennt sind
  (`0 0421 123456`).

Längere Nummern ohne `0` und ohne `+` werden nicht ergänzt, denn das sind meist
Mobilnummern ohne 0 (`170 1234567`) oder Nummern mit Ländervorwahl ohne `+`
(`49 170 1234567`). Für sie gibt es eine Rückfrage mit Vorschlag.

Ländervorwahl, Ortsvorwahl und Längengrenzen stehen als Konstanten am Anfang
von `kontaktbereinigung/regeln.py`. Mit `ORTSVORWAHL = ""` lässt sich das
Ergänzen der Ortsvorwahl abschalten.

## Annahmen

In der Anforderung mit (A) markierte Punkte wurden so umgesetzt:

- Python ab 3.10; zusätzliche Spalten bleiben erhalten.
- Kodierung: UTF-8 mit/ohne BOM, sonst Windows-1252, sonst Abbruch.
  UTF-16-Dateien werden mit Hinweis abgelehnt.
- Falsche Spaltenzahl führt zum Abbruch ohne Änderung.
- E-Mail: Leerzeichen am Rand werden automatisch entfernt.
- Eine `0` nach `+49` wird entfernt (nur bei `+49`).
- Deutsche Nummern: 6 bis 12 Ziffern nach `+49`; andere Länder: 8 bis 15
  Ziffern nach dem `+`.
- „Zurück“ springt zur vorherigen Rückfrage; nach einer Entscheidung geht es
  mit der nächsten noch offenen weiter.
- Schließen des Fensters während der Rückfragen oder in der Zusammenfassung
  wirkt wie „Abbrechen und später weitermachen“.

Abweichend von der Anforderung (so gewünscht):

- Buchstaben in einem Telefonfeld führen nicht mehr in jedem Fall zu einer
  Rückfrage. Steht neben dem Text genau eine eindeutige Nummer, wird der Text
  ohne Rückfrage entfernt.
- Nummern ohne `0` und ohne `+` am Anfang erhalten ohne Rückfrage `+49421`,
  solche, die mit `421` beginnen, `+49`. Voraussetzung ist eine Ortsnummer mit
  5 bis 8 Ziffern.

Details stehen unter „Regeln im Überblick“.

Zusätzlich getroffene Entscheidungen:

- **Zeilennummern** zählen wie in Excel: Die Kopfzeile ist Zeile 1.
- Völlig **leere Zeilen** werden beibehalten und nicht geprüft.
- Spaltennamen werden ohne Rücksicht auf Groß-/Kleinschreibung und Leerzeichen
  am Rand erkannt.
- Nach `+49` darf auch nach der Bereinigung keine weitere `0` folgen, sonst
  wird nachgefragt.
- `00` gilt nur dann als Auslandsvorwahl, wenn die beiden Nullen im Feld direkt
  nebeneinanderstehen. Bei `0 0421 123456`, `0-0170 …` oder `(0) 0421 …` wird
  ohne Vorschlag nachgefragt, weil sonst still eine Auslandsnummer entstünde
  (hier `+421…`), obwohl ebenso gut eine 0 zu viel dastehen kann.
- Von Excel in Exponentialschreibweise umgewandelte Nummern werden erkannt
  und erhalten nie einen Vorschlag.
- Das **Protokoll** wird in UTF-8 mit BOM geschrieben, damit Excel Umlaute
  richtig anzeigt.
- Schlägt das Speichern fehl, werden Backup und Protokoll dieses Versuchs
  wieder entfernt; das Original bleibt unverändert.
- Ein Zwischenstand, der nicht mehr zur Datei passt oder bei dem „Neu
  beginnen“ gewählt wurde, wird nicht gelöscht, sondern beim nächsten Abbruch
  überschrieben bzw. nach erfolgreichem Speichern gelöscht.

## Tests

```bash
python -m unittest
```

Die Oberflächentests werden übersprungen, wenn kein Bildschirm verfügbar ist.
Unter Linux ohne Bildschirm lassen sie sich mit `xvfb-run python -m unittest`
ausführen. Alle Testdaten sind erfunden.

## Aufbau

| Datei | Inhalt |
|---|---|
| `bereinigen.py` | Start, Prüfung von Python-Version und tkinter |
| `kontaktbereinigung/regeln.py` | Prüf- und Bereinigungsregeln, Konstanten |
| `kontaktbereinigung/csvdatei.py` | Kodierung erkennen, CSV lesen und schreiben |
| `kontaktbereinigung/sitzung.py` | Ablauf ohne Fenster: Rückfragen, Protokoll |
| `kontaktbereinigung/speichern.py` | Backup, Protokoll, Ergebnis, Zwischenstand |
| `kontaktbereinigung/fenster.py` | Oberfläche mit tkinter |
| `kontaktbereinigung/fehlerausgabe.py` | Fehlerausgabe ohne Dateiwerte |
| `tests/` | Tests mit `unittest` und erfundenen Beispieldaten |
