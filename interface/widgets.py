"""Wiederverwendbare CustomTkinter-Widgets fuer das Bot-UI (Teal/Dark).

Reine Praesentations-Bausteine ohne Geschaeftslogik. Wird ausschliesslich vom
GUI-Prozess importiert; ``customtkinter`` ist daher eine harte Abhaengigkeit
dieses Moduls (nicht der headless getesteten config-/debuglog-Module).

Wichtig (V1.0): Das Segment-Control (:class:`Segmented`) ist BEWUSST aus echten
``CTkButton``s gebaut statt aus ``CTkSegmentedButton`` -- letzteres rendert auf
manchen Windows/DPI-Setups nur seinen grauen Hintergrund OHNE die Knoepfe (der
Bug aus V0). Eigene Buttons rendern garantiert.

UI-Strings ENGLISCH (Spec). Kommentare deutsch.
"""

import os
import tkinter as tk

import customtkinter as ctk

from respath import resource_path


# -- Farbwelten (eine Wahrheit, von der ganzen Oberflaeche mitgenutzt) ------
#
# Es gibt ZWEI Paletten unter denselben Namen. Welche gilt, entscheidet
# ``ui.theme`` in der config.json ('hell' oder 'dunkel'); gelesen wird das
# EINMAL beim Import, ein Wechsel wirkt also nach einem Neustart. Die
# Konstantennamen bleiben unveraendert -- alle sieben Module, die sie
# importieren, laufen ohne Aenderung weiter.
#
# Warum ueberhaupt zwei: 'hell' ist die gewaehlte Gestaltung (Pergament),
# 'dunkel' ist die bisherige Teal-auf-Navy-Welt. Sie bleibt erhalten, damit
# ein Fehlgriff im Hellen nicht bedeutet, dass man mit einer unbrauchbaren
# Oberflaeche dasteht.

_DUNKEL = {
    'ACCENT': '#14b8a6', 'ACCENT_HOVER': '#0d9488', 'ACCENT_DARK': '#0f766e',
    'ACCENT_BRIGHT': '#2dd4bf', 'ACCENT_SOFT': '#15302c',
    'DANGER': '#ef4444', 'DANGER_HOVER': '#dc2626', 'DANGER_SOFT': '#3a1620',
    'BG': '#0b1220', 'PANEL': '#111c2e', 'PANEL_LIGHT': '#16233a',
    'PANEL_HOVER': '#1c2c46', 'PANEL_DARK': '#0e141d',
    'RAIL_BG': '#0c1119', 'RAIL_HOVER': '#161f2e', 'STRIP_BG': '#121a26',
    'TEXT': '#e2e8f0', 'TEXT_MUTED': '#94a3b8', 'TEXT_FAINT': '#677890',
    'LIVE_GREEN': '#22c55e', 'AMBER': '#f59e0b', 'INK': '#06231f',
    'NEUTRAL': '#6b7280', 'NEUTRAL_DIM': '#3f4753',
    # Karten heben sich im Dunklen dadurch ab, dass sie HELLER sind als der
    # Grund -- eine Umrandung waere dort nur Unruhe.
    'CARD_BORDER': None,
    'MODE': 'dark',
}

_HELL = {
    # Pergament: warmes Papier, Kupfer als einziger Akzent. Alle Paarungen
    # nachgerechnet -- Haupttext 14,8:1, Kartentitel 5,3:1, der schwaechste
    # gemessene Wert (11-px-Hinweis auf Karte) 4,6:1.
    'ACCENT': '#9c5a30', 'ACCENT_HOVER': '#8a4e28', 'ACCENT_DARK': '#7a4522',
    # Im Hellen bedeutet "betont" DUNKLER, nicht heller -- sonst verliert der
    # Akzent genau dort Kontrast, wo er ihn braucht.
    'ACCENT_BRIGHT': '#87461f', 'ACCENT_SOFT': '#f0e2d4',
    'DANGER': '#a8402c', 'DANGER_HOVER': '#8f3524', 'DANGER_SOFT': '#f3ddd7',
    'BG': '#f2ece1', 'PANEL': '#fffdf8', 'PANEL_LIGHT': '#e4dac7',
    'PANEL_HOVER': '#dccfb8', 'PANEL_DARK': '#e6ddcc',
    'RAIL_BG': '#e6ddcc', 'RAIL_HOVER': '#dccfb8', 'STRIP_BG': '#ece4d6',
    'TEXT': '#2b2620', 'TEXT_MUTED': '#665c4f', 'TEXT_FAINT': '#7d7266',
    'LIVE_GREEN': '#3f6b2e', 'AMBER': '#946716', 'INK': '#fff8ef',
    'NEUTRAL': '#8d8175', 'NEUTRAL_DIM': '#c3b8a6',
    # Papier auf Papier trennt sich kaum -- eine Haarlinie uebernimmt das.
    'CARD_BORDER': '#e3d8c4',
    'MODE': 'light',
}


