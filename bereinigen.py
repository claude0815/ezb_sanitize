"""CSV-Kontaktdaten prüfen und bereinigen.

Start:  python bereinigen.py            (Datei im Fenster auswählen)
        python bereinigen.py daten.csv  (Datei vorauswählen)
"""

import sys

MINDESTVERSION = (3, 10)

TKINTER_HINWEIS = """\
Das Programm braucht das Python-Modul „tkinter“ für sein Fenster, es ist aber nicht installiert.

So lässt es sich nachinstallieren:
  Debian, Ubuntu, Mint:  sudo apt install python3-tk
  Fedora:                sudo dnf install python3-tkinter
  openSUSE:              sudo zypper install python3-tk
  Arch Linux:            sudo pacman -S tk
  macOS mit Homebrew:    brew install python-tk
  Windows:               Python von python.org erneut installieren und dabei
                         „tcl/tk and IDLE“ auswählen.

Danach das Programm erneut mit „python bereinigen.py“ starten."""


def main(argumente=None):
    argumente = sys.argv[1:] if argumente is None else argumente
    if sys.version_info < MINDESTVERSION:
        print(
            "Dieses Programm benötigt Python %d.%d oder neuer." % MINDESTVERSION,
            file=sys.stderr,
        )
        return 1
    try:
        import tkinter  # noqa: F401
    except ImportError:
        print(TKINTER_HINWEIS, file=sys.stderr)
        return 1

    from pathlib import Path

    from kontaktbereinigung.fehlerausgabe import fehler_ohne_werte
    from kontaktbereinigung.fenster import starten

    sys.excepthook = fehler_ohne_werte
    pfad = Path(argumente[0]) if argumente else None
    return starten(pfad)


if __name__ == "__main__":
    sys.exit(main())
