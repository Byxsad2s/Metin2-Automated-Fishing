# -*- coding: utf-8 -*-
"""Tests fuer die massstab-tolerante Vorlagensuche (scale_match.py).

HINTERGRUND (realer Fall, nachgemessen): es gibt Clients, die ihre Oberflaeche
GROESSER zeichnen -- Inventar-Slots 40 px statt 32, Puzzle-Zellen 40 px statt 32,
der ``Ja``-Knopf 56 px breit statt 45. Fuer die feste Single-Scale-Suche ist das
toedlich: im Log eines solchen Clients liegt JEDER Wert zwischen 0,32 und 0,52,
also unter jeder Schwelle -- nichts wird gefunden, obwohl alles sichtbar ist.

Die Tests bauen genau diesen Fall nach, indem sie die echte 800x600-Fixture
skalieren: erst wird gezeigt, dass die alte Suche daran scheitert (sonst wuerde
der Test nichts beweisen), dann dass die neue sie findet -- an der richtigen
Stelle und mit dem richtigen Massstab.
"""

import os
import unittest

import numpy as np

import scale_match

try:
    import cv2
except Exception:  # pragma: no cover - ohne cv2 werden die Tests uebersprungen
    cv2 = None

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
FIXTURE = os.path.join(_HERE, 'fixtures', 'seher_flow_confirm.png')
JA_TPL = os.path.join(_ROOT, 'seher', 'templates', 'flow_ja_btn.png')


def _load():
    return cv2.imread(FIXTURE), cv2.imread(JA_TPL)


def _scaled(img, factor):
    return cv2.resize(img, None, fx=factor, fy=factor,
                      interpolation=cv2.INTER_CUBIC)


@unittest.skipIf(cv2 is None, 'cv2 fehlt')
class TestReferenceClientUnchanged(unittest.TestCase):
    """Auf einem Client mit Referenz-Oberflaeche darf sich NICHTS aendern."""

    def test_finds_at_scale_one_with_perfect_score(self):
        img, tpl = _load()
        ok, center, ncc, scale = scale_match.find_center(img, tpl, 0.82)
        self.assertTrue(ok)
        self.assertEqual(scale, 1.0)
        self.assertGreater(ncc, 0.99)

    def test_center_matches_classic_single_scale_center(self):
        img, tpl = _load()
        res = cv2.matchTemplate(img, tpl, cv2.TM_CCOEFF_NORMED)
        _mn, _mx, _ml, loc = cv2.minMaxLoc(res)
        h, w = tpl.shape[:2]
        classic = (loc[0] + w // 2, loc[1] + h // 2)
        _ok, center, _ncc, _s = scale_match.find_center(img, tpl, 0.82)
        self.assertEqual(center, classic)


@unittest.skipIf(cv2 is None, 'cv2 fehlt')
class TestEnlargedClient(unittest.TestCase):
    """Der reale Fehlerfall: Oberflaeche um 25 % groesser gezeichnet."""

    FACTOR = 1.25

    def setUp(self):
        img, self.tpl = _load()
        self.big = _scaled(img, self.FACTOR)

    def test_classic_single_scale_would_fail(self):
        # Beweist, dass der Test ueberhaupt etwas beweist: ohne Massstabs-Suche
        # liegt der beste Wert deutlich unter der Schwelle.
        res = cv2.matchTemplate(self.big, self.tpl, cv2.TM_CCOEFF_NORMED)
        self.assertLess(float(res.max()), 0.82)

    def test_scaled_search_finds_it(self):
        ok, _center, ncc, scale = scale_match.find_center(self.big, self.tpl, 0.82)
        self.assertTrue(ok)
        self.assertGreater(ncc, 0.82)
        # Der Massstab ist ein Naeherungswert (die NCC-Kurve ist flach);
        # verbindlich ist die Klickmitte -- die prueft der naechste Test.
        self.assertAlmostEqual(scale, self.FACTOR, delta=0.10)

    def test_center_lands_on_the_real_button(self):
        # Referenz-Klickmitte im 800x600-Bild, hochskaliert -- der Treffer im
        # grossen Bild muss dort liegen (wenige Pixel Toleranz durch Rundung).
        img, tpl = _load()
        _ok, ref_center, _n, _s = scale_match.find_center(img, tpl, 0.82)
        expected = (ref_center[0] * self.FACTOR, ref_center[1] * self.FACTOR)
        _ok2, center, _n2, _s2 = scale_match.find_center(self.big, tpl, 0.82)
        self.assertLess(abs(center[0] - expected[0]), 6)
        self.assertLess(abs(center[1] - expected[1]), 6)

    def test_cached_scale_short_circuits_and_agrees(self):
        _ok, center, _n, scale = scale_match.find_center(self.big, self.tpl, 0.82)
        ok2, center2, _n2, scale2 = scale_match.find_center(
            self.big, self.tpl, 0.82, base_scale=scale)
        self.assertTrue(ok2)
        self.assertEqual(center2, center)
        self.assertEqual(scale2, scale)

    def test_roi_restriction_gives_same_hit(self):
        _ok, center, _n, _s = scale_match.find_center(self.big, self.tpl, 0.82)
        roi = (center[0] - 120, center[1] - 90, 240, 180)
        ok2, center2, _n2, _s2 = scale_match.find_center(
            self.big, self.tpl, 0.82, roi=roi)
        self.assertTrue(ok2)
        self.assertLess(abs(center2[0] - center[0]), 3)
        self.assertLess(abs(center2[1] - center[1]), 3)


@unittest.skipIf(cv2 is None, 'cv2 fehlt')
class TestShrunkClient(unittest.TestCase):
    """Auch eine KLEINER gezeichnete Oberflaeche wird gefunden."""

    def test_finds_at_0_85(self):
        img, tpl = _load()
        small = _scaled(img, 0.85)
        ok, _center, _ncc, scale = scale_match.find_center(small, tpl, 0.82)
        self.assertTrue(ok)
        self.assertAlmostEqual(scale, 0.85, delta=0.06)


class TestNeverRaises(unittest.TestCase):
    """Jeder Fehlerpfad liefert einen sauberen Miss -- nie eine Ausnahme."""

    def test_none_inputs(self):
        self.assertEqual(scale_match.find(None, None, 0.8),
                         (False, (0, 0), 0.0, None))
        self.assertEqual(scale_match.find_center(None, None, 0.8),
                         (False, (0, 0), 0.0, None))

    @unittest.skipIf(cv2 is None, 'cv2 fehlt')
    def test_template_larger_than_image(self):
        img = np.zeros((10, 10, 3), np.uint8)
        tpl = np.zeros((40, 40, 3), np.uint8)
        ok, _c, _n, _s = scale_match.find(img, tpl, 0.8)
        self.assertFalse(ok)

    @unittest.skipIf(cv2 is None, 'cv2 fehlt')
    def test_roi_outside_image_falls_back_to_full_image(self):
        img, tpl = _load()
        ok, _c, _n, _s = scale_match.find_center(
            img, tpl, 0.82, roi=(5000, 5000, 100, 100))
        self.assertTrue(ok)

    @unittest.skipIf(cv2 is None, 'cv2 fehlt')
    def test_absurd_base_scale_is_ignored_not_used(self):
        img, tpl = _load()
        ok, _c, _n, scale = scale_match.find_center(img, tpl, 0.82, base_scale=99.0)
        self.assertTrue(ok)
        self.assertEqual(scale, 1.0)


if __name__ == '__main__':
    unittest.main()
