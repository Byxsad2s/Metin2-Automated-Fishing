# -*- coding: utf-8 -*-
"""Chat-Erkennung fuer den Abbau -- reine Logik, kein Windows, kein cv2.

Warum ueberhaupt Chat statt Bewegungserkennung
-----------------------------------------------
Der Server sagt selbst, wann ein Abbauversuch vorbei ist. Pro Zyklus kommt
GENAU EINE Ergebniszeile, und danach die Punktezeile:

    Der Abbau war erfolgreich.
    Deine Abbau-Punkte sind gestiegen! (1.102/6.000)
    Diamantstein erhalten                 <- nur nach Aufnehmen (Taste Y)

    Der Abbau ist fehlgeschlagen.
    Deine Abbau-Punkte sind gestiegen! (1.103/6.000)

    Abbauen beendet.                      <- Vorgang gestoppt

Das ist ein exaktes Signal statt eines geschaetzten. Die Bewegungserkennung
aus ``mining/detect.py`` bleibt als zweites Standbein bestehen; dieses Modul
ist der genauere Weg, wenn der Chat sichtbar ist.

Tinte statt Helligkeit
----------------------
``fishing_chat`` binarisiert ueber Helligkeit (> 135). Das traegt dort, weil
die Fischzeile vor dunklem Wasser steht. Beim Bergbau steht der Chat vor
hellem Steinboden -- eine Helligkeitsschwelle liefert dann eine volle Flaeche
"Tinte". Deshalb wird hier auf **weiss** geprueft: hell UND farblos
(R ~ G ~ B). Der Chattext ist reinweiss, der Boden braeunlich, Gras gruen.

Alles hier ist auflaesungsunabhaengig: Zeilen werden gefunden, nicht geraten,
und die Merkmale sind Verhaeltnisse, keine Pixel.
"""

import numpy as np


# -- Meldungstypen -----------------------------------------------------------

SUCCESS = 'success'        # "Der Abbau war erfolgreich."
FAIL = 'fail'              # "Der Abbau ist fehlgeschlagen."
STOPPED = 'stopped'        # "Abbauen beendet."
POINTS = 'points'          # "Deine Abbau-Punkte sind gestiegen! (n/6.000)"
OTHER = 'other'            # alles Uebrige (Gildenkrieg, Handel, ...)

#: Meldungen, die einen Abbauzyklus abschliessen -- nur die loesen einen
#: Nachklick aus. ``POINTS`` ist die BEGLEITzeile und wuerde sonst doppelt
#: zaehlen.
CYCLE_END = (SUCCESS, FAIL, STOPPED)


# -- Tinte -------------------------------------------------------------------

#: Ab dieser Helligkeit (kleinster Kanal) gilt ein Pixel als moeglicher Text.
WHITE_MIN = 185
#: Groesster erlaubter Abstand zwischen hellstem und dunkelstem Kanal.
#: Chattext ist grau/weiss, Boden und Gras sind farbig. Nicht zu eng waehlen:
#: Windows-Nachtlicht (und f.lux) faerbt den GANZEN Bildschirm warm -- in
#: deinem 03:14-Screenshot ist der Chattext (255,200,200) statt (255,255,255),
#: also 55 Spreizung. Mit 46 hatte die Erkennung dort NICHTS gesehen.
WHITE_MAX_SPREAD = 70


def ink_mask(region_bgr, white_min=WHITE_MIN, max_spread=WHITE_MAX_SPREAD):
    """BGR-Ausschnitt -> ``uint8``-Maske (1 = Textpixel). ``None`` bei Murks.

    Graustufen-Eingaben (Tests) werden nur ueber ``white_min`` geprueft.
    """
    try:
        arr = np.asarray(region_bgr)
    except Exception:
        return None
    if arr is None or getattr(arr, 'size', 0) == 0:
        return None
    try:
        if arr.ndim == 2:
            return (arr >= white_min).astype(np.uint8)
        if arr.ndim == 3 and arr.shape[2] >= 3:
            chans = arr[:, :, :3].astype(np.int16)
            lo = chans.min(axis=2)
            hi = chans.max(axis=2)
            return ((lo >= white_min) &
                    ((hi - lo) <= max_spread)).astype(np.uint8)
    except Exception:
        return None
    return None