def _selected_palette():
    """Liest ``ui.theme`` aus der Config. Wirft NIE -- im Zweifel 'hell'."""
    try:
        from interface import config as _cfg
        name = _cfg.load().get('ui', {}).get('theme', 'hell')
    except Exception:
        name = 'hell'
    return _DUNKEL if str(name).lower().startswith('dunkel') else _HELL


_P = _selected_palette()

#: Welcher CustomTkinter-Erscheinungsmodus zur Palette gehoert. WICHTIG: ohne
#: den passenden Modus zeichnet CTk seine EIGENEN Widgets (Regler, Auswahl-
#: felder, Rollbalken) weiter in der anderen Helligkeit -- das sieht kaputt aus.
APPEARANCE_MODE = _P['MODE']

TEAL = _P['ACCENT']            # Primaer-Akzent (START/aktiv)
TEAL_HOVER = _P['ACCENT_HOVER']
TEAL_DARK = _P['ACCENT_DARK']  # gedimmter Akzent / Raender
TEAL_BRIGHT = _P['ACCENT_BRIGHT']
TEAL_SOFT = _P['ACCENT_SOFT']  # aktives Rail-Fill
DANGER = _P['DANGER']          # STOP
DANGER_HOVER = _P['DANGER_HOVER']
DANGER_SOFT = _P['DANGER_SOFT']
BG = _P['BG']                  # Fensterhintergrund
PANEL = _P['PANEL']            # Karten-/Sektionshintergrund
PANEL_LIGHT = _P['PANEL_LIGHT']  # Eingaben/Segmente
PANEL_HOVER = _P['PANEL_HOVER']
PANEL_DARK = _P['PANEL_DARK']  # Titelleiste / Footer
RAIL_BG = _P['RAIL_BG']
RAIL_HOVER = _P['RAIL_HOVER']
STRIP_BG = _P['STRIP_BG']
TEXT = _P['TEXT']
TEXT_MUTED = _P['TEXT_MUTED']
TEXT_FAINT = _P['TEXT_FAINT']
LIVE_GREEN = _P['LIVE_GREEN']
AMBER = _P['AMBER']
INK = _P['INK']                # Text auf dem Akzent
NEUTRAL = _P['NEUTRAL']        # neutraler Rand (Inventar-Zustand "egal")
NEUTRAL_DIM = _P['NEUTRAL_DIM']
CARD_BORDER = _P['CARD_BORDER']  # None = keine Kartenumrandung


class Section(ctk.CTkFrame):
    """Abgesetzte Karte mit Titelzeile; nimmt beliebigen Inhalt auf.

    Kinder werden ueber ``section.body`` (ein CTkFrame) eingehaengt.
    """

    def __init__(self, master, title, **kwargs):
        border = ({'border_width': 1, 'border_color': CARD_BORDER}
                  if CARD_BORDER else {})
        super().__init__(master, fg_color=PANEL, corner_radius=12,
                         **border, **kwargs)
        self.grid_columnconfigure(0, weight=1)

        self._title = ctk.CTkLabel(
            self, text=title, anchor='w',
            font=ctk.CTkFont(size=14, weight='bold'), text_color=TEAL)
        self._title.grid(row=0, column=0, sticky='ew', padx=14, pady=(8, 2))

        self.body = ctk.CTkFrame(self, fg_color='transparent')
        self.body.grid(row=1, column=0, sticky='nsew', padx=10, pady=(0, 8))
        self.body.grid_columnconfigure(0, weight=1)


