# -*- coding: utf-8 -*-
"""Takt-Randomisierung (pacing.py) + ihre Einbindung in den PuzzleBot.

Der Kern ist deterministisch getestet: ``Pacer`` bekommt eine gesetzte
``random.Random`` und eine Fake-Uhr injiziert, es wird also nichts "meistens"
geprueft. Der Rest fixiert die beiden Eigenschaften, die beim Einbau schief
gehen KOENNEN und teuer waeren:

  * Pro Aktion wird GENAU EINMAL gezogen. Wuerde ``runHack`` bei jedem Bild neu
    wuerfeln, waere die effektive Wartezeit das Minimum vieler Ziehungen -- die
    Streuung wuerde den Takt beschleunigen statt ihn zu streuen.
  * Ohne Pacer bleibt alles exakt wie vorher.
"""

import random
import unittest
from unittest import mock

import pacing
import puzzle


def _pacer(seed=1234, **kw):
    kw.setdefault('rng', random.Random(seed))
    return pacing.Pacer(**kw)


class TestJitter(unittest.TestCase):
    def test_stays_within_the_configured_band(self):
        p = _pacer(jitter_pct=35, micro_pause=False)
        for _ in range(500):
            value = p.step_delay(0.10)
            self.assertGreaterEqual(value, 0.065 - 1e-9)
            self.assertLessEqual(value, 0.135 + 1e-9)

    def test_mean_is_the_base_value(self):
        # Der Sinn des Jitters: er kostet im Mittel NICHTS.
        p = _pacer(jitter_pct=35, micro_pause=False)
        values = [p.step_delay(0.10) for _ in range(20000)]
        self.assertAlmostEqual(sum(values) / len(values), 0.10, places=3)

    def test_zero_percent_is_the_old_fixed_tick(self):
        p = _pacer(jitter_pct=0, micro_pause=False)
        self.assertEqual([p.step_delay(0.10) for _ in range(20)], [0.10] * 20)

    def test_values_actually_differ(self):
        p = _pacer(jitter_pct=35, micro_pause=False)
        self.assertGreater(len({p.step_delay(0.10) for _ in range(30)}), 20)


class TestMicroPause(unittest.TestCase):
    def test_fires_inside_the_configured_window(self):
        p = _pacer(jitter_pct=0, micro_every=(15, 40),
                   micro_seconds=(0.4, 2.0))
        long_ones = [i for i in range(1, 201)
                     if p.step_delay(0.10) > 0.10 + 1e-9]
        self.assertTrue(long_ones)
        gaps = [b - a for a, b in zip([0] + long_ones, long_ones)]
        for gap in gaps:
            self.assertGreaterEqual(gap, 15)
            self.assertLessEqual(gap, 40)

    def test_pause_length_is_in_range(self):
        p = _pacer(jitter_pct=0, micro_every=(1, 1), micro_seconds=(0.4, 2.0))
        for _ in range(50):
            extra = p.step_delay(0.10) - 0.10
            self.assertGreaterEqual(extra, 0.4 - 1e-9)
            self.assertLessEqual(extra, 2.0 + 1e-9)

    def test_switched_off_never_adds_anything(self):
        p = _pacer(jitter_pct=0, micro_pause=False)
        self.assertEqual([p.step_delay(0.10) for _ in range(200)], [0.10] * 200)


class TestNoBoardPause(unittest.TestCase):
    """Die Pause zwischen den Brettern ist entfernt (1.6.19) -- und bleibt es.

    Sie kollidierte mit dem Selbststart: nach der Belohnung ist das Brett zu,
    die Brett-Pruefung laeuft aber VOR der Zustandsmaschine, der Bot hielt die
    Pause fuer einen Fehler und stoppte nach drei Oeffnungsversuchen. Ein
    Wiedereinbau muesste die Pruefung mit stilllegen -- diese Tests sind die
    Erinnerung daran.
    """

    def test_pacer_has_no_board_pause_api(self):
        p = _pacer()
        self.assertFalse(hasattr(p, 'board_done'))
        self.assertFalse(hasattr(p, 'board_pause'))

    def test_no_delay_is_ever_long_enough_to_look_like_a_stop(self):
        p = _pacer()
        self.assertLess(max(p.step_delay(0.10) for _ in range(2000)), 3.0)

    def test_config_keys_are_stripped_from_existing_files(self):
        import interface.config as config
        puzzle = config.validate({'puzzle': {'board_pause_min_s': 20,
                                             'board_pause_max_s': 90}})['puzzle']
        self.assertNotIn('board_pause_min_s', puzzle)
        self.assertNotIn('board_pause_max_s', puzzle)


