# -*- coding: utf-8 -*-
"""Tests fuer die menschlichere Mausbewegung (human_mouse.py).

Geprueft wird, was der Nutzer zugesagt bekommen hat: eine BAHN statt eines
Sprungs, ein Weg, der sich NIE wiederholt, ein Ziel, das nicht immer derselbe
Pixel ist -- und dass all das nie den Bot anhaelt, wenn etwas davon nicht geht.
"""

import math
import random
import unittest
from unittest import mock

import human_mouse


class FakeInput:
    """Minimaler pydirectinput-Ersatz: zeichnet auf, was gefordert wurde."""

    PAUSE = 0.05

    def __init__(self, start=(0, 0), with_position=True):
        self.moves = []
        self.clicks = []
        self.pauses = []
        self._pos = start
        if not with_position:
            self.position = None       # Attribut da, aber nicht aufrufbar

    def __setattr__(self, name, value):
        if name == 'PAUSE':
            self.__dict__.setdefault('pauses', []).append(value)
        object.__setattr__(self, name, value)

    def position(self):
        return self._pos

    def moveTo(self, x, y):
        self.moves.append((x, y))
        self._pos = (x, y)

    def click(self, x=None, y=None, button='left'):
        self.clicks.append((x, y, button))


def _fast():
    """Schlaeft im Test nicht wirklich."""
    return mock.patch.object(human_mouse.time, 'sleep', lambda *_a: None)


class TestPathNotATeleport(unittest.TestCase):
    def test_many_intermediate_points(self):
        inp = FakeInput((10, 10))
        with _fast():
            human_mouse.move(inp, 400, 300, jitter_px=0, rng=random.Random(1))
        self.assertGreater(len(inp.moves), 4, 'Bahn statt Sprung erwartet')

    def test_lands_exactly_on_target_without_jitter(self):
        inp = FakeInput((10, 10))
        with _fast():
            end = human_mouse.move(inp, 400, 300, jitter_px=0,
                                   rng=random.Random(2))
        self.assertEqual(end, (400, 300))
        self.assertEqual(inp.moves[-1], (400, 300))

    def test_path_leaves_the_straight_line(self):
        # Ein Bogen -- kein Punkt-auf-Linie-Marsch.
        inp = FakeInput((0, 0))
        with _fast():
            human_mouse.move(inp, 300, 0, jitter_px=0, rng=random.Random(3))
        ys = [y for _x, y in inp.moves]
        self.assertGreater(max(abs(y) for y in ys), 2,
                           'Bahn sollte seitlich ausweichen')

    def test_points_are_capped(self):
        # Die Bahn hat jetzt Teilbewegungen und eine Abtastrate -- gedeckelt
        # wird die SUMME der Stuetzpunkte, nicht mehr eine Schrittzahl.
        inp = FakeInput((0, 0))
        with _fast():
            human_mouse.move(inp, 4000, 3000, jitter_px=0,
                             rng=random.Random(4))
        self.assertLessEqual(len(inp.moves), human_mouse.MAX_POINTS)

    def test_a_tiny_hop_is_not_a_path(self):
        # Unter drei Pixeln faehrt keine Hand eine Bahn.
        inp = FakeInput((100, 100))
        with _fast():
            human_mouse.move(inp, 101, 101, jitter_px=0,
                             rng=random.Random(4))
        self.assertEqual(inp.moves, [(101, 101)])

    def test_already_on_target_sends_nothing(self):
        # Ein ``moveTo`` auf denselben Pixel ist ein Ereignis ohne Bewegung.
        inp = FakeInput((100, 100))
        with _fast():
            end = human_mouse.move(inp, 100, 100, jitter_px=0,
                                   rng=random.Random(4))
        self.assertEqual(end, (100, 100))
        self.assertEqual(inp.moves, [])