# -- Zeilen ------------------------------------------------------------------

#: So viele Textpixel muss eine Bildzeile mindestens haben, um als Teil einer
#: Chatzeile zu gelten. Haelt einzelne weisse Sprenkel (Lichtkanten) draussen.
MIN_ROW_INK = 2
#: Kuerzeste Zeile in Pixeln -- darunter ist es Rauschen, kein Text.
MIN_LINE_HEIGHT = 4
#: So viele leere Bildzeilen duerfen INNERHALB einer Textzeile liegen
#: (Unterlaengen von g/p/j haengen unter der Grundlinie).
LINE_GAP = 1


def line_bands(mask, min_row_ink=MIN_ROW_INK, min_height=MIN_LINE_HEIGHT,
               gap=LINE_GAP):
    """Maske -> Zeilenbaender ``[(y0, y1_exklusiv), ...]``, oben nach unten."""
    if mask is None:
        return []
    try:
        rows = np.asarray(mask).sum(axis=1)
    except Exception:
        return []
    hot = rows >= max(1, int(min_row_ink))
    bands, start, empty = [], None, 0
    for y, on in enumerate(hot):
        if on:
            if start is None:
                start = y
            empty = 0
        elif start is not None:
            empty += 1
            if empty > gap:
                end = y - empty + 1
                if end - start >= min_height:
                    bands.append((start, end))
                start, empty = None, 0
    if start is not None and len(hot) - start >= min_height:
        bands.append((start, len(hot)))
    return bands


#: Spaltenluecke, ab der ein neues Wort beginnt -- als Vielfaches der
#: Zeilenhoehe, damit es bei jeder Schriftgroesse passt. Gemessen an der
#: Metin2-Chatschrift: Zeichenluecke ~0.05*h, Wortabstand ~0.25*h.
WORD_GAP_FRAC = 0.14


def _runs(vec):
    """Indexpaare zusammenhaengender Nicht-Null-Laeufe."""
    out, start = [], None
    for i, v in enumerate(vec):
        if v:
            if start is None:
                start = i
        elif start is not None:
            out.append((start, i))
            start = None
    if start is not None:
        out.append((start, len(vec)))
    return out


def line_features(mask, band, word_gap_frac=WORD_GAP_FRAC):
    """Merkmale einer Chatzeile. Alles skaleninvariant.

    Rueckgabe (dict) oder ``None``:

    ``words``      Anzahl Woerter
    ``widths``     Wortbreiten als Bruchteil der Gesamt-Textbreite
    ``glyphs``     Zeichensegmente je Wort
    ``last_ratio`` Breite letztes Wort / Breite zweites Wort (0.0 bei < 2)
    ``height``     Zeilenhoehe in Pixeln
    ``key``        grober Fingerabdruck, um "gleiche Zeile" zu erkennen
    """
    if mask is None or band is None:
        return None
    try:
        y0, y1 = int(band[0]), int(band[1])
        sub = np.asarray(mask)[y0:y1, :]
        if sub.size == 0:
            return None
        col = sub.sum(axis=0)
    except Exception:
        return None

    chars = _runs(col > 0)
    if not chars:
        return None

    height = max(1, y1 - y0)
    gap = max(2, int(round(word_gap_frac * height)))

    words, cur = [], [chars[0][0], chars[0][1], 1]
    for a, b in chars[1:]:
        if a - cur[1] <= gap:
            cur[1] = b
            cur[2] += 1
        else:
            words.append(tuple(cur))
            cur = [a, b, 1]
    words.append(tuple(cur))

    spans = [(a, b) for a, b, _n in words]
    glyphs = [n for _a, _b, n in words]
    total = float(sum(b - a for a, b in spans)) or 1.0
    widths = [round((b - a) / total, 4) for a, b in spans]

    last_ratio = 0.0
    if len(spans) >= 2:
        second = float(spans[1][1] - spans[1][0]) or 1.0
        last_ratio = round((spans[-1][1] - spans[-1][0]) / second, 3)

    key = (len(spans), tuple(int(round(w * 40)) for w in widths))
    return {
        'words': len(spans),
        'widths': widths,
        'glyphs': glyphs,
        'spans': spans,
        'last_ratio': last_ratio,
        'height': height,
        'width_px': int(spans[-1][1] - spans[0][0]),
        'key': key,
    }


