"""Oberfläche mit tkinter. Enthält keine Prüflogik.

Im Fenster dürfen Werte aus der Datei erscheinen, auf der Konsole nicht.
"""

from __future__ import annotations

import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, font, messagebox, ttk

from . import speichern as sp
from .csvdatei import CsvFehler
from .fehlerausgabe import fehler_ohne_werte
from .sitzung import Art, Befund, Sitzung

TITEL = "Kontaktdaten prüfen und bereinigen"
TEXTBREITE = 640
FEHLERFARBE = "#b00020"
HINWEISFARBE = "#555555"

ARTEN_ANZEIGE = (
    (Art.AUTOMATISCH, "Automatisch bereinigt"),
    (Art.KORRIGIERT, "Korrigiert"),
    (Art.GELEERT, "Geleert"),
    (Art.UNVERAENDERT, "Unverändert gelassen"),
)


class Hauptfenster:
    def __init__(self, root: tk.Tk, pfad: Path | None = None):
        self.root = root
        self.pfad: Path | None = pfad
        self.sitzung: Sitzung | None = None
        self.phase = "start"
        self.ergebnis: sp.Speicherergebnis | None = None

        root.title(TITEL)
        root.geometry("760x560")
        root.minsize(620, 480)
        root.protocol("WM_DELETE_WINDOW", self.fenster_schliessen)
        root.report_callback_exception = self._unerwarteter_fehler
        root.bind_class("TButton", "<Return>", lambda e: e.widget.invoke())
        root.bind_class("TButton", "<KP_Enter>", lambda e: e.widget.invoke())
        self._stile()

        self.inhalt = ttk.Frame(root, padding=18)
        self.inhalt.pack(fill="both", expand=True)
        self.zeige_start()

    # -- Hilfen -------------------------------------------------------------

    def _stile(self) -> None:
        stil = ttk.Style(self.root)
        if sys.platform.startswith("linux") and "clam" in stil.theme_names():
            stil.theme_use("clam")
        basis = font.nametofont("TkDefaultFont")
        titel = basis.copy()
        titel.configure(size=basis.cget("size") + 4, weight="bold")
        fett = basis.copy()
        fett.configure(weight="bold")
        self._schriften = (titel, fett)
        stil.configure("Titel.TLabel", font=titel)
        stil.configure("Fett.TLabel", font=fett)
        stil.configure("Fehler.TLabel", foreground=FEHLERFARBE)
        stil.configure("Hinweis.TLabel", foreground=HINWEISFARBE)

    def _leeren(self, phase: str) -> ttk.Frame:
        self.phase = phase
        for kind in self.inhalt.winfo_children():
            kind.destroy()
        return self.inhalt

    def _titel(self, eltern: tk.Widget, text: str) -> None:
        ttk.Label(eltern, text=text, style="Titel.TLabel").pack(anchor="w", pady=(0, 6))

    def _text(self, eltern: tk.Widget, text: str, stil: str = "TLabel", **pack) -> ttk.Label:
        label = ttk.Label(eltern, text=text, style=stil, wraplength=TEXTBREITE, justify="left")
        label.pack(anchor="w", **pack)
        return label

    def _nur_lesen(self, eltern: tk.Widget, text: str) -> ttk.Entry:
        var = tk.StringVar(value=text)
        feld = ttk.Entry(eltern, textvariable=var, state="readonly")
        feld._var = var  # Verweis halten
        return feld

    # -- 1. Start: Datei auswählen und prüfen ------------------------------

    def zeige_start(self) -> None:
        f = self._leeren("start")
        self._titel(f, TITEL)
        self._text(
            f,
            "Prüft E-Mail-Adressen, bringt Telefonnummern in das Format +49… und fragt bei "
            "unklaren Fällen nach. Die Originaldatei wird erst beim Speichern verändert.",
            pady=(0, 14),
        )

        zeile = ttk.Frame(f)
        zeile.pack(fill="x")
        self.pfad_feld = self._nur_lesen(zeile, str(self.pfad) if self.pfad else "Keine Datei ausgewählt")
        self.pfad_feld.pack(side="left", fill="x", expand=True)
        ttk.Button(zeile, text="Datei auswählen …", command=self.datei_waehlen).pack(side="left", padx=(8, 0))

        self.pruefen_knopf = ttk.Button(f, text="Prüfen", command=self.pruefen)
        self.pruefen_knopf.pack(anchor="w", pady=14)
        if self.pfad is None:
            self.pruefen_knopf.state(["disabled"])

        self.ergebnis_rahmen = ttk.Frame(f)
        self.ergebnis_rahmen.pack(fill="x")

        self._text(
            f,
            "Das Programm arbeitet vollständig offline. Ergebnis, Backup, Protokoll und "
            "Zwischenstand liegen im Ordner der Originaldatei.",
            "Hinweis.TLabel",
            side="bottom",
        )

    def datei_waehlen(self) -> None:
        start = str(self.pfad.parent) if self.pfad else None
        auswahl = filedialog.askopenfilename(
            parent=self.root,
            title="CSV-Datei auswählen",
            initialdir=start,
            filetypes=[("CSV-Dateien", "*.csv"), ("Alle Dateien", "*.*")],
        )
        if not auswahl:
            return
        self.pfad = Path(auswahl)
        self.sitzung = None
        self.zeige_start()

    def pruefen(self) -> None:
        if self.pfad is None:
            return
        try:
            sitzung = Sitzung.oeffnen(self.pfad)
        except CsvFehler as fehler:
            messagebox.showerror(TITEL, f"Die Datei kann nicht verarbeitet werden.\n\n{fehler}", parent=self.root)
            return
        except FileNotFoundError:
            messagebox.showerror(TITEL, "Die Datei wurde nicht gefunden.", parent=self.root)
            return
        except OSError as fehler:
            grund = fehler.strerror or type(fehler).__name__
            messagebox.showerror(TITEL, f"Die Datei kann nicht gelesen werden: {grund}.", parent=self.root)
            return
        self.sitzung = sitzung
        wiederhergestellt = self._zwischenstand_anbieten()
        self.zeige_start()
        self._pruefergebnis_zeigen(wiederhergestellt)

    def _zwischenstand_anbieten(self) -> int:
        assert self.sitzung is not None and self.pfad is not None
        try:
            daten = sp.zwischenstand_laden(self.pfad)
        except sp.ZwischenstandBeschaedigt as fehler:
            messagebox.showwarning(TITEL, f"{fehler} Er wird nicht verwendet.", parent=self.root)
            return 0
        if daten is None:
            return 0
        if not self.sitzung.zwischenstand_passt(daten):
            messagebox.showwarning(
                TITEL,
                "Für diese Datei gibt es einen Zwischenstand, aber die Datei wurde seitdem verändert. "
                "Der Zwischenstand wird deshalb nicht verwendet, die Rückfragen beginnen von vorn.",
                parent=self.root,
            )
            return 0
        entscheidungen = daten.get("entscheidungen")
        anzahl = len(entscheidungen) if isinstance(entscheidungen, list) else 0
        weiter = messagebox.askyesno(
            TITEL,
            f"Für diese Datei gibt es einen Zwischenstand mit {anzahl} beantworteten Rückfragen.\n\n"
            "Möchten Sie dort weitermachen?\n\n"
            "Ja: weitermachen\nNein: neu beginnen",
            parent=self.root,
        )
        if not weiter:
            return 0
        return self.sitzung.zwischenstand_anwenden(daten)

    def _pruefergebnis_zeigen(self, wiederhergestellt: int) -> None:
        assert self.sitzung is not None
        s = self.sitzung
        r = self.ergebnis_rahmen
        datenzeilen = sum(1 for d in s.datei.datensaetze if not d.leer)
        self._text(r, f"{datenzeilen} Datenzeilen, Zeichenkodierung {s.datei.kodierung_anzeige}.", pady=(0, 6))
        self._text(r, f"Automatisch bereinigt: {len(s.automatisch)} Werte", "Fett.TLabel")
        rueckfragen = f"Rückfragen: {len(s.rueckfragen)}"
        if wiederhergestellt:
            rueckfragen += f" (davon {wiederhergestellt} aus dem Zwischenstand übernommen)"
        self._text(r, rueckfragen, "Fett.TLabel")

        if s.fertig:
            knopf = ttk.Button(r, text="Weiter zur Zusammenfassung", command=self.zeige_zusammenfassung)
        else:
            knopf = ttk.Button(r, text="Rückfragen beantworten", command=self.rueckfragen_beginnen)
        knopf.pack(anchor="w", pady=(12, 0))
        knopf.focus_set()

    def rueckfragen_beginnen(self) -> None:
        assert self.sitzung is not None
        self.sitzung.zur_ersten_offenen()
        self._weiter()

    # -- 2. Rückfragen ------------------------------------------------------

    def zeige_rueckfrage(self, meldung: str = "") -> None:
        assert self.sitzung is not None
        s = self.sitzung
        befund = s.aktuelle
        if befund is None:
            self.zeige_zusammenfassung()
            return
        f = self._leeren("rueckfragen")
        self._titel(f, f"Rückfrage {s.position + 1} von {len(s.rueckfragen)}")
        fortschritt = ttk.Progressbar(f, maximum=max(len(s.rueckfragen), 1))
        fortschritt["value"] = len(s.rueckfragen) - s.offene
        fortschritt.pack(fill="x", pady=(0, 12))

        raster = ttk.Frame(f)
        raster.pack(fill="x")
        raster.columnconfigure(1, weight=1)
        zeilen = [
            ("Zeile", str(befund.zeile)),
            ("PNr", befund.pnr or "–"),
            ("Name", befund.name or "–"),
            ("Spalte", befund.spalte),
        ]
        for nr, (titel, wert) in enumerate(zeilen):
            ttk.Label(raster, text=f"{titel}:").grid(row=nr, column=0, sticky="w", padx=(0, 12), pady=1)
            ttk.Label(raster, text=wert).grid(row=nr, column=1, sticky="w", pady=1)
        nr = len(zeilen)
        ttk.Label(raster, text="Bisheriger Wert:").grid(row=nr, column=0, sticky="w", padx=(0, 12), pady=1)
        self._nur_lesen(raster, _sichtbar(befund.alt)).grid(row=nr, column=1, sticky="ew", pady=1)
        ttk.Label(raster, text="Grund:").grid(row=nr + 1, column=0, sticky="nw", padx=(0, 12), pady=1)
        ttk.Label(
            raster, text="; ".join(befund.gruende), style="Fehler.TLabel", wraplength=TEXTBREITE - 140, justify="left"
        ).grid(row=nr + 1, column=1, sticky="w", pady=1)
        ttk.Label(raster, text="Vorschlag:").grid(row=nr + 2, column=0, sticky="w", padx=(0, 12), pady=1)
        ttk.Label(raster, text=befund.vorschlag or "keiner").grid(row=nr + 2, column=1, sticky="w", pady=1)
        if befund.entscheidung is not None:
            ttk.Label(raster, text="Entschieden:").grid(row=nr + 3, column=0, sticky="w", padx=(0, 12), pady=1)
            ttk.Label(raster, text=befund.entscheidung.art).grid(row=nr + 3, column=1, sticky="w", pady=1)

        ttk.Label(f, text="Neuer Wert:").pack(anchor="w", pady=(14, 2))
        self.eingabe = tk.StringVar(value=_einzeilig(befund.vorbelegung))
        feld = self.eingabe_feld = ttk.Entry(f, textvariable=self.eingabe)
        feld.pack(fill="x")
        feld.bind("<Return>", lambda e: self.uebernehmen())
        feld.bind("<KP_Enter>", lambda e: self.uebernehmen())
        feld.focus_set()
        feld.select_range(0, "end")
        feld.icursor("end")
        self.meldung = self._text(f, meldung, "Fehler.TLabel", pady=(4, 0))

        knoepfe = ttk.Frame(f)
        knoepfe.pack(fill="x", pady=(12, 0))
        ttk.Button(knoepfe, text="Übernehmen (Enter)", command=self.uebernehmen).pack(side="left")
        ttk.Button(knoepfe, text="Feld leeren", command=self.leeren).pack(side="left", padx=(8, 0))
        ttk.Button(knoepfe, text="Unverändert lassen", command=self.unveraendert).pack(side="left", padx=(8, 0))

        unten = ttk.Frame(f)
        unten.pack(fill="x", pady=(8, 0))
        zurueck = ttk.Button(unten, text="← Zurück", command=self.zurueck)
        zurueck.pack(side="left")
        if s.position == 0:
            zurueck.state(["disabled"])
        ttk.Button(unten, text="Abbrechen und später weitermachen", command=self.abbrechen).pack(side="right")

    def uebernehmen(self) -> None:
        assert self.sitzung is not None
        ergebnis = self.sitzung.uebernehmen(self.eingabe.get())
        if ergebnis.ok:
            self._weiter()
        else:
            self.meldung.configure(text="Die Eingabe ist weiterhin ungültig: " + "; ".join(ergebnis.gruende))

    def leeren(self) -> None:
        assert self.sitzung is not None
        self.sitzung.leeren()
        self._weiter()

    def unveraendert(self) -> None:
        assert self.sitzung is not None
        self.sitzung.unveraendert_lassen()
        self._weiter()

    def zurueck(self) -> None:
        assert self.sitzung is not None
        self.sitzung.zurueck()
        self.zeige_rueckfrage()

    def _weiter(self) -> None:
        assert self.sitzung is not None
        if self.sitzung.aktuelle is None:
            self.zeige_zusammenfassung()
        else:
            self.zeige_rueckfrage()

    def abbrechen(self) -> None:
        if not self._zwischenstand_sichern():
            return
        assert self.sitzung is not None
        if any(r.entscheidung for r in self.sitzung.rueckfragen):
            text = (
                "Ihre bisherigen Entscheidungen wurden als Zwischenstand gespeichert. Wenn Sie diese "
                "Datei wieder öffnen und prüfen, können Sie weitermachen.\n\nDie Originaldatei wurde nicht verändert."
            )
        else:
            text = "Es wurde noch keine Rückfrage beantwortet. Die Originaldatei wurde nicht verändert."
        messagebox.showinfo(TITEL, text, parent=self.root)
        self.sitzung = None
        self.zeige_start()

    def _zwischenstand_sichern(self) -> bool:
        """Speichert den Zwischenstand, falls es Entscheidungen gibt."""
        if self.sitzung is None or not any(r.entscheidung for r in self.sitzung.rueckfragen):
            return True
        try:
            sp.zwischenstand_speichern(self.sitzung)
            return True
        except OSError as fehler:
            grund = fehler.strerror or type(fehler).__name__
            messagebox.showerror(TITEL, f"Der Zwischenstand konnte nicht gespeichert werden: {grund}.", parent=self.root)
            return False

    # -- 3. Zusammenfassung -------------------------------------------------

    def zeige_zusammenfassung(self) -> None:
        assert self.sitzung is not None
        s = self.sitzung
        f = self._leeren("zusammenfassung")
        self._titel(f, "Zusammenfassung")

        anzahlen = s.anzahlen()
        raster = ttk.Frame(f)
        raster.pack(anchor="w")
        for nr, (art, text) in enumerate(ARTEN_ANZEIGE):
            ttk.Label(raster, text=f"{text}:").grid(row=nr, column=0, sticky="w", padx=(0, 16))
            ttk.Label(raster, text=str(anzahlen[art]), style="Fett.TLabel").grid(row=nr, column=1, sticky="e")

        aenderungen = s.aenderungen()
        if not aenderungen:
            self._text(f, "Die Datei muss nicht geändert werden.", pady=(10, 0))
        else:
            self._aenderungsliste(f, aenderungen)

        self._text(
            f,
            "Erst mit „Speichern“ wird die Originaldatei verändert. Vorher werden ein Backup "
            "und ein Protokoll angelegt.",
            "Hinweis.TLabel",
            pady=(10, 0),
        )
        knoepfe = ttk.Frame(f)
        knoepfe.pack(fill="x", pady=(10, 0))
        speichern = ttk.Button(knoepfe, text="Speichern", command=self.speichern)
        speichern.pack(side="right")
        speichern.focus_set()
        if s.rueckfragen:
            ttk.Button(knoepfe, text="← Zurück zu den Rückfragen", command=self.zurueck_zu_rueckfragen).pack(side="left")
            ttk.Button(knoepfe, text="Abbrechen und später weitermachen", command=self.abbrechen).pack(
                side="left", padx=(8, 0)
            )

    def _aenderungsliste(self, eltern: tk.Widget, aenderungen: list[Befund]) -> None:
        rahmen = ttk.Frame(eltern)
        rahmen.pack(fill="both", expand=True, pady=(10, 0))
        spalten = ("zeile", "spalte", "alt", "neu", "art")
        liste = ttk.Treeview(rahmen, columns=spalten, show="headings", height=8)
        for name, titel, breite in (
            ("zeile", "Zeile", 60),
            ("spalte", "Spalte", 130),
            ("alt", "Alt", 200),
            ("neu", "Neu", 170),
            ("art", "Art", 140),
        ):
            liste.heading(name, text=titel)
            liste.column(name, width=breite, anchor="w", stretch=name in ("alt", "neu"))
        for b in aenderungen:
            liste.insert("", "end", values=(b.zeile, b.spalte, _sichtbar(b.alt), b.neu or "", b.art))
        leiste = ttk.Scrollbar(rahmen, orient="vertical", command=liste.yview)
        liste.configure(yscrollcommand=leiste.set)
        liste.pack(side="left", fill="both", expand=True)
        leiste.pack(side="left", fill="y")

    def zurueck_zu_rueckfragen(self) -> None:
        assert self.sitzung is not None
        self.sitzung.position = len(self.sitzung.rueckfragen) - 1
        self.zeige_rueckfrage()

    def speichern(self) -> None:
        assert self.sitzung is not None
        while True:
            try:
                ergebnis = sp.speichern(self.sitzung)
                break
            except sp.DateiGesperrt as fehler:
                if not messagebox.askretrycancel(TITEL, str(fehler), parent=self.root):
                    return
            except sp.DateiVeraendert as fehler:
                messagebox.showerror(TITEL, str(fehler), parent=self.root)
                self.sitzung = None
                self.zeige_start()
                return
            except (sp.SpeicherFehler, CsvFehler) as fehler:
                messagebox.showerror(TITEL, str(fehler), parent=self.root)
                return
        self.zeige_abschluss(ergebnis)

    # -- 4. Abschluss -------------------------------------------------------

    def zeige_abschluss(self, ergebnis: sp.Speicherergebnis) -> None:
        self.ergebnis = ergebnis
        self.sitzung = None
        f = self._leeren("abschluss")
        self._titel(f, "Gespeichert")

        raster = ttk.Frame(f)
        raster.pack(fill="x")
        raster.columnconfigure(1, weight=1)
        for nr, (titel, pfad) in enumerate(
            (("Ergebnis", ergebnis.ergebnis), ("Backup", ergebnis.backup), ("Protokoll", ergebnis.protokoll))
        ):
            ttk.Label(raster, text=f"{titel}:").grid(row=nr, column=0, sticky="w", padx=(0, 12), pady=2)
            self._nur_lesen(raster, str(pfad)).grid(row=nr, column=1, sticky="ew", pady=2)

        self._text(
            f,
            "Achtung: Alle drei Dateien enthalten schutzwürdige personenbezogene Daten. Bitte "
            "nur an einem geschützten Ort aufbewahren, nicht unverschlüsselt weitergeben und "
            "Backup und Protokoll löschen, sobald sie nicht mehr gebraucht werden.",
            "Fett.TLabel",
            pady=(14, 0),
        )
        if ergebnis.hinweis:
            self._text(f, ergebnis.hinweis, "Fehler.TLabel", pady=(8, 0))

        knoepfe = ttk.Frame(f)
        knoepfe.pack(fill="x", pady=(16, 0))
        ttk.Button(knoepfe, text="Beenden", command=self.root.destroy).pack(side="right")
        ttk.Button(knoepfe, text="Weitere Datei bearbeiten", command=self.neu_beginnen).pack(side="left")

    def neu_beginnen(self) -> None:
        self.sitzung = None
        self.zeige_start()

    # -- Schließen und Fehler -----------------------------------------------

    def fenster_schliessen(self) -> None:
        """Schließen während Rückfragen oder Zusammenfassung wirkt wie
        „Abbrechen und später weitermachen“."""
        if self.phase in ("rueckfragen", "zusammenfassung") and not self._zwischenstand_sichern():
            if not messagebox.askyesno(
                TITEL, "Trotzdem beenden? Die bisherigen Entscheidungen gehen dann verloren.", parent=self.root
            ):
                return
        self.root.destroy()

    def _unerwarteter_fehler(self, typ, wert, tb) -> None:
        fehler_ohne_werte(typ, wert, tb)
        messagebox.showerror(
            TITEL,
            f"Ein unerwarteter Fehler ist aufgetreten ({typ.__name__}).\n\n"
            "Die Originaldatei wird nur beim Speichern verändert.",
            parent=self.root,
        )


def _einzeilig(text: str) -> str:
    return text.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")


def _sichtbar(text: str) -> str:
    """Zeilenumbrüche im Wert sichtbar machen."""
    return text.replace("\r\n", " ↵ ").replace("\r", " ↵ ").replace("\n", " ↵ ")


def starten(pfad: Path | None = None) -> int:
    if sys.platform == "win32":
        try:  # gestochen scharfe Schrift auf hochauflösenden Bildschirmen
            import ctypes

            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (ImportError, AttributeError, OSError):
            pass
    try:
        root = tk.Tk()
    except tk.TclError:
        print(
            "Das Fenster kann nicht geöffnet werden: Es wurde keine grafische Oberfläche gefunden.",
            file=sys.stderr,
        )
        return 1
    Hauptfenster(root, pfad)
    root.mainloop()
    return 0
