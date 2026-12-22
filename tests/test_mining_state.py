# -*- coding: utf-8 -*-
"""Zustandsmaschine des Abbau-Bots -- ohne Spiel, ohne Bild, ohne echte Uhr.

Jeder Test fuettert eine Bildfolge (aktiv/ruhig) mit gestellter Zeit und prueft,
WANN geklickt wird und WANN angehalten. Die Zufallsziehung ist mit festem Seed
deterministisch.
"""

import random

import pytest

from mining import state as S


def machine(**kw):
    kw.setdefault('rng', random.Random(1))
    kw.setdefault('reclick', (1.0, 3.0))
    return S.MiningMachine(**kw)


def _mining_rhythm(i, period=18, moving=12):
    """Realistischer Takt: laengere Bewegung, kurze Ruhe, im Wechsel.

    Reine Dauer-Ruhe waere ein UNREALISTISCHER Eingabestrom -- sie loest (zu
    Recht) die Anlauf-Kontrolle aus und wuerde in den Ader-Tests die falsche
    Sicherung messen. Bei dt=0,05 s sind das 0,6 s Schwung und 0,3 s Ruhe.
    """
    return (i % period) < moving


def feed(m, frames, t0=0.0, dt=0.1, first_only=False):
    """Bildfolge einspeisen. ``frames`` = Liste von ``active``-Wahrheiten.

    Liefert die Liste ``(t, action)`` aller nicht-leeren Handlungen.
    ``first_only`` bricht nach der ersten Handlung ab -- gedacht fuer Tests,
    die den ERSTEN Zyklus vermessen und nicht von Folgezyklen gestoert
    werden wollen.
    """
    out = []
    t = t0
    for active in frames:
        act = m.observe(t, active)
        if act:
            out.append((round(t, 3), act))
            if first_only:
                break
        t += dt
    return out


# -- Grundablauf -------------------------------------------------------------

def test_arm_does_not_click_immediately():
    """Der Nutzer hat gerade selbst geklickt -- der Bot darf nicht nachklicken."""
    m = machine()
    m.arm(0.0)
    assert m.state == S.SWINGING
    assert feed(m, [True] * 20, t0=0.0) == []
    assert m.clicks == 0


@pytest.mark.parametrize('seed', range(12))
def test_click_after_quiet_run_lands_inside_the_configured_window(seed):
    """Wird es ruhig, kommt der Klick -- und zwar im 1-3-s-Fenster.

    Ueber viele Seeds, damit nicht eine guenstige Ziehung das Fenster
    scheinbar einhaelt.
    """
    m = S.MiningMachine(rng=random.Random(seed), reclick=(1.0, 3.0),
                        motion_grace_s=0.5, quiet_frames=4, watchdog_s=0.0)
    m.arm(0.0)
    # 1 s Bewegung, dann Ruhe -- nur bis zum ERSTEN Klick auswerten.
    events = feed(m, [True] * 10 + [False] * 45, t0=0.0, dt=0.1,
                  first_only=True)
    assert events, 'kein Klick nach dem Ende der Bewegung'
    t, act = events[0]
    assert act.kind == S.CLICK
    assert act.reason == 'cycle'
    # Ruhe ab 1.0 s, 4 ruhige Bilder -> 1.4 s, danach 1-3 s Wartezeit
    # (+ bis zu einem Bild Rasterung).
    assert 2.3 <= t <= 4.6, t
    assert m.cycles == 1


def test_motion_grace_blocks_instant_second_cycle():
    """Direkt nach einem Klick zaehlt Ruhe nicht -- die Figur laeuft noch."""
    m = machine(motion_grace_s=3.0, quiet_frames=2)
    m.arm(0.0)
    # Nur Ruhe: waehrend der Schonfrist darf NICHTS passieren.
    events = feed(m, [False] * 25, t0=0.0, dt=0.1)   # 2,5 s < 3,0 s Schonfrist
    assert events == []
    assert m.state == S.SWINGING


