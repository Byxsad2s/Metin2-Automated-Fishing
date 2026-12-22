# -*- coding: utf-8 -*-
"""Bilderkennung fuer den Abbau: Bewegung messen, Ader wiederfinden.

Zwei Aufgaben, bewusst getrennt gehalten:

**1. Bewegung (``activity``)** -- das Hauptsignal. Zwei aufeinanderfolgende
Bilder desselben Ausschnitts werden verglichen; das Mass ist der ANTEIL der
Pixel, die sich um mehr als ``pixel_delta`` geaendert haben. Ein Anteil statt
einer Summe, damit die Zahl nicht von der Ausschnittgroesse abhaengt -- genau
das macht eine an einem Client gemessene Schwelle auf einen anderen (andere
Aufloesung, anderer Monitor) uebertragbar. Vorher wird auf eine feste
Kantenlaenge heruntergerechnet: das mittelt Rendering-Rauschen weg und macht
den Vergleich billig genug fuer 10-20 Bilder/s.

**2. Ader wiederfinden (``VeinRef``)** -- die Sicherung. Beim Scharfschalten
wird der Ausschnitt an der geklickten Stelle als Vorlage gemerkt und spaeter
massstab-tolerant (``scale_match``) in einem kleinen Suchfenster gesucht.

    Der Knackpunkt: waehrend des Abbaus steht die **Figur vor der Ader** und
    verdeckt sie teilweise. Eine Vorlage, die nur die freie Ader kennt, faellt
    dann zuverlaessig unter jede Schwelle -- und ein Bot, der daraufhin
    "Ader weg" meldet, haelt bei JEDEM Zyklus an.

    Loesung: ``VeinRef`` haelt MEHRERE Referenzen und lernt die verdeckte
    Ansicht im laufenden Betrieb dazu (``learn``). Bewertet wird immer mit dem
    BESTEN Treffer. Gelernt wird nur, wenn der Bot ohnehin sicher ist, dass
    die Ader noch da ist (naemlich direkt nach einem Zyklus mit Bewegung) --
    sonst wuerde er sich den leeren Boden als "Ader" merken.

DISZIPLIN
---------
* ``cv2``/``numpy`` werden WEICH importiert -> das Modul ist auch ohne sie
  importierbar (headless/CI); die Funktionen liefern dann neutrale Werte.
* Wirft NIE. Jeder Fehlerpfad liefert 0.0 / None / False.
* Keine Zustandsaenderung ohne expliziten Aufruf -> die Erkennung bleibt
  vom Ablauf (``mining.state``) sauber getrennt.
"""

try:
    import cv2 as _cv
except Exception:                       # pragma: no cover - ohne cv2 inaktiv
    _cv = None
try:
    import numpy as _np
except Exception:                       # pragma: no cover
    _np = None

from mining import geometry as G

try:
    import scale_match as _scale
except Exception:                       # pragma: no cover
    _scale = None


#: Ab dieser Helligkeitsaenderung (0-255) gilt ein Pixel als "veraendert".
#: 12 liegt deutlich ueber dem Rauschen eines statischen Bildes (gemessen
#: typischerweise <6) und unter dem, was eine Schwungbewegung erzeugt.
DEFAULT_PIXEL_DELTA = 12

#: Massstabs-Reihe fuer die Ader-Suche. Anders als beim UI (feste Oberflaechen-
#: Skalierung) veraendert sich die Ader-Groesse hier nur durch die Aufloesung
#: und leichtes Kamera-Zoom -- ein enges Raster genuegt und ist schnell.
VEIN_SCALES = (1.00, 1.05, 0.95, 1.10, 0.90, 1.15, 0.85, 1.20, 0.80)

#: So viele Referenzansichten haelt ``VeinRef`` hoechstens.
MAX_REFS = 4


def available():
    """``True``, wenn die Bilderkennung ueberhaupt arbeiten kann."""
    return _cv is not None and _np is not None


def crop(bgr, rect):
    """Ausschnitt ``(x, y, w, h)`` als Kopie -- oder ``None``."""
    if bgr is None:
        return None
    try:
        h, w = bgr.shape[:2]
        x, y, cw, ch = G.clamp_rect(rect, (w, h))
        sub = bgr[y:y + ch, x:x + cw]
        if sub.size == 0:
            return None
        return sub.copy()
    except Exception:
        return None