class TestNeverTheSameWayTwice(unittest.TestCase):
    def test_two_moves_between_same_points_differ(self):
        paths = []
        for seed in (11, 12, 13):
            inp = FakeInput((50, 50))
            with _fast():
                human_mouse.move(inp, 500, 400, jitter_px=0,
                                 rng=random.Random(seed))
            paths.append(tuple(inp.moves))
        self.assertEqual(len(set(paths)), 3, 'Wege muessen sich unterscheiden')

    def test_endpoints_scatter_around_the_target(self):
        seen = set()
        for seed in range(40):
            seen.add(human_mouse.scatter_target(
                100, 100, radius=3, rng=random.Random(seed)))
        self.assertGreater(len(seen), 5, 'Zielpunkt darf nicht konstant sein')

    def test_scatter_stays_within_the_radius(self):
        for seed in range(200):
            x, y = human_mouse.scatter_target(100, 100, radius=3,
                                              rng=random.Random(seed))
            self.assertLessEqual(abs(x - 100), 3)
            self.assertLessEqual(abs(y - 100), 3)

    def test_scatter_off_is_exact(self):
        # Fuer das Farb-Sample MUSS exakt getroffen werden.
        for radius in (0, None, -1):
            self.assertEqual(
                human_mouse.scatter_target(100, 100, radius=radius), (100, 100))


class TestPauseHandling(unittest.TestCase):
    def test_pause_is_zeroed_during_the_path_and_restored(self):
        inp = FakeInput((0, 0))
        inp.PAUSE = 0.05
        with _fast():
            human_mouse.move(inp, 300, 200, jitter_px=0, rng=random.Random(5))
        self.assertIn(0, inp.pauses, 'PAUSE muss fuer die Bahn aus sein')
        self.assertEqual(inp.PAUSE, 0.05, 'PAUSE muss restauriert werden')

    def test_pause_restored_even_when_moving_fails(self):
        inp = FakeInput((0, 0))
        inp.PAUSE = 0.05
        calls = {'n': 0}

        def boom(x, y):
            calls['n'] += 1
            if calls['n'] > 1:
                raise RuntimeError('Treiber weg')
            inp.moves.append((x, y))

        inp.moveTo = boom
        with _fast():
            human_mouse.move(inp, 300, 200, jitter_px=0, rng=random.Random(6))
        self.assertEqual(inp.PAUSE, 0.05)


class TestFallbacks(unittest.TestCase):
    def test_without_position_it_is_a_single_direct_move(self):
        inp = FakeInput((0, 0), with_position=False)
        with _fast():
            end = human_mouse.move(inp, 250, 120, jitter_px=0,
                                   rng=random.Random(7))
        self.assertEqual(inp.moves, [(250, 120)])
        self.assertEqual(end, (250, 120))

    def test_broken_position_falls_back_instead_of_raising(self):
        inp = FakeInput((0, 0))
        inp.position = lambda: (_ for _ in ()).throw(RuntimeError('kaputt'))
        with _fast():
            end = human_mouse.move(inp, 60, 60, jitter_px=0,
                                   rng=random.Random(8))
        self.assertEqual(end, (60, 60))
        self.assertEqual(inp.moves[-1], (60, 60))

    def test_move_never_raises(self):
        class Dead:
            PAUSE = 0.05

            def moveTo(self, x, y):
                raise RuntimeError('nichts geht')

        human_mouse.move(Dead(), 10, 10, jitter_px=0, rng=random.Random(9))


class TestClick(unittest.TestCase):
    def test_clicks_at_the_current_position_not_by_coordinates(self):
        # Ein click(x=, y=) wuerde den Cursor erneut hart setzen -- genau der
        # Sprung, den die Bahn vermeiden soll.
        inp = FakeInput((0, 0))
        with _fast():
            human_mouse.click(inp, 200, 150, jitter_px=0, rng=random.Random(10))
        self.assertEqual(inp.clicks, [(None, None, 'left')])
        self.assertEqual(inp.moves[-1], (200, 150))

    def test_button_is_passed_through(self):
        inp = FakeInput((0, 0))
        with _fast():
            human_mouse.click(inp, 40, 40, button='right', jitter_px=0,
                              rng=random.Random(11))
        self.assertEqual(inp.clicks[-1][2], 'right')

    def test_falls_back_to_coordinate_click(self):
        inp = FakeInput((0, 0))
        seen = []

        def picky(x=None, y=None, button='left'):
            if x is None:
                raise TypeError('dieser Treiber will Koordinaten')
            seen.append((x, y, button))

        inp.click = picky
        with _fast():
            human_mouse.click(inp, 77, 88, jitter_px=0, rng=random.Random(12))
        self.assertEqual(seen, [(77, 88, 'left')])


