# -*- coding: utf-8 -*-
"""Geometrie des Abbau-Moduls -- **aufloesungs-unabhaengig** (nur stdlib).

WARUM ALLES RELATIV IST
-----------------------
Die aelteren Module (``seher``, ``puzzle``) sind an einem 800x600-Client
kalibriert: dort sind feste Pixelabstaende richtig, weil das Spiel-UI in einem
Fenster fester Groesse gezeichnet wird. Der Nutzer hat fuer den Bergbau
ausdruecklich das Gegenteil verlangt -- *"in any resolution"*.

Das geht hier auch problemlos, weil dieses Modul **kein Spiel-UI** vermisst
(keine Knopf-Koordinaten, keine Zellenraster), sondern nur zwei Dinge kennt:

* wo die Figur steht  -> in Metin2 ist die Kamera figurgebunden, die Figur
  steht also **immer ungefaehr in der Mitte des Sichtfelds**, in jeder
  Aufloesung. Ein Ausschnitt "um die Mitte" ist damit per Konstruktion
  aufloesungs-unabhaengig.
* wo der Nutzer geklickt hat -> das merken wir uns als **Bruchteil** der
  Client-Flaeche, nicht als Pixel. Aendert er die Aufloesung, ist der Punkt
  danach ungefaehr richtig statt voellig falsch (und die Ader-Vorlage wird
  ohnehin massstab-tolerant gesucht).

Alle Laengen haengen an der Client-**Hoehe**, nicht an der Breite: die Figur
wird bei 16:9 nicht breiter als bei 4:3, das Sichtfeld nur seitlich groesser.
Wer hier die Breite nimmt, bekommt auf einem Ultrawide-Monitor einen absurd
grossen Suchbereich.

DISZIPLIN
---------
* Nur stdlib -> headless testbar, keine Importe aus dem Rest des Projekts.
* Wirft NIE. Unsinnige Eingaben (0-Groesse, None, Text) liefern brauchbare
  Ersatzwerte statt eines Absturzes mitten im Lauf.
"""

# -- Figur ------------------------------------------------------------------

#: Mittelpunkt der Figur als Bruchteil von (Breite, Hoehe) des Client-Bereichs.
#: y leicht ueber der Mitte: die Kamera blickt von schraeg oben, der Koerper
#: liegt dadurch oberhalb des geometrischen Bildmittelpunkts, die Fuesse etwa
#: darauf. Live nachjustierbar (``mining.char_center``), aber der Default
#: trifft in jeder getesteten Aufloesung den Oberkoerper.
CHAR_CENTER_FRAC = (0.50, 0.46)

#: Groesse des Figur-Kastens als Bruchteil der Client-HOEHE (Breite, Hoehe).
#: Gross genug fuer Schwungarm + Werkzeug, klein genug, dass nicht die halbe
#: Spielwelt (fremde Spieler, Mobs, Wetter) mit hineinzaehlt.
CHAR_BOX_FRAC = (0.17, 0.30)

# -- Ader -------------------------------------------------------------------

#: Kantenlaenge des Ader-Kastens als Bruchteil der Client-HOEHE (quadratisch).
ANCHOR_BOX_FRAC = 0.15

#: Suchbereich, in dem die Ader-Vorlage wiedergefunden wird -- Vielfaches des
#: Ader-Kastens. Die Kamera steht still (kein Pathing!), also reicht wenig
#: Spielraum; er faengt Kamera-Wackler und leichten Fenster-Versatz ab.
SEARCH_BOX_FACTOR = 2.6

# -- Bewegungsmessung -------------------------------------------------------

#: Der Aktivitaets-Ausschnitt wird vor dem Vergleich auf diese Kantenlaenge
#: heruntergerechnet. Zweck ist NICHT nur Tempo: das Verkleinern mittelt
#: Kompressions-/Rendering-Rauschen weg, sodass die Schwelle zwischen "steht"
#: und "schwingt" auf jeder Aufloesung in derselben Groessenordnung landet.
#: Genau das macht die Kalibrierung uebertragbar.
ACTIVITY_DOWNSCALE = 96

#: Obergrenze fuer die Kantenlaenge des Aktivitaets-Ausschnitts, als Bruchteil
#: der Client-Hoehe. Schutz vor einer verkonfigurierten Ader weit ausserhalb
#: des Bildes, die sonst einen riesigen Ausschnitt aufspannen wuerde.
ACTIVITY_MAX_FRAC = 0.62


def _f(value, fallback=0.0):
    """float() ohne Ausnahmen."""
    try:
        out = float(value)
    except (TypeError, ValueError):
        return float(fallback)
    if out != out:                      # NaN
        return float(fallback)
    return out


def _i(value, fallback=0):
    """int() ohne Ausnahmen."""
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return int(fallback)


def _client(size):
    """``(w, h)`` als positive ints. Entartete Groessen -> 800x600."""
    try:
        w, h = _i(size[0]), _i(size[1])
    except Exception:
        return (800, 600)
    if w < 16 or h < 16:
        return (800, 600)
    return (w, h)


def to_fraction(point, client_size):
    """Fenster-Pixel -> Bruchteil ``(fx, fy)`` der Client-Flaeche.

    So wird der vom Nutzer geklickte Punkt gespeichert: eine Aufloesungs-
    aenderung macht ihn dann ungenau, aber nicht sinnlos.
    """
    w, h = _client(client_size)
    return (_f(point[0]) / w, _f(point[1]) / h) if point else (0.5, 0.5)