def activity_frame(bgr, rect, downscale=G.ACTIVITY_DOWNSCALE):
    """Ausschnitt -> kleines Graubild, wie es :func:`activity` erwartet.

    Das Ergebnis ist absichtlich winzig (Default 96 px Kante): so kostet ein
    Vergleich Bruchteile einer Millisekunde, und Rauschen einzelner Pixel
    faellt durch die Mittelung weg.
    """
    if not available():
        return None
    sub = crop(bgr, rect)
    if sub is None:
        return None
    try:
        gray = _cv.cvtColor(sub, _cv.COLOR_BGR2GRAY)
        side = max(16, int(downscale))
        h, w = gray.shape[:2]
        if max(h, w) > side:
            scale = side / float(max(h, w))
            gray = _cv.resize(gray, (max(8, int(w * scale)),
                                     max(8, int(h * scale))),
                              interpolation=_cv.INTER_AREA)
        return gray
    except Exception:
        return None


def activity(prev_gray, cur_gray, pixel_delta=DEFAULT_PIXEL_DELTA):
    """Bewegungsmass zweier aufeinanderfolgender Graubilder: 0.0 bis 1.0.

    Der Wert ist der Anteil der Pixel, die sich um mehr als ``pixel_delta``
    geaendert haben. Unterschiedlich grosse Bilder (Fenstergroesse hat sich
    geaendert) liefern 0.0 statt eines Fehlers -- der naechste Vergleich
    passt dann wieder.
    """
    if prev_gray is None or cur_gray is None or _np is None:
        return 0.0
    try:
        if prev_gray.shape != cur_gray.shape or prev_gray.size == 0:
            return 0.0
        diff = _cv.absdiff(prev_gray, cur_gray) if _cv is not None \
            else _np.abs(prev_gray.astype(_np.int16)
                         - cur_gray.astype(_np.int16))
        changed = int((diff > int(pixel_delta)).sum())
        return float(changed) / float(prev_gray.size)
    except Exception:
        return 0.0


class ActivityMeter(object):
    """Haelt das Vorbild und liefert je Bild ein Bewegungsmass.

    Zusaetzlich eine kurze Glaettung ueber die letzten ``smooth`` Werte: ein
    einzelnes Ausreisser-Bild (Blitz, Wettereffekt, ein vorbeilaufender
    Spieler fuer einen Frame) soll den Zyklus nicht steuern. Die Glaettung ist
    ein Maximum-Fenster, kein Mittelwert -- sie darf Bewegung nicht
    wegmitteln, nur Ruhe verzoegern. Ruhe zu spaet zu erkennen kostet
    Sekundenbruchteile; Bewegung zu uebersehen kostet einen Fehlklick.
    """

    def __init__(self, rect, threshold=0.02, pixel_delta=DEFAULT_PIXEL_DELTA,
                 downscale=G.ACTIVITY_DOWNSCALE, smooth=2):
        self.rect = tuple(rect)
        self.threshold = float(threshold)
        self.pixel_delta = int(pixel_delta)
        self.downscale = int(downscale)
        self.smooth = max(1, int(smooth))
        self._prev = None
        self._recent = []
        self.last_value = 0.0

    def reset(self):
        self._prev = None
        self._recent = []
        self.last_value = 0.0

    def set_rect(self, rect):
        """Beobachtungsfeld wechseln (neue Ader) -> Vorbild verwerfen."""
        self.rect = tuple(rect)
        self.reset()

    def feed(self, bgr):
        """Neues Bild einspeisen. -> ``(value, active)``.

        Das allererste Bild liefert ``(0.0, False)`` -- es gibt noch kein
        Vorbild. Das ist richtig so: lieber einmal "ruhig" zu viel (der
        Zustandsautomat wartet dann), als eine erfundene Bewegung.
        """
        gray = activity_frame(bgr, self.rect, self.downscale)
        if gray is None:
            return (0.0, False)
        value = activity(self._prev, gray, self.pixel_delta)
        self._prev = gray
        self._recent.append(value)
        if len(self._recent) > self.smooth:
            self._recent.pop(0)
        smoothed = max(self._recent) if self._recent else value
        self.last_value = smoothed
        return (smoothed, smoothed >= self.threshold)


