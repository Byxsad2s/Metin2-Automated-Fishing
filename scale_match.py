# -*- coding: utf-8 -*-
"""Massstab-tolerante Template-Suche (ein Ort, eine Regel).

WARUM ES DAS GIBT
-----------------
Alle mitgelieferten Vorlagen (``seher/templates/*``, ``images/*``) sind an einem
Client mit der Referenz-Oberflaeche kalibriert. Es gibt aber Clients, die ihre
Oberflaeche GROESSER zeichnen -- gemessen an einem realen Fall: Inventar-Slots
40 px statt 32, Puzzle-Zellen 40 px statt 32, der ``Ja``-Knopf 56x17 statt 45x17,
also durchgaengig Faktor 1,25.

Fuer ``cv2.matchTemplate`` ist das fatal: die Form stimmt, die GROESSE nicht --
und TM_CCOEFF_NORMED bricht dabei ein. Im Log eines solchen Clients liegt jeder
einzelne Wert zwischen 0,32 und 0,52, also unter jeder sinnvollen Schwelle:
nichts wird gefunden, obwohl alles sichtbar ist. Nachgemessen am selben Bild
liefert derselbe ``Ja``-Knopf bei mitgesuchtem Massstab **0,955**.

Genau das macht dieses Modul: dieselbe Suche, nur zusaetzlich ueber eine
Massstabs-Reihe. Der gefundene Massstab wird vom Aufrufer gecacht und beim
naechsten Mal ZUERST probiert -- dann kostet die Suche wieder genau einen
``matchTemplate``-Aufruf wie bisher.

DISZIPLIN
---------
* Wirft NIE. Jeder Fehlerpfad liefert ``(False, (0, 0), 0.0, None)``.
* ``cv2``/``numpy`` werden WEICH importiert -> headless importierbar/testbar.
* Bei ``scale=1.0`` ist das Ergebnis identisch zum bisherigen Single-Scale-Pfad
  (dieselbe Methode, dieselbe Rundung) -> ein Client mit Referenz-Oberflaeche
  verhaelt sich unveraendert.
"""

try:
    import cv2 as cv
except Exception:  # pragma: no cover - ohne cv2 ist die Suche inaktiv
    cv = None


#: Grobraster der Massstabs-Suche. Deckt kleinere (0,80) bis deutlich groessere
#: (1,60) Oberflaechen ab; 1,00 ist enthalten, damit ein Referenz-Client im
#: ersten Schritt trifft.
COARSE_SCALES = (1.00, 1.25, 1.10, 1.40, 1.15, 1.05, 1.20, 1.30, 1.35, 1.50,
                 1.45, 1.55, 1.60, 0.95, 0.90, 0.85, 0.80)

#: Feinraster um den besten Grobtreffer (relativ), damit der Massstab auf ~1 %
#: genau wird -- die Klickmitte haengt daran.
FINE_STEPS = (-0.06, -0.05, -0.04, -0.03, -0.02, -0.01,
              0.01, 0.02, 0.03, 0.04, 0.05, 0.06)

#: Massstaebe ausserhalb dieses Bereichs gelten als unplausibel.
SCALE_MIN = 0.60
SCALE_MAX = 2.00

_MISS = (False, (0, 0), 0.0, None)


def _resized(template, scale):
    """Vorlage auf ``scale`` skaliert (``scale == 1.0`` -> Original, byte-gleich)."""
    if scale == 1.0:
        return template
    h, w = template.shape[:2]
    new_w = int(round(w * scale))
    new_h = int(round(h * scale))
    if new_w < 4 or new_h < 4:
        return None
    interp = cv.INTER_AREA if scale < 1.0 else cv.INTER_CUBIC
    return cv.resize(template, (new_w, new_h), interpolation=interp)


def _match_at(image, template, scale):
    """Ein ``matchTemplate``-Lauf bei ``scale``. -> ``(ncc, (x, y), (w, h))`` oder ``None``."""
    tpl = _resized(template, scale)
    if tpl is None:
        return None
    th, tw = tpl.shape[:2]
    ih, iw = image.shape[:2]
    if th > ih or tw > iw:
        return None
    result = cv.matchTemplate(image, tpl, cv.TM_CCOEFF_NORMED)
    _mn, mx, _ml, loc = cv.minMaxLoc(result)
    return (float(mx), (int(loc[0]), int(loc[1])), (tw, th))