if __name__ == '__main__':
    unittest.main()


# =====================================================================
# Neu in 1.6.20: das eigentliche Bewegungsmodell
# =====================================================================

class TestFittsLaw(unittest.TestCase):
    """Die Dauer muss dem Weg/Ziel-Verhaeltnis folgen, nicht dem Weg allein.

    Das ist der Kern: ein Bot, der auf einen 17-px-Knopf genauso schnell
    faehrt wie auf eine 60-px-Flaeche, bewegt sich nicht wie eine Hand --
    egal wie huebsch seine Kurve ist.
    """

    def setUp(self):
        self.clock = _Clock()
        self.patch = mock.patch.multiple(human_mouse.time,
                                         sleep=self.clock.sleep,
                                         perf_counter=self.clock.now)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def _mt(self, dist, radius, seeds=60, profile='human'):
        human_mouse.configure(profile, seed=4242)
        out = []
        for i in range(seeds):
            inp = FakeInput((0, 0))
            self.clock.t = 0.0
            human_mouse.move(inp, dist, 0, jitter_px=0, rng=random.Random(i),
                             target_radius=radius)
            out.append(self.clock.t)
        return sum(out) / len(out)

    def test_further_takes_longer(self):
        self.assertLess(self._mt(40, 12), self._mt(600, 12))

    def test_smaller_target_takes_longer(self):
        # Gleicher Weg, kleineres Ziel -> vorsichtiger, also laenger.
        self.assertLess(self._mt(400, 40), self._mt(400, 6))

    def test_duration_is_in_a_human_range(self):
        # 300 px auf ein 32-px-Ziel: Menschen brauchen dafuer grob 0,3-0,7 s.
        mt = self._mt(300, 16)
        self.assertGreater(mt, 0.20)
        self.assertLess(mt, 0.95)

    def test_fast_profile_is_the_old_speed(self):
        self.assertLess(self._mt(300, 16, profile='fast'), 0.15)

    def test_cap_limits_the_move(self):
        # Der Deckel ist WEICH: er begrenzt die geplante Dauer, nicht die
        # gewuerfelten Teilpausen und die Ruhe zwischen zwei Teilbewegungen.
        # Ein harter Schnitt waere auch falsch -- er erzeugt einen Klumpen von
        # Bewegungen exakt auf dem Grenzwert, und ein Klumpen ist wieder ein
        # Muster. Geprueft wird deshalb die VERTEILUNG.
        human_mouse.configure('human', seed=4242)
        cap = 0.20
        times = []
        for i in range(120):
            inp = FakeInput((0, 0))
            self.clock.t = 0.0
            human_mouse.move(inp, 400, 0, jitter_px=0, rng=random.Random(i),
                             target_radius=12, max_duration=cap)
            times.append(self.clock.t)
        self.assertLess(sum(times) / len(times), cap)
        self.assertLess(max(times), cap * 1.6)
        # Gegenprobe: OHNE Deckel waere dieselbe Bewegung deutlich langsamer.
        self.assertGreater(self._mt(400, 12), sum(times) / len(times) * 1.5)


class _Clock:
    """Uhr, die nur durch ``sleep`` vorgeht -- macht Dauern messbar."""

    def __init__(self):
        self.t = 0.0

    def sleep(self, s):
        self.t += max(0.0, s)

    def now(self):
        return self.t


