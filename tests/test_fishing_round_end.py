# -*- coding: utf-8 -*-
"""Rundenende beim Angeln: fertig ist fertig, aber kein Biss bleibt kein Biss.

BEFUND (Live-Log des Nutzers, 103 Runden, 2026-09-08): State 3 endete stur
5 Sekunden nach BEGINN der Minispiel-Phase. Der letzte Fischklick lag im Median
0 s vor diesem Ende -- die Runde war praktisch immer schon fertig, und der Bot
sass die Restzeit ab. Bei eingestellten Phasenzeiten von zusammen 1,9 s dauerte
trotzdem jede Runde mindestens 5 s.

Die 5 s vermischten zwei Faelle. Hier wird fixiert, dass sie getrennt bleiben:

  * Biss gesehen, Uhr wieder weg  -> Runde vorbei nach ``end_debounce_s``.
  * Nie ein Biss                  -> weiter warten bis ``no_bite_wait_s``,
                                     denn zu frueh auswerfen schneidet den Biss
                                     selbst ab.

Geprueft wird die ECHTE Methode ``FishingBot._round_is_over`` -- sie ist genau
dafuer aus dem ``runHack``-Rumpf herausgeloest worden, der sonst Fenster,
Capture und Templates braeuchte. Keine nachgebaute Bedingung: eine Kopie der
Logik im Test wuerde gruen bleiben, waehrend die echte kaputtgeht.
"""

import unittest

import fishingbot


def _bot(**attrs):
    bot = fishingbot.FishingBot.__new__(fishingbot.FishingBot)
    bot._bite_seen_this_cycle = False
    bot._last_minigame_seen = 0.0
    bot.timer_action = 0.0
    for key, value in attrs.items():
        setattr(bot, key, value)
    return bot


def _round_over(bot, now, detected_end):
    """Aufruf der echten Methode (Argumentreihenfolge lesbarer gedreht)."""
    return bot._round_is_over(detected_end, now)


class TestAfterACatch(unittest.TestCase):
    def test_round_ends_shortly_after_the_clock_disappears(self):
        bot = _bot(_bite_seen_this_cycle=True, _last_minigame_seen=10.0)
        self.assertFalse(_round_over(bot, 10.2, False))   # Entprellung laeuft
        self.assertTrue(_round_over(bot, 10.5, False))    # > 0.4 s weg

    def test_does_not_end_while_the_clock_is_still_there(self):
        bot = _bot(_bite_seen_this_cycle=True, _last_minigame_seen=10.0)
        self.assertFalse(_round_over(bot, 30.0, True))

    def test_no_longer_waits_out_the_full_five_seconds(self):
        # Der eigentliche Punkt: frueher war hier bis Sekunde 5 nichts.
        bot = _bot(_bite_seen_this_cycle=True, _last_minigame_seen=10.0,
                   timer_action=8.0)
        self.assertTrue(_round_over(bot, 11.0, False))

    def test_debounce_is_configurable(self):
        bot = _bot(_bite_seen_this_cycle=True, _last_minigame_seen=10.0,
                   end_debounce_s=2.0)
        self.assertFalse(_round_over(bot, 11.5, False))
        self.assertTrue(_round_over(bot, 12.1, False))

    def test_zero_debounce_ends_at_the_first_frame_without_the_clock(self):
        bot = _bot(_bite_seen_this_cycle=True, _last_minigame_seen=10.0,
                   end_debounce_s=0.0)
        self.assertTrue(_round_over(bot, 10.01, False))


class TestWithoutABite(unittest.TestCase):
    def test_still_waits_the_full_window(self):
        bot = _bot(timer_action=0.0)
        self.assertFalse(_round_over(bot, 4.9, False))
        self.assertTrue(_round_over(bot, 5.1, False))

    def test_window_is_configurable(self):
        bot = _bot(timer_action=0.0, no_bite_wait_s=8.0)
        self.assertFalse(_round_over(bot, 7.9, False))
        self.assertTrue(_round_over(bot, 8.1, False))

    def test_a_bite_switches_to_the_fast_path_mid_round(self):
        bot = _bot(timer_action=0.0)
        self.assertFalse(_round_over(bot, 3.0, True))
        bot._bite_seen_this_cycle = True          # Uhr erschien bei 3.0
        bot._last_minigame_seen = 3.0
        self.assertTrue(_round_over(bot, 3.5, False))


class TestGuardRails(unittest.TestCase):
    def test_no_bite_window_never_drops_below_a_second(self):
        # Darunter waere es kein schnellerer Bot, sondern einer, der nichts
        # mehr faengt: er wuerfe neu aus, bevor ein Biss erscheinen kann.
        self.assertEqual(_bot(no_bite_wait_s=0.05)._no_bite_wait(), 1.0)
        self.assertEqual(_bot(no_bite_wait_s=-3)._no_bite_wait(), 1.0)

    def test_values_are_capped_at_the_top(self):
        self.assertEqual(_bot(no_bite_wait_s=9999)._no_bite_wait(), 30.0)
        self.assertEqual(_bot(end_debounce_s=9999)._end_debounce(), 5.0)

    def test_garbage_falls_back_to_the_defaults(self):
        self.assertEqual(_bot(end_debounce_s='x')._end_debounce(), 0.4)
        self.assertEqual(_bot(no_bite_wait_s=None)._no_bite_wait(), 5.0)

    def test_class_defaults(self):
        self.assertEqual(fishingbot.FishingBot.end_debounce_s, 0.4)
        self.assertEqual(fishingbot.FishingBot.no_bite_wait_s, 5.0)

    def test_missing_last_seen_falls_back_to_the_phase_timer(self):
        # Verteidigung gegen einen Zustand, in dem der Biss gesehen wurde, der
        # Zeitstempel aber fehlt: dann zaehlt der Phasen-Timer wie frueher.
        bot = _bot(_bite_seen_this_cycle=True, _last_minigame_seen=0.0,
                   timer_action=10.0)
        self.assertFalse(_round_over(bot, 10.2, False))
        self.assertTrue(_round_over(bot, 10.5, False))


class TestConfig(unittest.TestCase):
    def test_defaults_and_clamping(self):
        import interface.config as config
        fishing = config.validate({})['fishing']
        self.assertEqual(fishing['end_debounce_s'], 0.4)
        self.assertEqual(fishing['no_bite_wait_s'], 5.0)
        clamped = config.validate(
            {'fishing': {'end_debounce_s': 99, 'no_bite_wait_s': 0.1}})['fishing']
        self.assertEqual(clamped['end_debounce_s'], 5.0)
        self.assertEqual(clamped['no_bite_wait_s'], 1.0)


if __name__ == '__main__':
    unittest.main()
