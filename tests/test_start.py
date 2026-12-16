"""Programmstart: Hinweise bei fehlendem tkinter oder fehlender Oberfläche."""

import os
import subprocess
import sys
import unittest
from pathlib import Path

PROJEKT = Path(__file__).resolve().parent.parent

try:
    import tkinter  # noqa: F401

    TKINTER = True
except ImportError:
    TKINTER = False


def starte(vorbereitung: str, umgebung=None) -> subprocess.CompletedProcess:
    programm = (
        "import sys, runpy\n"
        f"{vorbereitung}\n"
        "sys.argv = ['bereinigen.py']\n"
        "runpy.run_path('bereinigen.py', run_name='__main__')\n"
    )
    return subprocess.run(
        [sys.executable, "-c", programm], cwd=PROJEKT, capture_output=True, text=True, env=umgebung, timeout=60
    )


class Start(unittest.TestCase):
    def test_hinweis_wenn_tkinter_fehlt(self):
        ergebnis = starte("sys.modules['tkinter'] = None")
        self.assertEqual(ergebnis.returncode, 1)
        self.assertIn("tkinter", ergebnis.stderr)
        self.assertIn("python3-tk", ergebnis.stderr)
        self.assertIn("brew install python-tk", ergebnis.stderr)
        self.assertNotIn("Traceback", ergebnis.stderr)

    @unittest.skipUnless(TKINTER and sys.platform.startswith("linux"), "nur unter Linux mit tkinter")
    def test_hinweis_ohne_grafische_oberflaeche(self):
        umgebung = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY")}
        ergebnis = starte("", umgebung)
        self.assertEqual(ergebnis.returncode, 1)
        self.assertIn("keine grafische Oberfläche", ergebnis.stderr)
        self.assertNotIn("Traceback", ergebnis.stderr)


if __name__ == "__main__":
    unittest.main()