def from_fraction(frac, client_size):
    """Bruchteil -> Fenster-Pixel ``(x, y)``, auf den Client geklemmt."""
    w, h = _client(client_size)
    if not frac:
        return (w // 2, h // 2)
    x = min(max(_i(_f(frac[0], 0.5) * w), 0), w - 1)
    y = min(max(_i(_f(frac[1], 0.5) * h), 0), h - 1)
    return (x, y)


def _box(center, size, client_size):
    """Zentrierter, auf den Client geklemmter Kasten ``(x, y, w, h)``."""
    cw, ch = _client(client_size)
    bw = max(4, _i(size[0]))
    bh = max(4, _i(size[1]))
    x = _i(center[0]) - bw // 2
    y = _i(center[1]) - bh // 2
    x = min(max(x, 0), max(cw - 1, 0))
    y = min(max(y, 0), max(ch - 1, 0))
    bw = min(bw, cw - x)
    bh = min(bh, ch - y)
    return (x, y, max(1, bw), max(1, bh))


def char_center(client_size, frac=CHAR_CENTER_FRAC):
    """Bildpunkt, an dem die eigene Figur steht (Kamera ist figurgebunden)."""
    w, h = _client(client_size)
    return (_i(_f(frac[0], CHAR_CENTER_FRAC[0]) * w),
            _i(_f(frac[1], CHAR_CENTER_FRAC[1]) * h))


def char_box(client_size, frac=CHAR_CENTER_FRAC, box_frac=CHAR_BOX_FRAC):
    """Kasten um die Figur ``(x, y, w, h)`` -- Laengen an der Hoehe."""
    _w, h = _client(client_size)
    return _box(char_center(client_size, frac),
                (_f(box_frac[0], CHAR_BOX_FRAC[0]) * h,
                 _f(box_frac[1], CHAR_BOX_FRAC[1]) * h),
                client_size)


def anchor_box(anchor, client_size, box_frac=ANCHOR_BOX_FRAC):
    """Quadratischer Kasten um die angeklickte Ader ``(x, y, w, h)``."""
    _w, h = _client(client_size)
    side = _f(box_frac, ANCHOR_BOX_FRAC) * h
    return _box(anchor, (side, side), client_size)


def search_box(anchor, client_size, box_frac=ANCHOR_BOX_FRAC,
               factor=SEARCH_BOX_FACTOR):
    """Suchbereich fuer das Wiederfinden der Ader-Vorlage."""
    _w, h = _client(client_size)
    side = _f(box_frac, ANCHOR_BOX_FRAC) * h * max(1.0, _f(factor, 1.0))
    return _box(anchor, (side, side), client_size)


def union(a, b):
    """Umschliessendes Rechteck zweier ``(x, y, w, h)``-Kaesten."""
    ax, ay, aw, ah = (_i(v) for v in a)
    bx, by, bw, bh = (_i(v) for v in b)
    x0 = min(ax, bx)
    y0 = min(ay, by)
    x1 = max(ax + aw, bx + bw)
    y1 = max(ay + ah, by + bh)
    return (x0, y0, max(1, x1 - x0), max(1, y1 - y0))


def activity_box(anchor, client_size, frac=CHAR_CENTER_FRAC,
                 box_frac=CHAR_BOX_FRAC, anchor_frac=ANCHOR_BOX_FRAC,
                 max_frac=ACTIVITY_MAX_FRAC):
    """Ausschnitt, in dem die Abbau-Bewegung gemessen wird.

    Das ist die Vereinigung aus Figur-Kasten und Ader-Kasten: waehrend des
    Abbaus steht die Figur **an** der Ader, die Bewegung (Schwung, Funken,
    Werkzeug) liegt also sicher in diesem Bereich -- egal ob die Ader beim
    Anklicken links, rechts, oben oder unten von der Figur lag.

    Die Vereinigung wird gedeckelt: liegt ``anchor`` unplausibel weit weg
    (Fehlklick, veraltete Kalibrierung nach Aufloesungswechsel), waere der
    Ausschnitt sonst riesig -- und ein riesiger Ausschnitt misst vor allem die
    lebende Spielwelt statt der eigenen Figur. Dann gilt nur der Figur-Kasten.
    """
    ch_box = char_box(client_size, frac, box_frac)
    if anchor is None:
        return ch_box
    box = union(ch_box, anchor_box(anchor, client_size, anchor_frac))
    _w, h = _client(client_size)
    cap = max(_f(max_frac, ACTIVITY_MAX_FRAC), 0.05) * h
    if box[2] > cap or box[3] > cap:
        return ch_box
    return box


def clamp_rect(rect, client_size):
    """Rechteck auf den Client klemmen; liefert immer ein gueltiges Rechteck."""
    cw, ch = _client(client_size)
    x, y, w, h = (_i(v) for v in rect)
    x = min(max(x, 0), max(cw - 1, 0))
    y = min(max(y, 0), max(ch - 1, 0))
    w = min(max(w, 1), cw - x)
    h = min(max(h, 1), ch - y)
    return (x, y, w, h)


def describe(anchor, client_size):
    """Einzeiler fuers Log beim Scharfschalten -- was wurde eigentlich gesetzt?"""
    w, h = _client(client_size)
    ax, ay, aw, ah = activity_box(anchor, client_size)
    fx, fy = to_fraction(anchor, client_size) if anchor else (0.0, 0.0)
    return ('Client %dx%d, Ader @ %s (%.3f/%.3f), Bewegungsfeld %dx%d @ %d,%d'
            % (w, h, tuple(anchor) if anchor else '-', fx, fy, aw, ah, ax, ay))
