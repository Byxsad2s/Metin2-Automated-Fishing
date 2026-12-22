# -*- coding: utf-8 -*-
"""Live-Verdrahtung des Abbau-Bots -- mit Doppeln statt Spiel und Maus.

Geprueft wird das, was zwischen Logik und Welt passiert: wird der richtige
Bildschirmpunkt geklickt, bleibt der Klick im Fenster, greift F6, ueberlebt
die Schleife ein kaputtes Bild, landet alles im Protokoll.
"""

import json
import random

import numpy as np
import pytest

from interface import mining_runner as R
from mining import geometry as MG
from mining import state as MS

CLIENT = (1024, 768)
OFFSET = (300, 180)


class FakeCap(object):
    """Fenster-Doppel: liefert gestellte Bilder und rechnet Koordinaten um."""

    def __init__(self, size=CLIENT, offset=OFFSET):
        self.w, self.h = size
        self.offset_x, self.offset_y = offset
        self.frames = []
        self.raise_next = False

    def get_screenshot(self):
        if self.raise_next:
            self.raise_next = False
            raise RuntimeError('Fenster weg')
        return self.frames.pop(0) if self.frames else _still()

    def get_screen_position(self, pos):
        return (pos[0] + self.offset_x, pos[1] + self.offset_y)


class FakeInput(object):
    def __init__(self):
        self.moves = []
        self.clicks = []
        self.fail = False

    def moveTo(self, x, y):
        if self.fail:
            raise RuntimeError('kein Treiber')
        self.moves.append((x, y))

    def click(self, **kw):
        if self.fail:
            raise RuntimeError('kein Treiber')
        self.clicks.append(kw)


_RNG = np.random.default_rng(4)
_BASE = _RNG.integers(40, 120, size=(CLIENT[1], CLIENT[0], 3), dtype=np.uint8)


def _still():
    return _BASE.copy()


def _moving(phase):
    img = _BASE.copy()
    cx, cy = MG.char_center(CLIENT)
    dx = int(20 * np.sin(phase))
    img[cy - 40:cy + 15, cx - 14 + dx:cx + 12 + dx] = 250
    return img


class Clock(object):
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def advance(self, dt):
        self.t += dt
        return self.t


def runner(tmp_path=None, cfg=None, cap=None, clock=None):
    cap = cap or FakeCap()
    clock = clock or Clock()
    base = {'activity_threshold': 0.01, 'quiet_frames': 3,
            'motion_grace_s': 0.5, 'watchdog_s': 0.0, 'reclick_min_s': 1.0,
            'reclick_max_s': 3.0}
    base.update(cfg or {})
    r = R.MiningRunner(cap, base, clock=clock, rng=random.Random(5),
                       input_backend=FakeInput(),
                       log_path=str(tmp_path / 'log.jsonl') if tmp_path
                       else None)
    return r, cap, clock


# -- Anker und Klickpunkt ----------------------------------------------------

def test_anchor_is_stored_as_a_fraction_and_survives_a_resize():
    r, cap, _c = runner()
    r.set_anchor((600, 400))
    assert r.anchor_frac[0] == pytest.approx(600 / 1024.0, abs=0.001)

    cap.w, cap.h = 1920, 1080                      # Nutzer wechselt Aufloesung
    r.restore_anchor(r.anchor_frac)
    assert r.client_size == (1920, 1080)
    assert r.anchor[0] == pytest.approx(1920 * 600 / 1024.0, abs=2)


def test_click_point_is_screen_space_and_scattered_but_inside_the_window():
    r, _cap, _c = runner(cfg={'click_jitter_px': 8})
    r.set_anchor((600, 400))
    points = {r.click_point() for _ in range(60)}
    assert len(points) > 5, 'Klickpunkt wird gar nicht gestreut'
    for x, y in points:
        assert abs(x - (600 + OFFSET[0])) <= 9
        assert abs(y - (400 + OFFSET[1])) <= 9