def _clamp_roi(image, roi):
    """Beschneidet ``roi`` auf das Bild. -> ``(x0, y0, sub)`` oder ``(0, 0, image)``."""
    if roi is None:
        return (0, 0, image)
    try:
        ih, iw = image.shape[:2]
        x, y, w, h = (int(roi[0]), int(roi[1]), int(roi[2]), int(roi[3]))
        x0 = min(max(x, 0), max(iw - 1, 0))
        y0 = min(max(y, 0), max(ih - 1, 0))
        x1 = min(max(x + w, x0 + 1), iw)
        y1 = min(max(y + h, y0 + 1), ih)
        sub = image[y0:y1, x0:x1]
        # Ein entartetes Rechteck (ganz ausserhalb, negativ, winzig) ist ein
        # Aufruferfehler -- dann lieber das GANZE Bild durchsuchen als einen
        # 1-Pixel-Streifen: ein verlorener Treffer waere teurer als die Zeit.
        if sub.size == 0 or sub.shape[0] < 8 or sub.shape[1] < 8:
            return (0, 0, image)
        return (x0, y0, sub)
    except Exception:
        return (0, 0, image)


def find(image, template, thresh, base_scale=None, scales=None, roi=None,
         refine=True):
    """Bestes Vorkommen von ``template`` in ``image`` ueber mehrere Massstaebe.

    :param base_scale: zuletzt gefundener Massstab. Trifft er sofort, wird die
        Reihe gar nicht erst durchlaufen (Kosten wie bisher: EIN Match).
    :param refine: Feinraster um den besten Grobtreffer laufen lassen. ``False``
        halbiert die Laufzeit und reicht, wenn nur die GROESSENORDNUNG des
        Massstabs interessiert (z.B. reine Diagnose).
    :param roi: optionales Suchrechteck ``(x, y, w, h)`` im Bild. Spart Zeit --
        eine Massstabs-Reihe ueber ein volles 1700x1360-Bild kostet mehrere
        Sekunden, ueber einen Fensterausschnitt Bruchteile davon. Die
        Rueckgabekoordinaten sind IMMER auf das Gesamtbild bezogen.
    :returns: ``(ok, (x, y) links-oben, ncc, scale)`` -- ``ok`` ist ``ncc >= thresh``.
        Bei fehlendem cv2/Bild/Template ``(False, (0, 0), 0.0, None)``.
    """
    if cv is None or image is None or template is None:
        return _MISS
    try:
        off_x, off_y, image = _clamp_roi(image, roi)
        # 1) Bekannter Massstab zuerst -- der Normalfall nach dem ersten Treffer.
        if base_scale and SCALE_MIN <= base_scale <= SCALE_MAX:
            hit = _match_at(image, template, float(base_scale))
            if hit is not None and hit[0] >= thresh:
                return (True, (hit[1][0] + off_x, hit[1][1] + off_y),
                        hit[0], float(base_scale))

        # 2) Grobraster.
        candidates = scales if scales is not None else COARSE_SCALES
        best = None
        for scale in candidates:
            if not (SCALE_MIN <= scale <= SCALE_MAX):
                continue
            hit = _match_at(image, template, float(scale))
            if hit is None:
                continue
            if best is None or hit[0] > best[0]:
                best = (hit[0], hit[1], float(scale))

        if best is None:
            return _MISS

        # 3) Feinraster um den besten Grobtreffer -- nur wenn der ueberhaupt
        #    in Schwellennaehe liegt (sonst ist Verfeinern verschwendete Zeit).
        if refine and best[0] >= thresh * 0.75:
            for delta in FINE_STEPS:
                scale = round(best[2] + delta, 4)
                if not (SCALE_MIN <= scale <= SCALE_MAX):
                    continue
                hit = _match_at(image, template, scale)
                if hit is not None and hit[0] > best[0]:
                    best = (hit[0], hit[1], scale)

        return (best[0] >= thresh, (best[1][0] + off_x, best[1][1] + off_y),
                best[0], best[2])
    except Exception:
        return _MISS


def find_center(image, template, thresh, base_scale=None, scales=None, roi=None,
                refine=True):
    """Wie :func:`find`, liefert aber die KLICKMITTE des Treffers.

    :returns: ``(ok, (cx, cy), ncc, scale)``. Die Mitte wird aus der bei diesem
        Massstab tatsaechlich verwendeten Vorlagengroesse gebildet -- nicht aus
        der Originalgroesse; sonst liegt der Klick bei groesserer Oberflaeche
        systematisch links oben daneben (bei Faktor 1,25 und einem 45x17-Knopf
        um 6x2 px).
    """
    ok, pos, ncc, scale = find(image, template, thresh, base_scale, scales, roi,
                               refine)
    if scale is None:
        return (False, (0, 0), ncc, None)
    try:
        h, w = template.shape[:2]
        cx = int(pos[0] + int(round(w * scale)) // 2)
        cy = int(pos[1] + int(round(h * scale)) // 2)
    except Exception:
        return (False, (0, 0), ncc, scale)
    return (ok, (cx, cy), ncc, scale)