# -- Klassifikation ----------------------------------------------------------

#: Grenze fuer "letztes Wort / zweites Wort".
#: An deinem Screenshot gemessen (Client 3620px-Desktop, Chat-Protokoll):
#:   "Der Abbau war erfolgreich."     -> 1.72
#:   "Der Abbau ist fehlgeschlagen."  -> 2.35
#: Grenze in die Mitte. ``lernen`` misst die Werte auf deinem Rechner nach.
FAIL_RATIO = 2.05
#: Zweite, unabhaengige Stimme: Zeichensegmente im letzten Wort. Gemessen:
#: "erfolgreich." = 11 Segmente, "fehlgeschlagen." = 14 -> Grenze dazwischen.
FAIL_GLYPHS = 13


def classify(feat, fail_ratio=FAIL_RATIO, fail_glyphs=FAIL_GLYPHS):
    """Merkmale -> ``(typ, sicher)``.

    ``sicher`` ist ``False``, wenn die beiden Stimmen (Breitenverhaeltnis und
    Zeichenzahl) sich widersprechen. Der Bot behandelt unsicher wie Erfolg --
    ein ueberfluessiges Y kostet nichts, ein fehlendes den Drop.
    """
    if not feat:
        return OTHER, True
    n = feat.get('words', 0)
    glyphs = feat.get('glyphs') or []

    if n == 2:
        # "Abbauen beendet." = [7, 8] Segmente.
        # ACHTUNG, gleiche Form: "Diamantstein erhalten" = [12, 8]. Die Drop-
        # Zeile darf keinen Nachklick ausloesen, deshalb wird das erste Wort
        # mitgeprueft. Kurze Erznamen ("Eisenerz erhalten" = [8, 8]) bleiben
        # trotzdem nicht unterscheidbar -- der Fehlklick ist folgenlos, weil
        # ein Klick auf eine laufende Ader nichts tut.
        if len(glyphs) == 2 and 5 <= glyphs[0] <= 7 and 6 <= glyphs[1] <= 10:
            return STOPPED, True
        return OTHER, True

    if n == 4:
        ratio = feat.get('last_ratio', 0.0)
        by_ratio = FAIL if ratio >= fail_ratio else SUCCESS
        by_glyph = FAIL if glyphs[-1] >= fail_glyphs else SUCCESS
        return by_ratio, (by_ratio == by_glyph)

    if n == 5:
        # "Deine Abbau-Punkte sind gestiegen! (1.093/6.000)" -- Begleitzeile.
        return POINTS, True

    return OTHER, True


def read_line(region_bgr, **kw):
    """Bequemer Einzelaufruf: Ausschnitt -> ``(typ, sicher, merkmale)`` der
    UNTERSTEN Zeile. Fuer Tests und den ``lernen``-Modus."""
    mask = ink_mask(region_bgr)
    bands = line_bands(mask)
    if not bands:
        return OTHER, True, None
    feat = line_features(mask, bands[-1])
    typ, sure = classify(feat, **kw)
    return typ, sure, feat


# -- Neue Zeilen erkennen ----------------------------------------------------