def test_a_scattered_click_never_leaves_the_client_area():
    """Anker direkt am Rand: die Streuung darf nicht aus dem Fenster fallen."""
    r, _cap, _c = runner(cfg={'click_jitter_px': 40})
    r.set_anchor((CLIENT[0] - 1, CLIENT[1] - 1))
    for _ in range(200):
        x, y = r.click_point()
        assert OFFSET[0] <= x < OFFSET[0] + CLIENT[0]
        assert OFFSET[1] <= y < OFFSET[1] + CLIENT[1]


def test_arm_without_anchor_is_a_clear_error():
    r, _cap, _c = runner()
    with pytest.raises(ValueError):
        r.arm()


# -- Schleife ----------------------------------------------------------------

def _run_frames(r, cap, clock, frames, dt=0.1):
    acts = []
    for frame in frames:
        cap.frames.append(frame)
        acts.append(r.tick())
        clock.advance(dt)
    return acts


def test_click_is_issued_after_the_movement_stops():
    r, cap, clock = runner()
    r.set_anchor((600, 400), screenshot=_still())
    r.arm()
    frames = [_moving(i * 0.7) for i in range(12)] + [_still() for _ in range(45)]
    acts = _run_frames(r, cap, clock, frames)
    clicks = [a for a in acts if a.kind == MS.CLICK]
    assert clicks, [a.kind for a in acts]
    inp = r.input
    assert inp.clicks and inp.moves
    assert inp.clicks[0].get('button') == 'left'
    # Und der Klick ging an die Ader, nicht irgendwohin.
    assert abs(inp.moves[0][0] - (600 + OFFSET[0])) <= 12


def test_a_failed_capture_is_survived_and_logged(tmp_path):
    r, cap, clock = runner(tmp_path=tmp_path)
    r.set_anchor((600, 400), screenshot=_still())
    r.arm()
    cap.raise_next = True
    act = r.tick()
    assert act.kind is None
    assert r.frames == 0                      # verlorenes Bild zaehlt nicht
    assert isinstance(r.last_error, Exception)
    # danach laeuft es normal weiter
    cap.frames.append(_still())
    r.tick()
    assert r.frames == 1
    rows = [json.loads(l) for l in
            open(tmp_path / 'log.jsonl', encoding='utf-8')]
    assert any(row['event'] == 'capture_error' for row in rows)


def test_stop_signal_ends_the_run():
    class Sig(object):
        def __init__(self):
            self.flag = False

        def stopped(self):
            return self.flag

    sig = Sig()
    r, cap, clock = runner()
    r.stop_signal = sig
    r.set_anchor((600, 400), screenshot=_still())
    r.arm()
    _run_frames(r, cap, clock, [_moving(1)])
    sig.flag = True
    act = r.tick()
    assert act.kind == MS.STOP and act.reason == MS.REASON_USER
    assert not r.machine.running


def test_a_broken_input_driver_does_not_kill_the_run(tmp_path):
    r, cap, clock = runner(tmp_path=tmp_path)
    r.set_anchor((600, 400), screenshot=_still())
    r.arm()
    r.input.fail = True
    frames = [_moving(i * 0.7) for i in range(12)] + [_still() for _ in range(45)]
    _run_frames(r, cap, clock, frames)
    rows = [json.loads(l) for l in
            open(tmp_path / 'log.jsonl', encoding='utf-8')]
    assert any(row['event'] == 'click_error' for row in rows)
    assert r.machine.running, 'ein Treiberfehler darf den Lauf nicht beenden'


def test_arc_mode_is_selectable():
    r, cap, clock = runner(cfg={'mouse_path': 'arc'})
    r.set_anchor((600, 400), screenshot=_still())
    r.arm()
    frames = [_moving(i * 0.7) for i in range(12)] + [_still() for _ in range(45)]
    _run_frames(r, cap, clock, frames)
    assert r.input.clicks, 'im Bogen-Modus wurde gar nicht geklickt'


