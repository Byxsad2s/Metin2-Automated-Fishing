# -*- coding: utf-8 -*-
"""Menschliche Maus im ANGEL-Bot (v1.6.20).

WAS HIER AUF DEM SPIEL STEHT
----------------------------
Bis 1.6.19 kannte das Angeln ueberhaupt keine Mausbewegung: jeder Fischklick
war ein absoluter Setz-Klick, der Cursor stand im naechsten Bild auf dem Fisch,
ohne je dazwischen gewesen zu sein -- und traf ihn auf den Pixel genau, stunden-
lang, ausnahmslos. Zwei Muster, die kein Mensch erzeugt.

Geprueft wird deshalb genau vier Dinge:

1. **Aus = unveraendert.** Ohne eingeschaltete Bahn muss der Klick byte-gleich
   zu 1.6.19 rausgehen. Das ist die Rueckfallebene, auf der alle bestehenden
   Angel-Tests stehen.
2. **An = gefahren, nicht gesetzt.** Es gibt Zwischenpunkte, und der Klick
   landet dort, wo hingefahren wurde.
3. **Die Reihenfolge.** Erst fahren, DANN der Uhr-Re-Check, dann klicken. Laege
   der Re-Check vor der Bahn, waere sein Frame beim Klick 0,2 s alt -- genau
   das Fenster, gegen das er gebaut wurde (Welt-Klick, Char laeuft ins Wasser).
4. **Die Trefferquote.** ``FISH_HIT_RATE`` muss sich tatsaechlich einstellen
   lassen, die Echo-Sperre darf durch die Streuung NICHT kaputtgehen, und
   1,0 muss exakt treffen.
"""

import math
import random
import unittest
from unittest import mock

import numpy as np

import fishingbot
import human_mouse


def _bare_bot():
    """FishingBot OHNE __init__ (kein Capture/Needle-Work)."""
    bot = fishingbot.FishingBot.__new__(fishingbot.FishingBot)
    bot._last_click_pos = None
    bot._last_click_time = 0.0
    bot._click_stats = {}
    bot._last_detect_info = None
    return bot


class FakePdi:
    """pydirectinput-Ersatz mit Position, Bewegung und Halte-Klick."""

    PAUSE = 0.1
    FAILSAFE = False

    def __init__(self, start=(0, 0)):
        self.moves = []
        self.clicks = []
        self.events = []
        self._pos = start

    def position(self):
        return self._pos

    def moveTo(self, x, y):
        self.moves.append((int(x), int(y)))
        self._pos = (int(x), int(y))

    def click(self, x=None, y=None, button='left'):
        if x is not None and y is not None:
            self._pos = (int(x), int(y))
        self.clicks.append((x, y, button))

    def mouseDown(self, button='left'):
        self.events.append(('down', button))

    def mouseUp(self, button='left'):
        self.events.append(('up', button))

    def keyDown(self, key):
        self.events.append(('kdown', key))

    def keyUp(self, key):
        self.events.append(('kup', key))


def _fast():
    return mock.patch.object(human_mouse.time, 'sleep', lambda *_a: None)


class _Env:
    """Setzt den Angel-Prozess auf eine frische Hand + frisches Backend."""

    def __init__(self, enabled=True, hold=True, drift=True, seed=1234,
                 profile='human'):
        self.pdi = FakePdi()
        self._patches = [
            mock.patch.object(fishingbot, 'pydirectinput', self.pdi),
            mock.patch.object(fishingbot, '_input',
                              fishingbot._DirectBackend()),
            mock.patch.object(fishingbot, 'click_tracker', None),
            _fast(),
        ]
        self.enabled = enabled
        self.hold = hold
        self.drift = drift
        self.seed = seed
        self.profile = profile

    def __enter__(self):
        for p in self._patches:
            p.start()
        fishingbot.set_human_mouse(enabled=self.enabled, profile=self.profile,
                                   hold=self.hold, drift=self.drift,
                                   move_cap=0.18, seed=self.seed)
        return self

    def __exit__(self, *exc):
        fishingbot.set_human_mouse(enabled=False)
        for p in reversed(self._patches):
            p.stop()
        return False


# =====================================================================
# 1. Aus = unveraendert
# =====================================================================