class TestSessionBudget(unittest.TestCase):
    def test_off_by_default(self):
        p = _pacer()
        self.assertEqual(p.session_seconds, 0.0)
        self.assertFalse(p.session_over())

    def test_expires_after_the_drawn_budget(self):
        now = [1000.0]
        p = _pacer(session_minutes=30, session_jitter_pct=0,
                   clock=lambda: now[0])
        self.assertAlmostEqual(p.session_seconds, 1800.0, places=6)
        self.assertFalse(p.session_over())
        now[0] += 1799
        self.assertFalse(p.session_over())
        now[0] += 2
        self.assertTrue(p.session_over())

    def test_budget_is_scattered_between_runs(self):
        seen = {_pacer(seed=s, session_minutes=30,
                       session_jitter_pct=20).session_seconds
                for s in range(20)}
        self.assertGreater(len(seen), 15)
        for value in seen:
            self.assertGreaterEqual(value, 1800.0 * 0.8 - 1e-6)
            self.assertLessEqual(value, 1800.0 * 1.2 + 1e-6)


class TestNeverThrows(unittest.TestCase):
    def test_garbage_ranges_fall_back(self):
        p = pacing.Pacer(micro_every='nonsense', micro_seconds=None,
                         session_minutes='x')
        self.assertEqual(p.session_seconds, 0.0)
        self.assertIsInstance(p.step_delay(0.1), float)

    def test_non_numeric_base_is_returned_untouched(self):
        self.assertEqual(_pacer().step_delay(None), None)

    def test_delay_is_capped(self):
        p = _pacer(jitter_pct=0, micro_seconds=(1e9, 1e9), micro_every=(1, 1))
        self.assertLessEqual(p.step_delay(0.1), pacing.MAX_DELAY_S)


class TestFromConfig(unittest.TestCase):
    def test_everything_off_yields_none(self):
        self.assertIsNone(pacing.from_config({
            'pace_jitter_pct': 0, 'micro_pause': False,
            'session_minutes': 0}))

    def test_defaults_produce_a_pacer(self):
        from interface.config.defaults import DEFAULTS
        p = pacing.from_config(DEFAULTS['puzzle'])
        self.assertIsNotNone(p)
        self.assertGreater(p.jitter, 0)

    def test_missing_config_falls_back_to_the_defaults(self):
        # Kein Abschnitt = kein Grund zu scheitern; es gelten die Vorgaben.
        p = pacing.from_config(None)
        self.assertIsNotNone(p)
        self.assertAlmostEqual(p.jitter,
                               pacing.DEFAULT_JITTER_PCT / 100.0, places=6)


class TestDrawnOncePerAction(unittest.TestCase):
    """Die entscheidende Eigenschaft der Einbindung.

    ``runHack`` prueft pro BILD ``time() - timer_action > delay``. Wuerde der
    Wert dabei jedes Mal neu gezogen, gaebe der erste kleine Wurf die Aktion
    frei -- aus einer Streuung um den Mittelwert wuerde faktisch das Minimum.
    """

    def _bot(self, pacer):
        bot = puzzle.PuzzleBot.__new__(puzzle.PuzzleBot)
        bot.step_delay = 0.10
        bot.timer_action = 100.0
        bot.pacer = pacer
        return bot

    def test_value_is_stable_while_polling(self):
        bot = self._bot(_pacer(jitter_pct=35, micro_pause=False))
        first = bot._current_step_delay()
        for _ in range(50):
            self.assertEqual(bot._current_step_delay(), first)
        self.assertEqual(bot.pacer.actions, 1)

    def test_new_draw_after_an_action(self):
        bot = self._bot(_pacer(jitter_pct=35, micro_pause=False))
        seen = set()
        for tick in range(30):
            bot.timer_action = 100.0 + tick   # eine Aktion ist passiert
            seen.add(bot._current_step_delay())
            bot._current_step_delay()         # weitere Bilder: kein neuer Wurf
        self.assertGreater(len(seen), 20)
        self.assertEqual(bot.pacer.actions, 30)

    def test_without_a_pacer_nothing_changes(self):
        bot = self._bot(None)
        self.assertEqual(bot._current_step_delay(), 0.10)

    def test_a_broken_pacer_falls_back_to_the_base_delay(self):
        bot = self._bot(mock.Mock(step_delay=mock.Mock(
            side_effect=RuntimeError('kaputt'))))
        self.assertEqual(bot._current_step_delay(), 0.10)


if __name__ == '__main__':
    unittest.main()