def test_log_records_arm_click_and_stop(tmp_path):
    r, cap, clock = runner(tmp_path=tmp_path)
    r.set_anchor((600, 400), screenshot=_still())
    r.arm()
    frames = [_moving(i * 0.7) for i in range(12)] + [_still() for _ in range(45)]
    _run_frames(r, cap, clock, frames)
    r.tick()
    r.machine.stop(MS.REASON_USER)
    events = {json.loads(l)['event'] for l in
              open(tmp_path / 'log.jsonl', encoding='utf-8')}
    assert {'arm', 'click'} <= events


def test_stats_are_json_safe():
    r, cap, clock = runner()
    r.set_anchor((600, 400), screenshot=_still())
    r.arm()
    _run_frames(r, cap, clock, [_moving(1), _still()])
    json.dumps(r.stats())            # wirft, wenn etwas nicht serialisierbar ist


# -- Scharfschalten per Nutzer-Klick -----------------------------------------

def _capture():
    return R.ArmByClick(lambda: (OFFSET[0], OFFSET[1],
                                 OFFSET[0] + CLIENT[0], OFFSET[1] + CLIENT[1]))


def test_arm_by_click_ignores_the_button_press_that_armed_it():
    cap = _capture()
    cap.arm()
    # Taste ist noch gedrueckt (der Klick auf den Knopf) -> nichts erfassen.
    assert cap.step(True, (OFFSET[0] + 10, OFFSET[1] + 10)) == cap.ARMED
    assert cap.point is None
    # Loslassen, dann der echte Klick auf die Ader.
    cap.step(False, (0, 0))
    assert cap.step(True, (OFFSET[0] + 500, OFFSET[1] + 300)) == cap.CAPTURED
    assert cap.point == (500, 300)
    assert cap.screen_point == (OFFSET[0] + 500, OFFSET[1] + 300)


def test_arm_by_click_ignores_clicks_outside_the_game_window():
    cap = _capture()
    cap.arm()
    cap.step(False, (0, 0))
    assert cap.step(True, (5, 5)) == cap.ARMED          # Desktop
    assert cap.point is None
    cap.step(False, (0, 0))
    assert cap.step(True, (OFFSET[0] + 1, OFFSET[1] + 1)) == cap.CAPTURED


def test_arm_by_click_can_be_cancelled_and_survives_a_broken_rect():
    cap = _capture()
    cap.arm()
    cap.cancel()
    assert cap.step(True, (OFFSET[0] + 5, OFFSET[1] + 5)) == cap.CANCELLED

    broken = R.ArmByClick(lambda: (_ for _ in ()).throw(RuntimeError('weg')))
    broken.arm()
    broken.step(False, (0, 0))
    assert broken.step(True, (10, 10)) == broken.ARMED   # kein Absturz


# -- Kalibrierungs-Anbindung -------------------------------------------------

def test_apply_calibration_only_touches_measured_fields():
    from mining import calibration as C
    cal = C.derive([0.002] * 200 + [0.09] * 200)
    cfg = {'reclick_min_s': 1.5, 'watchdog_s': 20}
    out = R.apply_calibration(cfg, cal, fps=10.0)
    assert out['reclick_min_s'] == 1.5 and out['watchdog_s'] == 20
    assert out['activity_threshold'] > 0
    assert out['calibrated']['ok'] is True
    assert cfg == {'reclick_min_s': 1.5, 'watchdog_s': 20}   # Original bleibt


def test_load_values_skips_broken_lines(tmp_path):
    path = tmp_path / 'rec.jsonl'
    path.write_text('\n'.join([
        '{"activity": 0.01}', 'kaputt', '', '{"event": "start"}',
        '{"activity": 0.2}']), encoding='utf-8')
    assert R.load_values(str(path)) == [0.01, 0.2]
    assert R.load_values(str(tmp_path / 'gibtsnicht.jsonl')) == []