class TestSubmovements(unittest.TestCase):
    """Anlauf + Korrekturen: die Stufen, die eine Bezierkurve nicht hat."""

    def test_speed_is_not_monotonic(self):
        # Eine Hand beschleunigt, bremst ab, korrigiert kurz nach. Die
        # Schrittweiten muessen darum ein Maximum in der Mitte haben und zum
        # Ziel hin klein werden.
        human_mouse.configure('human', seed=11)
        inp = FakeInput((0, 0))
        with _fast():
            human_mouse.move(inp, 500, 0, jitter_px=0, rng=random.Random(3),
                             target_radius=16)
        steps = [abs(b[0] - a[0]) for a, b in zip(inp.moves, inp.moves[1:])]
        self.assertGreater(len(steps), 8)
        peak = steps.index(max(steps))
        self.assertGreater(peak, 0)
        self.assertLess(peak, len(steps) - 1)
        self.assertLess(steps[-1], max(steps))

    def test_path_is_never_the_same_twice(self):
        human_mouse.configure('human', seed=11)
        seen = set()
        for i in range(12):
            inp = FakeInput((50, 50))
            with _fast():
                human_mouse.move(inp, 500, 400, jitter_px=0,
                                 rng=random.Random(i), target_radius=16)
            seen.add(tuple(inp.moves))
        self.assertEqual(len(seen), 12)


class TestAiming(unittest.TestCase):
    """Die gewollte Fehlerquote -- ausgerechnet, nicht geraten."""

    def test_sigma_matches_the_rayleigh_formula(self):
        # sigma = R / sqrt(-2 ln(1-p)); bei p=0,95 ist der Nenner 2,4477.
        self.assertAlmostEqual(human_mouse.sigma_for_hit_rate(12, 0.95),
                               12 / 2.44774683, places=4)

    def test_hit_rate_is_actually_met(self):
        human_mouse.configure('human', seed=2)   # precision ~1.0
        R, want, n = 12, 0.95, 20000
        hits = 0
        for i in range(n):
            x, y = human_mouse.aim_point(500, 500, R, want,
                                         rng=random.Random(i * 7 + 1))
            if math.hypot(x - 500, y - 500) <= R:
                hits += 1
        self.assertAlmostEqual(hits / n, want, delta=0.03)

    def test_misses_are_near_misses_not_wild(self):
        # Ein Fehlklick muss wie eine verrissene Hand aussehen, nicht wie ein
        # Klick irgendwohin -- sonst laeuft die Figur ins Wasser.
        human_mouse.configure('human', seed=2)
        worst = max(
            math.hypot(*[a - 500 for a in
                         human_mouse.aim_point(500, 500, 12, 0.95,
                                               rng=random.Random(i))])
            for i in range(5000))
        self.assertLess(worst, 30)

    def test_rate_one_is_exact(self):
        for i in range(50):
            self.assertEqual(
                human_mouse.aim_point(300, 200, 12, 1.0,
                                      rng=random.Random(i)), (300, 200))

    def test_never_raises_on_garbage(self):
        self.assertEqual(human_mouse.aim_point(5, 5, None, None), (5, 5))
        self.assertEqual(human_mouse.aim_point(5, 5, 'x', 'y'), (5, 5))
        self.assertEqual(human_mouse.sigma_for_hit_rate(-1, 0.9), 0.0)


class TestHoldAndDwell(unittest.TestCase):
    """Ein Klick von 0 ms Dauer ist keine Hand."""

    class _HoldInput(FakeInput):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            self.events = []

        def mouseDown(self, button='left'):
            self.events.append(('down', button))

        def mouseUp(self, button='left'):
            self.events.append(('up', button))

    def test_click_is_held_when_the_driver_can(self):
        human_mouse.configure('human', seed=5)
        inp = self._HoldInput((0, 0))
        with _fast():
            human_mouse.click(inp, 200, 150, jitter_px=0,
                              rng=random.Random(1))
        self.assertEqual(inp.events, [('down', 'left'), ('up', 'left')])
        self.assertEqual(inp.clicks, [])

    def test_button_is_always_released(self):
        human_mouse.configure('human', seed=5)
        inp = self._HoldInput((0, 0))
        inp.mouseUp = mock.Mock()
        with _fast(), mock.patch.object(human_mouse.time, 'sleep',
                                        side_effect=RuntimeError('weg')):
            try:
                human_mouse.click(inp, 200, 150, jitter_px=0,
                                  rng=random.Random(1))
            except Exception:
                self.fail('click darf nie werfen')
        # Auch wenn mitten im Halten etwas schiefgeht: die Taste MUSS hoch.
        self.assertTrue(inp.mouseUp.called)

    def test_hold_off_is_the_classic_click(self):
        human_mouse.configure('human', seed=5)
        inp = self._HoldInput((0, 0))
        with _fast():
            human_mouse.click(inp, 200, 150, jitter_px=0, hold=False,
                              rng=random.Random(1))
        self.assertEqual(inp.events, [])
        self.assertEqual(inp.clicks, [(None, None, 'left')])

    def test_driver_without_hold_falls_back(self):
        human_mouse.configure('human', seed=5)
        inp = FakeInput((0, 0))       # kennt kein mouseDown/mouseUp
        with _fast():
            human_mouse.click(inp, 200, 150, jitter_px=0,
                              rng=random.Random(1))
        self.assertEqual(inp.clicks, [(None, None, 'left')])