class ChatTail(object):
    """Merkt sich die letzten Zeilen und meldet, was NEU dazugekommen ist.

    Der Chat scrollt nach oben: die neueste Meldung steht immer unten. Zwei
    aufeinanderfolgende Bilder werden deshalb ueber die Zeilen-Fingerabdruecke
    verglichen -- der laengste gemeinsame Abschnitt ist der alte Stand, alles
    darunter ist neu. Das erkennt auch mehrere Zeilen auf einmal (bei Erfolg
    kommen drei kurz hintereinander) und ist gegen ein einzelnes verpasstes
    Bild unempfindlich.

    Reine Logik: bekommt eine fertige Maske, kennt weder Uhr noch Fenster.
    """

    def __init__(self, keep=8, fail_ratio=FAIL_RATIO, fail_glyphs=FAIL_GLYPHS):
        self.keep = max(2, int(keep))
        self.fail_ratio = float(fail_ratio)
        self.fail_glyphs = int(fail_glyphs)
        self._prev = []          # Fingerabdruecke des letzten Bildes
        self.seen = 0

    def reset(self):
        self._prev = []

    def update(self, mask):
        """-> Liste der NEUEN Zeilen als ``(typ, sicher, merkmale)``."""
        bands = line_bands(mask)
        if not bands:
            self._prev = []
            return []
        feats = [line_features(mask, b) for b in bands]
        feats = [f for f in feats if f]
        if not feats:
            self._prev = []
            return []
        keys = [f['key'] for f in feats][-self.keep:]
        feats = feats[-len(keys):]

        if not self._prev:
            self._prev = keys
            return []                      # erster Blick: nichts ist "neu"

        # Groesste Ueberlappung suchen: Ende von _prev == Anfang von keys.
        overlap = 0
        for n in range(min(len(self._prev), len(keys)), 0, -1):
            if self._prev[-n:] == keys[:n]:
                overlap = n
                break
        fresh = feats[overlap:] if overlap else \
            (feats if keys != self._prev else [])
        self._prev = keys
        out = []
        for f in fresh:
            typ, sure = classify(f, self.fail_ratio, self.fail_glyphs)
            out.append((typ, sure, f))
        self.seen += len(out)
        return out


# -- Schwellen messen statt raten --------------------------------------------

#: Kandidaten fuer die Tinte-Kalibrierung. Gross genug fuer Nachtlicht
#: (warmer Bildschirm -> Weiss ist farbig), eng genug, um Boden auszuschliessen.
INK_GRID_MIN = (215, 200, 185, 170, 150)
INK_GRID_SPREAD = (24, 46, 70, 95)


def _ink_score(mask):
    """Wie sehr sieht diese Maske nach Chatzeilen aus? Groesser ist besser.

    Bewertet wird, was Text von Untergrund unterscheidet: mehrere Zeilen
    gleicher Hoehe, in gleichmaessigem Abstand, mit wenig Flaeche.
    """
    if mask is None or getattr(mask, 'size', 0) == 0:
        return -1.0
    frac = float(mask.mean())
    if frac < 0.002 or frac > 0.30:          # leer bzw. zugelaufen
        return -1.0
    bands = line_bands(mask)
    if not bands:
        return -1.0
    heights = sorted(b - a for a, b in bands)
    med = heights[len(heights) // 2] or 1
    gleich = sum(1 for h in heights if 0.6 * med <= h <= 1.6 * med)
    score = float(gleich)
    if len(bands) > 1:
        gaps = [b[0] - a[0] for a, b in zip(bands, bands[1:])]
        gmed = sorted(gaps)[len(gaps) // 2] or 1
        regelmaessig = sum(1 for g in gaps if 0.7 * gmed <= g <= 1.4 * gmed)
        score += float(regelmaessig)
    return score - 4.0 * frac                # Flaeche kostet


def calibrate_ink(region_bgr, mins=INK_GRID_MIN, spreads=INK_GRID_SPREAD):
    """Passende ``(white_min, max_spread)`` fuer DIESEN Bildschirm suchen.

    Noetig, weil "weiss" nicht immer weiss ist: Windows-Nachtlicht, f.lux und
    ein kalibriertes Monitorprofil faerben den ganzen Bildschirm. Statt eine
    Zahl zu raten (der Fehler, den alle Vorlagen-Bots machen), wird hier die
    Kombination genommen, unter der der Ausschnitt am ehesten wie Textzeilen
    aussieht. ``None``, wenn gar nichts passt.
    """
    best, best_score = None, 0.0
    for wm in mins:
        for sp in spreads:
            score = _ink_score(ink_mask(region_bgr, wm, sp))
            if score > best_score:
                best, best_score = (wm, sp), score
    return best