class LabeledSlider(ctk.CTkFrame):
    """Beschrifteter Schieberegler mit Live-Wertanzeige (0.1-20.0, Schritt 0.1)."""

    def __init__(self, master, label, from_=0.1, to=20.0, step=0.1,
                 default=2.0, unit='s', command=None, **kwargs):
        super().__init__(master, fg_color='transparent', **kwargs)
        self.grid_columnconfigure(0, weight=1)

        self._unit = unit
        self._step = step
        self._command = command

        steps = max(1, int(round((to - from_) / step)))

        header = ctk.CTkFrame(self, fg_color='transparent')
        header.grid(row=0, column=0, sticky='ew')
        header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(header, text=label, anchor='w',
                     text_color=TEXT).grid(row=0, column=0, sticky='w')
        self._value_label = ctk.CTkLabel(
            header, text='', anchor='e', text_color=TEAL,
            font=ctk.CTkFont(size=13, weight='bold'))
        self._value_label.grid(row=0, column=1, sticky='e')

        self._slider = ctk.CTkSlider(
            self, from_=from_, to=to, number_of_steps=steps,
            progress_color=TEAL, button_color=TEAL,
            button_hover_color=TEAL_HOVER, command=self._on_change)
        self._slider.grid(row=1, column=0, sticky='ew', pady=(2, 0))

        self.set(default)

    def _on_change(self, _raw):
        value = self.get()
        self._value_label.configure(text='{:.1f}{}'.format(value, self._unit))
        if self._command is not None:
            try:
                self._command(value)
            except Exception:
                pass

    def get(self):
        return round(float(self._slider.get()), 1)

    def set(self, value):
        try:
            self._slider.set(float(value))
        except (TypeError, ValueError):
            self._slider.set(0.1)
        self._value_label.configure(
            text='{:.1f}{}'.format(self.get(), self._unit))

    def set_enabled(self, enabled):
        self._slider.configure(state='normal' if enabled else 'disabled')


class Segmented(ctk.CTkFrame):
    """Robustes Segment-Control aus echten Buttons (rendert IMMER).

    Ersetzt ``CTkSegmentedButton`` (das auf manchen Setups leer blieb). ``get()``/
    ``set(value)`` lesen/setzen die Auswahl; ``command`` wird bei Klick mit dem
    gewaehlten String gerufen. Genau eine Option ist aktiv (teal hervorgehoben).
    """

    def __init__(self, master, values, default=None, command=None, height=34,
                 **kwargs):
        super().__init__(master, fg_color=PANEL_LIGHT, corner_radius=9, **kwargs)
        self._command = command
        self._values = [str(v) for v in values]
        self._value = (default if default in self._values
                       else (self._values[0] if self._values else ''))
        self._buttons = {}
        self._enabled = True

        for i, val in enumerate(self._values):
            self.grid_columnconfigure(i, weight=1)
            btn = ctk.CTkButton(
                self, text=val, height=height, corner_radius=7,
                fg_color='transparent', text_color=TEXT_MUTED,
                hover_color=PANEL_HOVER,
                font=ctk.CTkFont(size=13, weight='bold'),
                command=lambda v=val: self._select(v))
            btn.grid(row=0, column=i, sticky='ew', padx=3, pady=3)
            self._buttons[val] = btn

        self._refresh()

    def _select(self, val):
        if not self._enabled:
            return
        self._value = val
        self._refresh()
        if self._command is not None:
            try:
                self._command(val)
            except Exception:
                pass

    def _refresh(self):
        for val, btn in self._buttons.items():
            if val == self._value:
                btn.configure(fg_color=TEAL, text_color=INK,
                              hover_color=TEAL_HOVER)
            else:
                btn.configure(fg_color='transparent', text_color=TEXT_MUTED,
                              hover_color=PANEL_HOVER)

    def get(self):
        return self._value

    def set(self, value):
        value = str(value)
        if value in self._buttons:
            self._value = value
            self._refresh()

    def set_enabled(self, enabled):
        self._enabled = bool(enabled)
        for btn in self._buttons.values():
            btn.configure(state='normal' if enabled else 'disabled')
        self._refresh()


