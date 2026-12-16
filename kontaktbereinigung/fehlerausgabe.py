"""Ausgabe unerwarteter Fehler ohne Werte aus der Datei.

Die Meldung einer Ausnahme kann Werte aus der Datei enthalten. Deshalb
werden nur der Typ der Ausnahme und die Codestellen ausgegeben.
"""

from __future__ import annotations

import sys
import traceback
from pathlib import Path
from types import TracebackType
from typing import TextIO


def fehler_ohne_werte(
    typ: type[BaseException],
    _wert: BaseException | None,
    tb: TracebackType | None,
    ausgabe: TextIO | None = None,
) -> None:
    ausgabe = ausgabe or sys.stderr
    print(
        f"Unerwarteter Fehler: {typ.__name__}. Details zum Inhalt werden aus Datenschutzgründen nicht ausgegeben.",
        file=ausgabe,
    )
    for stelle in traceback.extract_tb(tb):
        print(f"  {Path(stelle.filename).name}, Zeile {stelle.lineno}, in {stelle.name}", file=ausgabe)