def test_resumed_motion_cancels_the_pending_click():
    """Faengt die Bewegung waehrend der Wartezeit wieder an, wird nicht geklickt."""
    m = machine(motion_grace_s=0.2, quiet_frames=2, reclick=(2.0, 2.0))
    m.arm(0.0)
    events = feed(m, [True] * 5 + [False] * 5 + [True] * 30, t0=0.0, dt=0.1)
    assert events == []
    assert m.state == S.SWINGING


# -- Wachhund ----------------------------------------------------------------

def test_watchdog_clicks_even_if_motion_never_stops():
    """Dauerbewegung (fremder Spieler im Bild) darf den Bot nicht lahmlegen."""
    m = machine(watchdog_s=5.0, motion_grace_s=0.5)
    m.arm(0.0)
    events = feed(m, [True] * 80, t0=0.0, dt=0.1)
    assert events, 'Wachhund hat nicht ausgeloest'
    assert events[0][1].reason == 'watchdog'
    assert events[0][0] == pytest.approx(5.0, abs=0.15)


def test_watchdog_can_be_switched_off():
    m = machine(watchdog_s=0.0, motion_grace_s=0.5)
    m.arm(0.0)
    assert feed(m, [True] * 200, t0=0.0, dt=0.1) == []


# -- Sicherungen -------------------------------------------------------------

def test_stops_after_repeated_clicks_without_any_response():
    """Klick ins Leere: nach ``max_missed_starts`` ist Schluss."""
    m = machine(motion_grace_s=0.3, quiet_frames=2, reclick=(0.1, 0.1),
                max_missed_starts=3, watchdog_s=0.0)
    m.arm(0.0)
    events = feed(m, [False] * 300, t0=0.0, dt=0.05)
    kinds = [a.kind for _t, a in events]
    assert S.STOP in kinds
    stop = [a for _t, a in events if a.kind == S.STOP][0]
    assert stop.reason == S.REASON_NO_RESPONSE
    # Nach dem Stopp passiert nichts mehr.
    assert m.observe(999.0, True).kind is None


def test_vein_gone_stops_only_in_strict_mode():
    """Weiche Pruefung protokolliert nur; harte Pruefung haelt an."""
    soft = machine(motion_grace_s=0.6, quiet_frames=2, reclick=(0.1, 0.1),
                   vein_strict=False, vein_ncc_min=0.6, watchdog_s=0.0)
    soft.arm(0.0)
    t = 0.0
    # Bewegung MUSS vorkommen, sonst greift (zu Recht) die Anlauf-Kontrolle
    # und der Test wuerde die falsche Sicherung messen.
    for i in range(400):
        soft.observe(t, _mining_rhythm(i), vein_ncc=0.1)
        t += 0.05
    assert soft.state != S.STOPPED, soft.snapshot()
    assert soft.vein_misses >= 3, soft.snapshot()

    hard = machine(motion_grace_s=0.6, quiet_frames=2, reclick=(0.1, 0.1),
                   vein_strict=True, vein_ncc_min=0.6, max_vein_misses=2,
                   watchdog_s=0.0)
    hard.arm(0.0)
    t, stopped = 0.0, False
    for i in range(400):
        act = hard.observe(t, _mining_rhythm(i), vein_ncc=0.1)
        if act.kind == S.STOP:
            stopped = True
            assert act.reason == S.REASON_VEIN_GONE
            break
        t += 0.05
    assert stopped, 'harte Ader-Pruefung hat nicht angehalten'