class TestSwitchedOffIsTheOldBehaviour(unittest.TestCase):

    def test_module_default_is_off(self):
        self.assertFalse(fishingbot._HUMAN['enabled'])

    def test_click_is_a_single_absolute_click(self):
        with _Env(enabled=False) as env:
            fishingbot._input.click(400, 300, tag='minigame')
        self.assertEqual(env.pdi.moves, [])
        self.assertEqual(env.pdi.clicks, [(400, 300, 'left')])
        self.assertEqual(env.pdi.events, [])

    def test_right_click_form_is_unchanged(self):
        with _Env(enabled=False) as env:
            fishingbot._input.click(10, 20, button='right', tag='focus')
        self.assertEqual(env.pdi.clicks, [(10, 20, 'right')])

    def test_no_aiming_without_movement(self):
        # Ein GESTREUTER TELEPORT waere das Schlechteste aus beiden Welten:
        # er kostet Faenge, ohne die Bewegung menschlicher zu machen.
        with _Env(enabled=False):
            bot = _bare_bot()
            bot.FISH_HIT_RATE = 0.5
            bot.FISH_TARGET_RADIUS_PX = 12
            for _ in range(30):
                self.assertEqual(bot._aim_fish(500, 400), (500, 400))


# =====================================================================
# 2./3. An = gefahren -- und in der richtigen Reihenfolge
# =====================================================================

class TestPathAndOrder(unittest.TestCase):

    def _bot(self, gone=False):
        bot = _bare_bot()
        bot.FISH_HIT_RATE = 1.0
        bot.FISH_TARGET_RADIUS_PX = 12
        bot._minigame_recheck_gone = mock.Mock(return_value=gone)
        bot._click_diag = mock.Mock(return_value={'grund': 'ruht'})
        bot._is_echo_click = mock.Mock(return_value=False)
        return bot

    def test_cursor_travels_before_the_click(self):
        with _Env() as env:
            bot = self._bot()
            env.pdi._pos = (20, 20)
            self.assertTrue(bot._deliver_minigame_click(400, 300))
        self.assertGreater(len(env.pdi.moves), 4, 'Bahn statt Sprung erwartet')
        self.assertEqual(env.pdi.moves[-1], (400, 300))

    def test_recheck_runs_after_the_travel_not_before(self):
        # DAS ist der Punkt: der Re-Check muss den frischesten moeglichen
        # Frame sehen. Vor der Bahn waere er beim Klick 0,2 s alt.
        order = []
        with _Env() as env:
            bot = self._bot()
            bot._minigame_recheck_gone = mock.Mock(
                side_effect=lambda: order.append(('recheck',
                                                  len(env.pdi.moves))) or False)
            env.pdi._pos = (20, 20)
            bot._deliver_minigame_click(400, 300)
            moves_at_recheck = order[0][1]
            self.assertGreater(moves_at_recheck, 4,
                               'Re-Check lief VOR der Bahn')
            self.assertEqual(moves_at_recheck, len(env.pdi.moves),
                             'nach dem Re-Check darf nicht mehr gefahren '
                             'werden')

    def test_suppressed_click_still_leaves_the_cursor_on_target(self):
        # Uhr weg -> KEIN Klick. Gefahren wurde trotzdem; das ist harmlos
        # (eine Bewegung loest im Spiel nichts aus) und haelt den Re-Check
        # so nah am Klick wie moeglich.
        with _Env() as env:
            bot = self._bot(gone=True)
            env.pdi._pos = (20, 20)
            self.assertFalse(bot._deliver_minigame_click(400, 300))
        self.assertEqual(env.pdi.clicks, [])
        self.assertEqual(env.pdi.events, [])

    def test_click_is_held_like_a_hand(self):
        with _Env(hold=True) as env:
            bot = self._bot()
            bot._deliver_minigame_click(400, 300)
        self.assertIn(('down', 'left'), env.pdi.events)
        self.assertIn(('up', 'left'), env.pdi.events)

    def test_hold_can_be_switched_off(self):
        with _Env(hold=False) as env:
            bot = self._bot()
            bot._deliver_minigame_click(400, 300)
        self.assertEqual(env.pdi.events, [])
        self.assertTrue(env.pdi.clicks)

    def test_echo_click_is_still_suppressed_without_moving(self):
        with _Env() as env:
            bot = self._bot()
            bot._is_echo_click = mock.Mock(return_value=True)
            self.assertFalse(bot._deliver_minigame_click(400, 300))
        self.assertEqual(env.pdi.moves, [], 'Echo darf gar nicht erst fahren')
        self.assertEqual(env.pdi.clicks, [])


