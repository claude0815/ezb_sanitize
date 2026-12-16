"""Oberfläche: kompletter Ablauf im Fenster.

Wird übersprungen, wenn tkinter fehlt oder kein Bildschirm verfügbar ist
(unter Linux z. B. mit „xvfb-run python -m unittest“ ausführbar).
"""

import unittest
from unittest import mock

from tests.hilfen import OrdnerTest

try:
    import tkinter as tk

    _probe = tk.Tk()
    _probe.destroy()
    GUI = True
except Exception:  # ImportError oder TclError ohne Bildschirm
    GUI = False

if GUI:
    from kontaktbereinigung import speichern as sp
    from kontaktbereinigung.fenster import Hauptfenster


def texte(widget) -> list[str]:
    """Alle sichtbaren Texte (Beschriftungen und Felder) im Fenster."""
    gefunden = []
    for kind in widget.winfo_children():
        try:
            text = kind.cget("text")
            if text:
                gefunden.append(str(text))
        except tk.TclError:
            pass
        if hasattr(kind, "_var"):
            gefunden.append(kind._var.get())
        gefunden.extend(texte(kind))
    return gefunden


@unittest.skipUnless(GUI, "tkinter oder Bildschirm nicht verfügbar")
class Fenster(OrdnerTest):
    def setUp(self):
        super().setUp()
        self.dialoge = mock.patch("kontaktbereinigung.fenster.messagebox").start()
        self.addCleanup(mock.patch.stopall)
        self.pfad = self.beispiel("beispiel.csv")
        self.root = tk.Tk()
        self.addCleanup(self._schliessen)
        self.app = Hauptfenster(self.root, self.pfad)
        self.root.update()

    def _schliessen(self):
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def sichtbar(self) -> str:
        self.root.update()
        return "\n".join(texte(self.app.inhalt))

    def test_kompletter_ablauf(self):
        app = self.app
        app.pruefen()
        text = self.sichtbar()
        self.assertIn("Automatisch bereinigt: 11 Werte", text)
        self.assertIn("Rückfragen: 12", text)

        app.rueckfragen_beginnen()
        text = self.sichtbar()
        self.assertEqual(app.phase, "rueckfragen")
        for erwartet in ("Rückfrage 1 von 12", "Zeile:", "4", "00108", "Weiß, Ömer", "Sorgebe_Email",
                         "name@example,org", "Komma statt Punkt"):
            self.assertIn(erwartet, text)
        self.assertEqual(app.eingabe.get(), "name@example.org", "Vorschlag im Eingabefeld")

        # Ungültige Eingabe: Rückfrage bleibt mit Grund stehen.
        app.eingabe.set("immer@noch@falsch")
        app.uebernehmen()
        self.assertIn("weiterhin ungültig", self.sichtbar())
        self.assertIn("Rückfrage 1 von 12", self.sichtbar())

        # Enter übernimmt.
        app.eingabe.set("name@example.org")
        app.eingabe_feld.focus_force()
        self.root.update()
        app.eingabe_feld.event_generate("<Return>")
        self.assertIn("Rückfrage 2 von 12", self.sichtbar())

        app.leeren()
        app.unveraendert()
        self.assertIn("Rückfrage 4 von 12", self.sichtbar())
        app.zurueck()
        text = self.sichtbar()
        self.assertIn("Rückfrage 3 von 12", text)
        self.assertIn("unverändert gelassen", text)

        # Abbrechen und später weitermachen.
        app.abbrechen()
        self.assertEqual(app.phase, "start")
        self.assertTrue(sp.zwischenstand_pfad(self.pfad).exists())
        self.assertEqual(self.pfad.read_bytes(), self.beispiel_bytes())

        # Erneut öffnen: weitermachen.
        self.dialoge.askyesno.return_value = True
        app.pruefen()
        self.assertIn("davon 3 aus dem Zwischenstand übernommen", self.sichtbar())
        app.rueckfragen_beginnen()
        self.assertIn("Rückfrage 4 von 12", self.sichtbar())
        while app.phase == "rueckfragen":
            befund = app.sitzung.aktuelle
            if befund.vorschlag:
                app.eingabe.set(befund.vorschlag)
                app.uebernehmen()
            else:
                app.leeren()

        text = self.sichtbar()
        self.assertEqual(app.phase, "zusammenfassung")
        self.assertIn("Automatisch bereinigt:", text)
        self.assertEqual(self.pfad.read_bytes(), self.beispiel_bytes(), "erst „Speichern“ ändert die Datei")

        app.speichern()
        text = self.sichtbar()
        self.assertEqual(app.phase, "abschluss")
        self.assertIn(str(self.pfad), text)
        self.assertIn("schutzwürdige", text)
        self.assertIn("_backup_", text)
        self.assertIn("_protokoll_", text)
        self.assertNotEqual(self.pfad.read_bytes(), self.beispiel_bytes())
        self.assertFalse(sp.zwischenstand_pfad(self.pfad).exists())

    def test_gesperrte_datei_erneut_versuchen(self):
        app = self.app
        app.pruefen()
        app.sitzung.zur_ersten_offenen()
        while app.sitzung.aktuelle is not None:
            app.sitzung.leeren()
        app.zeige_zusammenfassung()
        self.dialoge.askretrycancel.side_effect = [True, False]
        with mock.patch("kontaktbereinigung.speichern.os.replace", side_effect=PermissionError(13, "x")):
            app.speichern()
        self.assertEqual(self.dialoge.askretrycancel.call_count, 2)
        self.assertEqual(app.phase, "zusammenfassung", "Eingaben bleiben erhalten")
        self.assertEqual(app.sitzung.offene, 0)
        self.assertEqual(self.pfad.read_bytes(), self.beispiel_bytes())
        app.speichern()
        self.assertEqual(app.phase, "abschluss")

    def test_fenster_schliessen_speichert_zwischenstand(self):
        app = self.app
        app.pruefen()
        app.rueckfragen_beginnen()
        app.leeren()
        app.fenster_schliessen()
        self.assertTrue(sp.zwischenstand_pfad(self.pfad).exists())
        with self.assertRaises(tk.TclError):
            self.root.winfo_exists()

    def test_veraenderter_zwischenstand_wird_gemeldet(self):
        app = self.app
        app.pruefen()
        app.rueckfragen_beginnen()
        app.leeren()
        app.abbrechen()
        self.pfad.write_bytes(self.pfad.read_bytes().replace(b"Lea", b"Lia"))
        app.pruefen()
        self.dialoge.showwarning.assert_called_once()
        self.assertIn("verändert", self.dialoge.showwarning.call_args[0][1])
        self.assertIn("Rückfragen: 12", self.sichtbar())

    def test_fehlerhafte_datei(self):
        self.pfad.write_bytes(b"PNr;Name\r\n1;A\r\n")
        self.app.pruefen()
        self.dialoge.showerror.assert_called_once()
        self.assertIn("Sorgebe_Email", self.dialoge.showerror.call_args[0][1])
        self.assertIsNone(self.app.sitzung)

    def beispiel_bytes(self):
        from tests.hilfen import BEISPIELDATEN

        return (BEISPIELDATEN / "beispiel.csv").read_bytes()


if __name__ == "__main__":
    unittest.main()