class VeinRef(object):
    """Gemerkte Ansichten der Ader + massstab-tolerante Wiedersuche.

    ``add`` legt eine Referenz an (die freie Ader beim Scharfschalten),
    ``learn`` darf im Betrieb weitere hinzufuegen (die von der Figur teilweise
    verdeckte Ansicht). ``score`` liefert die beste Aehnlichkeit ueber alle
    Referenzen -- und damit ein Mass, das auch waehrend des Abbaus stabil
    bleibt.
    """

    def __init__(self, search_rect=None, max_refs=MAX_REFS):
        self.refs = []
        self.search_rect = tuple(search_rect) if search_rect else None
        self.max_refs = max(1, int(max_refs))
        self.base_scale = None
        self.last_ncc = 0.0
        self.last_center = None

    def add(self, patch):
        """Referenz aufnehmen. ``True``, wenn sie brauchbar war."""
        if patch is None or not available():
            return False
        try:
            if patch.shape[0] < 8 or patch.shape[1] < 8:
                return False
        except Exception:
            return False
        self.refs.append(patch)
        if len(self.refs) > self.max_refs:
            # Die ERSTE Referenz (freie Ader) nie verwerfen -- sie ist die
            # einzige, von der wir sicher wissen, was sie zeigt.
            del self.refs[1]
        return True

    def add_from(self, bgr, rect):
        """Referenz direkt aus einem Bild ausschneiden."""
        return self.add(crop(bgr, rect))

    def learn(self, bgr, rect):
        """Zusaetzliche Ansicht dazulernen (z.B. Ader hinter der Figur).

        Nur aufrufen, wenn unabhaengig feststeht, dass die Ader noch da ist --
        sonst merkt sich der Bot leeren Boden und die Sicherung ist wertlos.
        """
        if len(self.refs) >= self.max_refs:
            return False
        return self.add_from(bgr, rect)

    @property
    def ready(self):
        return bool(self.refs) and available() and _scale is not None

    def score(self, bgr):
        """Beste Aehnlichkeit ueber alle Referenzen. -> ``(ncc, center)``.

        ``center`` ist die Bildmitte des besten Treffers -- damit liesse sich
        der Klickpunkt spaeter nachfuehren, falls die Kamera doch wandert.
        Ohne cv2/scale_match: ``(1.0, None)`` = "keine Aussage, nicht stoeren".
        """
        if not self.ready or bgr is None:
            return (1.0, None)
        best = (0.0, None, None)
        for ref in self.refs:
            try:
                ok, center, ncc, scale = _scale.find_center(
                    bgr, ref, thresh=0.0, base_scale=self.base_scale,
                    scales=VEIN_SCALES, roi=self.search_rect, refine=False)
                del ok
                if ncc > best[0]:
                    best = (float(ncc), center, scale)
            except Exception:
                continue
        if best[2] is not None:
            self.base_scale = best[2]
        self.last_ncc = best[0]
        self.last_center = best[1]
        return (best[0], best[1])


def build(anchor, client_size, cfg=None):
    """Erkennung fuer eine Ader zusammenbauen. -> ``(meter, vein)``.

    Ein Ort, an dem Geometrie und Schwellen zusammenkommen, damit Runner,
    Aufnahme-Werkzeug und Replay garantiert dieselben Kaesten benutzen -- sonst
    misst die Kalibrierung etwas anderes als der Betrieb.
    """
    cfg = cfg or {}
    act_rect = G.activity_box(anchor, client_size)
    meter = ActivityMeter(
        act_rect,
        threshold=cfg.get('activity_threshold', 0.02),
        pixel_delta=cfg.get('pixel_delta', DEFAULT_PIXEL_DELTA),
        downscale=cfg.get('downscale', G.ACTIVITY_DOWNSCALE),
        smooth=cfg.get('activity_smooth', 2))
    vein = VeinRef(search_rect=G.search_box(anchor, client_size))
    return (meter, vein)