def test_good_vein_score_resets_the_miss_counter():
    m = machine(motion_grace_s=0.6, quiet_frames=2, reclick=(0.1, 0.1),
                vein_strict=True, vein_ncc_min=0.6, max_vein_misses=3,
                watchdog_s=0.0)
    m.arm(0.0)
    t = 0.0
    for i in range(400):
        ncc = 0.1 if (i // 20) % 2 == 0 else 0.9
        act = m.observe(t, _mining_rhythm(i), vein_ncc=ncc)
        if act.kind == S.STOP:
            pytest.fail('haette nicht anhalten duerfen -- Ader war '
                        'zwischendurch da (%s)' % (m.snapshot(),))
        t += 0.05
    assert m.state != S.STOPPED


# -- Sitzungsbudget ----------------------------------------------------------

class _Pacer(object):
    def __init__(self, over=False):
        self._over = over
        self.calls = 0

    def step_delay(self, base):
        self.calls += 1
        return base

    def session_over(self):
        return self._over


def test_missed_start_counter_resets_once_a_click_works():
    """Nur AUFEINANDERFOLGENDE Fehlversuche zaehlen -- sonst haelt eine lange,
    gesunde Sitzung irgendwann an drei ueber Stunden verstreuten Aussetzern."""
    m = machine(motion_grace_s=0.3, quiet_frames=2, reclick=(0.1, 0.1),
                max_missed_starts=3, watchdog_s=0.0)
    m.arm(0.0)
    t = 0.0
    for block in range(30):
        # abwechselnd ein toter Zyklus (nur Ruhe) und ein gesunder (Bewegung)
        frames = [False] * 14 if block % 2 == 0 else [True] * 14
        for active in frames:
            act = m.observe(t, active)
            assert act.kind != S.STOP, (block, m.snapshot())
            t += 0.05
    assert m.state != S.STOPPED
    assert m.missed_starts < m.max_missed_starts


def test_session_budget_stops_between_cycles_not_mid_swing():
    p = _Pacer(over=True)
    m = machine(pacer=p, motion_grace_s=0.1, quiet_frames=2, watchdog_s=0.0)
    m.arm(0.0)
    # Waehrend Bewegung (SWINGING) darf das Budget NICHT abwuergen.
    assert m.observe(0.5, True).kind is None
    assert m.state == S.SWINGING
    # Erst in der Ruhephase greift es.
    t, stop = 0.6, None
    for _ in range(20):
        act = m.observe(t, False)
        if act.kind == S.STOP:
            stop = act
            break
        t += 0.1
    assert stop is not None and stop.reason == S.REASON_SESSION_OVER


def test_pacer_is_used_for_the_delay():
    p = _Pacer()
    m = machine(pacer=p, motion_grace_s=0.1, quiet_frames=2, watchdog_s=0.0)
    m.arm(0.0)
    feed(m, [True] * 3 + [False] * 60, t0=0.0, dt=0.1)
    assert p.calls >= 1, 'Pacer wurde fuer die Wartezeit nicht befragt'


# -- Robustheit --------------------------------------------------------------

def test_reclick_window_is_repaired_when_reversed_or_garbage():
    assert machine(reclick=(3.0, 1.0)).reclick == (1.0, 3.0)
    assert machine(reclick=(-5.0, 2.0)).reclick == (0.0, 2.0)
    m = S.MiningMachine(reclick=('x', None))
    assert m.reclick == (1.0, 3.0)


def test_from_config_falls_back_per_field():
    m = S.from_config({'reclick_min_s': 2.0, 'reclick_max_s': 'kaputt',
                       'quiet_frames': 0, 'watchdog_s': -3})
    assert m.reclick[0] == 2.0
    assert m.reclick[1] == S.DEFAULT_RECLICK[1]
    assert m.quiet_frames == 1
    assert m.watchdog_s == 0.0


def test_draw_delay_survives_a_broken_pacer():
    class Broken(object):
        def step_delay(self, base):
            raise RuntimeError('boom')

        def session_over(self):
            raise RuntimeError('boom')

    m = machine(pacer=Broken())
    m.arm(0.0)
    assert 1.0 <= m.draw_delay() <= 3.0
    assert m.observe(5.0, False).kind is not S.STOP or True   # kein Absturz


def test_idle_machine_ignores_frames():
    m = machine()
    assert m.observe(0.0, True).kind is None
    assert m.state == S.IDLE


def test_snapshot_and_describe_are_safe():
    m = machine()
    m.arm(0.0)
    snap = m.snapshot()
    assert snap['state'] == S.SWINGING and snap['clicks'] == 0
    assert 'Nachklick' in m.describe()
