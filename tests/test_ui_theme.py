# -*- coding: utf-8 -*-
"""Tests fuer die umschaltbare Farbwelt der Oberflaeche.

``interface/widgets.py`` braucht tkinter und ist in der Testumgebung nicht
importierbar. Geprueft wird deshalb das, was ohne Toolkit pruefbar UND
wichtig ist: dass die Config-Seite stimmt und dass die beiden Paletten
DECKUNGSGLEICH sind -- eine im hellen Thema fehlende Farbe waere zur
Laufzeit ein ImportError beim Programmstart, also ein Totalausfall.
"""

import os
import re
import unittest

from interface import config

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_WIDGETS = os.path.join(_ROOT, 'interface', 'widgets.py')


def _palettes():
    """Liest die beiden Paletten-Dicts aus der Quelle (ohne tkinter-Import)."""
    src = open(_WIDGETS, encoding='utf-8').read()
    block = src[src.index('_DUNKEL = {'):src.index('def _selected_palette')]
    ns = {}
    exec(block, ns)  # noqa: S102 - reine Literale aus der eigenen Quelle
    return ns['_DUNKEL'], ns['_HELL'], src


class TestThemeSetting(unittest.TestCase):
    def test_default_is_light(self):
        self.assertEqual(config.validate(config.DEFAULTS)['ui']['theme'], 'hell')

    def test_dark_is_kept(self):
        self.assertEqual(
            config.validate({'ui': {'theme': 'dunkel'}})['ui']['theme'], 'dunkel')

    def test_unknown_falls_back(self):
        for junk in ('blau', '', None, 42):
            self.assertEqual(
                config.validate({'ui': {'theme': junk}})['ui']['theme'], 'hell')

    def test_missing_block_is_filled(self):
        self.assertEqual(config.validate({})['ui']['theme'], 'hell')

    def test_roundtrip_keeps_choice(self):
        cfg = config.validate({'ui': {'theme': 'dunkel'}})
        self.assertEqual(config.validate(cfg)['ui']['theme'], 'dunkel')


class TestPalettesAreInterchangeable(unittest.TestCase):
    """Beide Paletten MUESSEN dieselben Schluessel tragen -- sonst stirbt die
    App beim Start mit einem KeyError, je nach Einstellung."""

    def test_same_keys(self):
        dark, light, _src = _palettes()
        self.assertEqual(sorted(dark), sorted(light))

    def test_every_constant_is_backed(self):
        # Jede aus der Palette gespeiste Konstante muss in BEIDEN Dicts stehen.
        dark, light, src = _palettes()
        used = set(re.findall(r'^[A-Z_]+ = _P\[[\'"]([A-Z_]+)[\'"]\]', src,
                              re.M))
        self.assertTrue(used, 'keine Konstanten gefunden -- Test veraltet?')
        for key in used:
            self.assertIn(key, dark, key)
            self.assertIn(key, light, key)

    def test_colours_are_hex_or_none(self):
        dark, light, _src = _palettes()
        for name, pal in (('dunkel', dark), ('hell', light)):
            for key, val in pal.items():
                if key == 'MODE' or val is None:
                    continue
                self.assertRegex(val, r'^#[0-9a-f]{6}$', '%s.%s' % (name, key))

    def test_appearance_mode_matches_the_palette(self):
        dark, light, _src = _palettes()
        self.assertEqual(dark['MODE'], 'dark')
        self.assertEqual(light['MODE'], 'light')

    def test_only_the_light_theme_draws_a_card_border(self):
        # Im Dunklen heben sich Karten durch Helligkeit ab; im Hellen (Papier
        # auf Papier) uebernimmt das eine Haarlinie.
        dark, light, _src = _palettes()
        self.assertIsNone(dark['CARD_BORDER'])
        self.assertIsNotNone(light['CARD_BORDER'])


class TestLightThemeContrast(unittest.TestCase):
    """Die Paarungen, an denen ein helles Thema typischerweise scheitert."""

    @staticmethod
    def _ratio(fg, bg):
        def lum(h):
            h = h.lstrip('#')
            ch = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
            ch = [c / 12.92 if c <= .03928 else ((c + .055) / 1.055) ** 2.4
                  for c in ch]
            return .2126 * ch[0] + .7152 * ch[1] + .0722 * ch[2]
        a, b = sorted((lum(fg), lum(bg)), reverse=True)
        return (a + .05) / (b + .05)

    def test_text_pairings_are_readable(self):
        _dark, p, _src = _palettes()
        pairs = [('TEXT', 'PANEL', 4.5), ('TEXT', 'BG', 4.5),
                 ('ACCENT', 'PANEL', 4.5), ('TEXT_MUTED', 'PANEL', 4.5),
                 ('TEXT_FAINT', 'PANEL', 4.5), ('INK', 'ACCENT', 4.5),
                 ('TEXT_MUTED', 'PANEL_LIGHT', 4.5),
                 ('ACCENT_BRIGHT', 'PANEL_LIGHT', 4.5),
                 ('LIVE_GREEN', 'PANEL_LIGHT', 4.5),
                 ('ACCENT_BRIGHT', 'ACCENT_SOFT', 4.5)]
        for fg, bg, need in pairs:
            got = self._ratio(p[fg], p[bg])
            self.assertGreaterEqual(round(got, 2), need,
                                    '%s auf %s = %.2f:1' % (fg, bg, got))

    def test_surfaces_are_distinguishable(self):
        # Karte, Grund und Eingabeflaeche duerfen nicht ineinander verschwimmen
        # -- genau das war im ersten Entwurf der Fehler.
        _dark, p, _src = _palettes()
        for a, b in (('PANEL', 'BG'), ('PANEL_LIGHT', 'BG'),
                     ('PANEL_LIGHT', 'PANEL')):
            got = self._ratio(p[a], p[b])
            self.assertGreater(got, 1.06, '%s vs %s = %.3f' % (a, b, got))


if __name__ == '__main__':
    unittest.main()