class TestIdleDrift(unittest.TestCase):
    """Ruhe ist nicht Stillstand."""

    def test_drifts_a_few_pixels(self):
        human_mouse.configure('human', seed=3)
        inp = FakeInput((400, 300))
        with _fast():
            moved = human_mouse.idle_drift(inp, rng=random.Random(1))
        self.assertTrue(moved)
        self.assertTrue(inp.moves)
        end = inp.moves[-1]
        self.assertLessEqual(math.hypot(end[0] - 400, end[1] - 300), 4)

    def test_no_drift_without_a_known_position(self):
        inp = FakeInput((0, 0), with_position=False)
        with _fast():
            self.assertFalse(human_mouse.idle_drift(inp))
        self.assertEqual(inp.moves, [])

    def test_never_raises(self):
        class Dead:
            PAUSE = 0.05

            def position(self):
                return (10, 10)

            def moveTo(self, x, y):
                raise RuntimeError('nichts geht')

        self.assertFalse(human_mouse.idle_drift(Dead()) is None)


class TestHandIsStableWithinASession(unittest.TestCase):
    """Eine Handschrift, kein Wuerfelbecher.

    Zwei Sitzungen duerfen sich unterscheiden -- INNERHALB einer Sitzung muss
    die Hand aber dieselbe bleiben. Sonst ist die Verteilung ueber Stunden
    wieder perfekt stationaer, und genau das ist maschinell erkennbar.
    """

    def test_two_sessions_differ(self):
        a = human_mouse.Hand('human', seed=1)
        b = human_mouse.Hand('human', seed=2)
        self.assertNotEqual((a.fitts_b, a.tremor_px, a.precision),
                            (b.fitts_b, b.tremor_px, b.precision))

    def test_traits_do_not_change_between_moves(self):
        hand = human_mouse.Hand('human', seed=9)
        before = (hand.fitts_a, hand.fitts_b, hand.curve, hand.precision)
        with _fast():
            for i in range(30):
                human_mouse.move(FakeInput((0, 0)), 300, 200, jitter_px=0,
                                 rng=random.Random(i), hand_=hand)
        self.assertEqual(before, (hand.fitts_a, hand.fitts_b, hand.curve,
                                  hand.precision))

    def test_tempo_drifts_over_time(self):
        hand = human_mouse.Hand('human', seed=9)
        start = hand._tempo_now
        for _ in range(400):
            hand.movement_time(300, 32)
        self.assertNotEqual(start, hand._tempo_now)
        self.assertGreaterEqual(hand._tempo_now, 0.80)
        self.assertLessEqual(hand._tempo_now, 1.35)

    def test_unknown_profile_falls_back(self):
        self.assertEqual(human_mouse.Hand('quatsch').profile, 'human')

    def test_jump_profile_is_a_single_move(self):
        hand = human_mouse.Hand('jump')
        inp = FakeInput((0, 0))
        with _fast():
            human_mouse.move(inp, 400, 300, jitter_px=0, hand_=hand)
        self.assertEqual(inp.moves, [(400, 300)])