# =====================================================================
# 4. Trefferquote und Echo-Sperre
# =====================================================================

class TestAimingAndHitRate(unittest.TestCase):

    def _bot(self, rate, radius=12):
        bot = _bare_bot()
        bot.FISH_HIT_RATE = rate
        bot.FISH_TARGET_RADIUS_PX = radius
        return bot

    def test_rate_one_hits_the_exact_centre(self):
        with _Env():
            bot = self._bot(1.0)
            for _ in range(40):
                self.assertEqual(bot._aim_fish(500, 400), (500, 400))

    def test_configured_rate_is_actually_met(self):
        with _Env(seed=2):
            bot = self._bot(0.95)
            hits = n = 0
            for _ in range(3000):
                x, y = bot._aim_fish(500, 400)
                n += 1
                if math.hypot(x - 500, y - 400) <= 12:
                    hits += 1
        # Die Hand der Sitzung verschiebt die Quote um wenige Prozentpunkte --
        # gewollt, sonst waere sie wieder eine Konstante.
        self.assertAlmostEqual(hits / n, 0.95, delta=0.04)

    def test_lower_rate_misses_more(self):
        def quota(rate, seed):
            with _Env(seed=seed):
                bot = self._bot(rate)
                return sum(1 for _ in range(2000)
                           if math.hypot(*[a - b for a, b in
                                           zip(bot._aim_fish(500, 400),
                                               (500, 400))]) <= 12) / 2000.0
        self.assertGreater(quota(0.95, 7), quota(0.80, 7))

    def test_misses_stay_near_the_fish(self):
        with _Env(seed=2):
            bot = self._bot(0.95)
            worst = max(math.hypot(*[a - b for a, b in
                                     zip(bot._aim_fish(500, 400), (500, 400))])
                        for _ in range(2000))
        self.assertLess(worst, 30, 'ein Fehlklick muss KNAPP danebengehen')

    def test_echo_guard_sees_the_intended_point_not_the_scattered_one(self):
        # Wuerde die Sperre den gestreuten Punkt merken, saehe sie bei einem
        # RUHENDEN Fisch staendig Spruenge von ~8 px (zweimal Streuung) und
        # liesse genau die Nachzuegler durch, die sie abfangen soll.
        with _Env(seed=2):
            bot = _bare_bot()
            bot.FISH_HIT_RATE = 0.95
            bot.FISH_TARGET_RADIUS_PX = 12
            bot._minigame_recheck_gone = mock.Mock(return_value=False)
            bot._click_diag = mock.Mock(return_value={'grund': 'ruht'})
            bot._is_echo_click = mock.Mock(return_value=False)
            bot._deliver_minigame_click(400, 300)
            self.assertEqual(bot._last_click_pos, (400, 300))

    def test_garbage_values_never_break_the_click(self):
        with _Env():
            bot = _bare_bot()
            bot.FISH_HIT_RATE = 'viel'
            bot.FISH_TARGET_RADIUS_PX = None
            point = bot._aim_fish(500, 400)
        self.assertEqual(len(point), 2)


# =====================================================================
# Multiclient: dort gibt es keine Bahn -- und darf auch keine geben
# =====================================================================