class Tooltip:
    """Hover-Tooltip fuer ein Widget; optional mit Bild (z.B. Referenz).

    Bewusst klassisches ``tk.Toplevel`` (kein CTk) -- das ist fuer kurzlebige
    Tooltips schneller und flackerfrei. Das Bild wird per PIL geladen; fehlt PIL
    oder die Datei, wird nur der Text gezeigt.
    """

    def __init__(self, widget, text='', image_path=None, image_size=(260, 170),
                 image=None):
        self._widget = widget
        self._text = text
        self._image_path = image_path
        self._image_size = image_size
        self._image = image          # optional pre-built PIL image (used as-is)
        self._tip = None
        self._photo = None
        widget.bind('<Enter>', self._show, add='+')
        widget.bind('<Leave>', self._hide, add='+')

    def _show(self, _event=None):
        if self._tip is not None or (not self._text and not self._image_path
                                     and self._image is None):
            return
        try:
            x = self._widget.winfo_rootx()
            y = (self._widget.winfo_rooty()
                 + self._widget.winfo_height() + 6)
            tip = tk.Toplevel(self._widget)
            tip.wm_overrideredirect(True)
            tip.attributes('-topmost', True)
            tip.configure(bg=TEAL_DARK)            # 1px-Rahmen-Effekt
            inner = tk.Frame(tip, bg=PANEL)
            inner.pack(padx=1, pady=1)
            _has_img = bool(self._image_path) or self._image is not None
            if self._text:
                tk.Label(inner, text=self._text, bg=PANEL, fg=TEXT,
                         justify='left', font=('Segoe UI', 9),
                         wraplength=320).pack(
                    padx=10, pady=(8, 6 if _has_img else 8))
            if _has_img:
                photo = self._load_photo()
                if photo is not None:
                    label = tk.Label(inner, image=photo, bg=PANEL)
                    label.image = photo          # Referenz halten (kein GC)
                    label.pack(padx=10, pady=(0, 10))
            tip.geometry('+{}+{}'.format(x, y))
            self._tip = tip
        except Exception:
            self._tip = None

    def _load_photo(self):
        if self._photo is not None:
            return self._photo
        try:
            from PIL import Image, ImageTk
            if self._image is not None:
                pil = self._image.convert('RGBA')      # pre-built, used as-is
            else:
                path = resource_path(self._image_path)
                if not os.path.exists(path):
                    return None
                pil = Image.open(path).convert('RGBA').resize(self._image_size)
            self._photo = ImageTk.PhotoImage(pil)
            return self._photo
        except Exception:
            return None

    def _hide(self, _event=None):
        if self._tip is not None:
            try:
                self._tip.destroy()
            except Exception:
                pass
            self._tip = None


class InfoBadge(ctk.CTkLabel):
    """Kleines ``?``-Abzeichen mit Hover-Tooltip (optional Referenzbild)."""

    def __init__(self, master, text='', image_path=None, image_size=(260, 170),
                 image=None, **kwargs):
        super().__init__(
            master, text=' ? ', width=22, height=22, corner_radius=11,
            fg_color=PANEL_LIGHT, text_color=TEAL,
            font=ctk.CTkFont(size=12, weight='bold'), **kwargs)
        self._tooltip = Tooltip(self, text=text, image_path=image_path,
                                image_size=image_size, image=image)


class SegmentedRow(ctk.CTkFrame):
    """Beschriftete Segment-Auswahl: Label (+ optional ``?``) ueber dem Control.

    ``get()``/``set(value)``/``set_enabled(bool)`` delegieren an das robuste
    :class:`Segmented`. ``info`` (Text) und/oder ``info_image`` (Pfad) erzeugen
    ein ``?``-Badge mit Hover-Hilfe rechts neben dem Label.
    """

    def __init__(self, master, label, values, default=None, command=None,
                 info=None, info_image=None, info_image_size=(260, 170),
                 **kwargs):
        super().__init__(master, fg_color='transparent', **kwargs)
        self.grid_columnconfigure(0, weight=1)

        # Kopfzeile zeigen, sobald es ein Label ODER ein ?-Badge (info/
        # info_image) gibt. Frueher war sie an ``if label:`` gekoppelt -> das
        # Detection-Segment (label='') verlor sein Referenzbild-"?". Spalte 0
        # waechst, daher rastet das Badge auch ohne Label rechts ein.
        if label or info or info_image:
            head = ctk.CTkFrame(self, fg_color='transparent')
            head.grid(row=0, column=0, sticky='ew', pady=(0, 3))
            head.grid_columnconfigure(0, weight=1)
            if label:
                ctk.CTkLabel(head, text=label, anchor='w',
                             text_color=TEXT).grid(row=0, column=0, sticky='w')
            if info or info_image:
                InfoBadge(head, text=info or '', image_path=info_image,
                          image_size=info_image_size).grid(
                    row=0, column=1, sticky='e')

        self._seg = Segmented(self, values=values, default=default,
                              command=command)
        self._seg.grid(row=1, column=0, sticky='ew')

    def get(self):
        return self._seg.get()

    def set(self, value):
        self._seg.set(value)

    def set_enabled(self, enabled):
        self._seg.set_enabled(enabled)