class TestMulticlientBackendIsUntouched(unittest.TestCase):
    """Das Lease-Backend bewegt den physischen Cursor gar nicht.

    Ein eigenstaendiges ``moveTo`` merkt sich dort nur das Ziel. Eine Bahn
    waere also wirkungslos -- eine STREUUNG dagegen waere schaedlich: sie
    wuerde Faenge kosten, ohne irgendetwas menschlicher zu machen.
    """

    class _Leased:
        def __init__(self):
            self.calls = []

        def set_pause(self, value):
            pass

        def click(self, x, y, button='left', tag='other'):
            self.calls.append((x, y, button, tag))

        def key(self, key):
            pass

    def test_no_movement_and_no_scatter(self):
        leased = self._Leased()
        with mock.patch.object(fishingbot, '_input', leased):
            fishingbot.set_human_mouse(enabled=True, seed=1)
            try:
                bot = _bare_bot()
                bot.FISH_HIT_RATE = 0.5
                bot.FISH_TARGET_RADIUS_PX = 12
                self.assertEqual(bot._aim_fish(400, 300), (400, 300))
                self.assertFalse(fishingbot.human_mouse_active())
            finally:
                fishingbot.set_human_mouse(enabled=False)


# =====================================================================
# Leerlauf-Versatz
# =====================================================================

class TestIdleDrift(unittest.TestCase):

    def test_first_call_only_arms_the_timer(self):
        with _Env() as env:
            bot = _bare_bot()
            bot._next_drift_at = 0.0
            self.assertFalse(bot._maybe_drift())
            self.assertEqual(env.pdi.moves, [])
            self.assertGreater(bot._next_drift_at, 0.0)

    def test_drifts_once_due(self):
        # ``idle_drift`` zieht bewusst aus dem globalen ``random`` (im Betrieb
        # soll nichts reproduzierbar sein) -- im Test wird es deshalb gesetzt,
        # sonst haengt das Ergebnis davon ab, welche Tests vorher liefen.
        random.seed(20260921)
        with _Env() as env:
            bot = _bare_bot()
            bot._next_drift_at = 1.0     # laengst faellig
            env.pdi._pos = (300, 300)
            self.assertTrue(bot._maybe_drift())
            limit = human_mouse.hand().drift_px
        self.assertTrue(env.pdi.moves)
        end = env.pdi.moves[-1]
        dist = math.hypot(end[0] - 300, end[1] - 300)
        self.assertGreater(dist, 0.0, 'Versatz soll wirklich versetzen')
        # Rundung auf ganze Pixel darf hoechstens einen halben Pixel je Achse
        # drauflegen.
        self.assertLessEqual(dist, limit + 1.0)

    def test_not_due_means_nothing_happens(self):
        with _Env() as env:
            bot = _bare_bot()
            bot._next_drift_at = 2 ** 40
            self.assertFalse(bot._maybe_drift())
        self.assertEqual(env.pdi.moves, [])

    def test_off_means_off(self):
        with _Env(drift=False) as env:
            bot = _bare_bot()
            bot._next_drift_at = 1.0
            self.assertFalse(bot._maybe_drift())
        self.assertEqual(env.pdi.moves, [])


# =====================================================================
# Der Schalter selbst darf den Bot nie umbringen
# =====================================================================

class TestSwitchNeverBreaksTheRun(unittest.TestCase):

    def test_garbage_arguments_fall_back_to_the_jump(self):
        with mock.patch.object(fishingbot, '_input',
                               fishingbot._DirectBackend()):
            fishingbot.set_human_mouse(enabled=True, profile='quatsch',
                                       move_cap='viel')
            try:
                self.assertFalse(fishingbot._HUMAN['enabled'])
            finally:
                fishingbot.set_human_mouse(enabled=False)

    def test_missing_module_is_survivable(self):
        with mock.patch.object(fishingbot, 'human_mouse', None):
            line = fishingbot.set_human_mouse(enabled=True)
            self.assertFalse(fishingbot._human_on())
            self.assertIn('Sprung', line)

    def test_a_broken_path_still_clicks(self):
        with _Env() as env:
            with mock.patch.object(human_mouse, 'click',
                                   side_effect=RuntimeError('kaputt')):
                fishingbot._input.click(123, 45, tag='minigame')
        self.assertEqual(env.pdi.clicks, [(123, 45, 'left')])

    def test_a_broken_move_returns_the_plain_target(self):
        with _Env():
            with mock.patch.object(human_mouse, 'move',
                                   side_effect=RuntimeError('kaputt')):
                bot = _bare_bot()
                bot.FISH_HIT_RATE = 0.95
                bot.FISH_TARGET_RADIUS_PX = 12
                self.assertEqual(bot._aim_fish(400, 300), (400, 300))


if __name__ == '__main__':
    unittest.main()
