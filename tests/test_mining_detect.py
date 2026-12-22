# -*- coding: utf-8 -*-
"""Bewegungserkennung + Kalibrierung, gegen eine SYNTHETISCHE Abbau-Aufnahme.

Warum synthetisch: ein echtes Spielvideo kann die Testsuite nicht mitfuehren
(Groesse, Rechte, Aufloesungsabhaengigkeit). Was sich aber nachbauen laesst,
ist die STRUKTUR des Signals, auf die sich das ganze Modul stuetzt:

    ruhige Phase   = statischer Hintergrund + leichtes Rauschen
    Abbau-Phase    = derselbe Hintergrund + eine Figur, die sich bewegt

Wenn die Kette (ActivityMeter -> calibration.derive -> MiningMachine) dieses
Signal sauber trennt und zum richtigen Zeitpunkt klickt, ist die LOGIK belegt.
Ob die reale Schwungbewegung im Spiel stark genug ausschlaegt, kann nur der
Live-Test zeigen -- genau dafuer gibt es ``tools_mining/record_session.py``.
"""

import random

import numpy as np
import pytest

from mining import calibration as C
from mining import detect as D
from mining import geometry as G
from mining import state as S

CLIENT = (1024, 768)
FPS = 10.0


class Scene(object):
    """Baut Einzelbilder einer gestellten Abbau-Szene.

    ``noise`` ist das Grundrauschen jedes Bildes (Rendering, Kompression),
    ``swing`` die Amplitude der Figurbewegung.
    """

    def __init__(self, size=CLIENT, seed=7, noise=3, swing=110):
        self.size = size
        self.rng = np.random.default_rng(seed)
        self.noise = noise
        self.swing = swing
        w, h = size
        # Statischer, strukturierter Hintergrund (Boden/Felsen).
        base = self.rng.integers(40, 120, size=(h, w, 3), dtype=np.int16)
        self.base = base
        self.cx, self.cy = G.char_center(size)
        self.phase = 0

    def frame(self, mining):
        img = self.base + self.rng.integers(-self.noise, self.noise + 1,
                                            size=self.base.shape,
                                            dtype=np.int16)
        if mining:
            # Ein "Arm", der je Bild an einer anderen Stelle steht.
            self.phase += 1
            dx = int(18 * np.sin(self.phase * 1.1))
            dy = int(12 * np.cos(self.phase * 0.9))
            y0 = self.cy - 40 + dy
            x0 = self.cx - 14 + dx
            img[y0:y0 + 55, x0:x0 + 26] = self.swing
        return np.clip(img, 0, 255).astype(np.uint8)


def record(scene, pattern, meter):
    """Bildfolge durch den Meter schicken. -> Liste der Bewegungsmasse."""
    return [meter.feed(scene.frame(m))[0] for m in pattern]


def mining_pattern(cycles=8, mine_frames=25, idle_frames=18):
    """Abwechselnd abbauen und stehen -- wie eine echte Sitzung."""
    out = []
    for _ in range(cycles):
        out += [True] * mine_frames + [False] * idle_frames
    return out


@pytest.fixture(name='anchor')
def _anchor():
    return (G.char_center(CLIENT)[0] + 70, G.char_center(CLIENT)[1] + 30)


# -- Bewegungsmessung --------------------------------------------------------

def test_activity_is_clearly_higher_while_mining(anchor):
    scene = Scene()
    meter, _vein = D.build(anchor, CLIENT)
    pattern = mining_pattern()
    values = record(scene, pattern, meter)

    # Erstes Bild hat kein Vorbild -> verwerfen. Ebenso das jeweils erste Bild
    # nach einem Phasenwechsel (es vergleicht ueber die Grenze hinweg).
    mining_vals, idle_vals = [], []
    for i in range(2, len(values)):
        if pattern[i] == pattern[i - 1] == pattern[i - 2]:
            (mining_vals if pattern[i] else idle_vals).append(values[i])

    assert mining_vals and idle_vals
    assert np.mean(mining_vals) > 8 * np.mean(idle_vals), (
        np.mean(mining_vals), np.mean(idle_vals))


def test_first_frame_reports_no_motion(anchor):
    meter, _v = D.build(anchor, CLIENT)
    value, active = meter.feed(Scene().frame(True))
    assert value == 0.0 and active is False


def test_meter_survives_a_resolution_change_mid_run(anchor):
    """Fenstergroesse aendert sich -> kein Absturz, nur ein verworfener Wert."""
    meter, _v = D.build(anchor, CLIENT)
    meter.feed(Scene(CLIENT).frame(True))
    small = Scene((640, 480))
    value, _a = meter.feed(small.frame(True))
    assert value >= 0.0
    # Danach misst er auf der neuen Groesse normal weiter.
    assert meter.feed(small.frame(True))[0] >= 0.0


def test_activity_handles_none_and_mismatched_shapes():
    assert D.activity(None, None) == 0.0
    a = np.zeros((10, 10), dtype=np.uint8)
    b = np.zeros((12, 12), dtype=np.uint8)
    assert D.activity(a, b) == 0.0
    assert D.activity(a, a) == 0.0


def test_crop_outside_the_image_returns_none_not_garbage():
    img = np.zeros((100, 100, 3), dtype=np.uint8)
    assert D.crop(None, (0, 0, 10, 10)) is None
    out = D.crop(img, (-500, -500, 10, 10))
    assert out is not None and out.size > 0        # geklemmt, nicht leer


# -- Kalibrierung ------------------------------------------------------------

def test_calibration_finds_a_threshold_that_separates_the_two_phases(anchor):
    scene = Scene()
    meter, _v = D.build(anchor, CLIENT)
    pattern = mining_pattern()
    values = record(scene, pattern, meter)[1:]

    cal = C.derive(values)
    assert cal.ok, cal.describe()
    assert cal.quiet_mean < cal.threshold < cal.active_mean, cal.describe()

    # Die abgeleitete Schwelle muss die Phasen tatsaechlich trennen.
    wrong = 0
    for i in range(2, len(values)):
        if pattern[i] != pattern[i - 1]:
            continue
        if (values[i] >= cal.threshold) != bool(pattern[i]):
            wrong += 1
    assert wrong < 0.08 * len(values), '%d von %d falsch' % (wrong, len(values))


def test_calibration_refuses_a_recording_without_any_mining():
    """Nur Ruhe -> keine zwei Gipfel -> ehrliche Absage statt Wuerfel-Schwelle."""
    scene = Scene()
    meter, _v = D.build(G.char_center(CLIENT), CLIENT)
    values = record(scene, [False] * 200, meter)[1:]
    cal = C.derive(values)
    assert not cal.ok, cal.describe()
    assert cal.note


def test_calibration_refuses_too_few_samples():
    cal = C.derive([0.01] * 10)
    assert not cal.ok and 'wenige' in cal.note


@pytest.mark.parametrize('junk', [None, [], ['x', None, float('nan')],
                                  [-1.0, -2.0]])
def test_calibration_never_raises_on_junk(junk):
    cal = C.derive(junk)
    assert not cal.ok and cal.threshold >= 0.0


def test_suggested_quiet_frames_track_the_frame_rate():
    cal = C.derive([0.01] * 100 + [0.2] * 100)
    assert C.suggest_quiet_frames([], 5.0, cal) < \
        C.suggest_quiet_frames([], 20.0, cal)
    assert C.suggest_quiet_frames([], 0, cal) == 4
    assert C.suggest_quiet_frames([], 'kaputt', cal) == 4


# -- Ganze Kette -------------------------------------------------------------

def test_end_to_end_reactive_loop(anchor):
    """Der eigentliche Beweis: Szene -> Messung -> Kalibrierung -> Klicks.

    Die Szene ist hier REAKTIV: ein Klick des Bots laesst den Abbau kurz
    darauf anlaufen und nach einer Weile enden -- so verhaelt sich das Spiel.
    (Eine Szene mit festem Fahrplan waere die falsche Pruefung: dort klingt
    der Bot ins Leere und die Anlauf-Kontrolle haelt ihn zu Recht an. Genau
    dieser Fall ist in ``test_mining_state`` eigens abgedeckt.)

    Erwartung: pro Abbau-Phase genau ein Klick, wenige Sekunden nach ihrem
    Ende, und kein Stopp.
    """
    # 1. Aufnahme fuer die Kalibrierung (freilaufend, nur zum Messen)
    scene = Scene()
    meter, _v = D.build(anchor, CLIENT)
    pattern = mining_pattern()
    cal = C.derive(record(scene, pattern, meter)[1:])
    assert cal.ok, cal.describe()

    # 2. Geschlossener Regelkreis mit der abgeleiteten Schwelle
    scene = Scene(seed=11)
    meter, _v = D.build(anchor, CLIENT, {'activity_threshold': cal.threshold})
    machine = S.MiningMachine(
        reclick=(1.0, 3.0), quiet_frames=C.suggest_quiet_frames([], FPS, cal),
        motion_grace_s=2.0, watchdog_s=0.0, rng=random.Random(3))

    START_LAG = 4          # Bilder vom Klick bis zur ersten Bewegung (0,4 s)
    SWING = 30             # Bilder Abbau je Zyklus (3,0 s)

    t = 0.0
    mining_from, mining_until = 0, SWING       # der Klick des Nutzers
    machine.arm(t)
    clicks, ends, last_mining = [], [], False

    for i in range(900):                       # 90 s simuliert
        mining = mining_from <= i < mining_until
        if last_mining and not mining:
            ends.append(t)
        last_mining = mining

        _value, active = meter.feed(scene.frame(mining))
        act = machine.observe(t, active)
        assert act.kind != S.STOP, (act.reason, machine.snapshot())
        if act.kind == S.CLICK:
            clicks.append(t)
            mining_from = i + START_LAG
            mining_until = mining_from + SWING
        t += 1.0 / FPS

    assert len(clicks) >= 8, len(clicks)
    # Jedem beendeten Abbau folgt genau ein Klick, im erwarteten Fenster.
    assert abs(len(clicks) - len(ends)) <= 1, (len(clicks), len(ends))
    lags = [c - e for e, c in zip(ends, clicks) if c > e]
    assert lags, (ends[:5], clicks[:5])
    for lag in lags:
        assert 0.5 <= lag <= 4.5, (lag, lags)
    # Und der Takt ist NICHT konstant -- das ist der ganze Zweck der Streuung.
    assert len(set(round(l, 1) for l in lags)) > 2, lags


# -- Zeitwerte aus der Aufnahme ----------------------------------------------

def test_suggest_timing_measures_swing_and_pause():
    """Aus den gemessenen Strecken muessen Schonfrist und Ruhe-Zaehlung
    fallen -- das ist der Schutz vor der Wachhund-Falle."""
    fps = 10.0
    values = ([0.08] * 30 + [0.002] * 20) * 8        # 3,0 s Schwung / 2,0 s Pause
    cal = C.derive(values)
    timing = C.suggest_timing(values, fps, cal)
    assert timing['median_active_s'] == pytest.approx(3.0, abs=0.2)
    assert timing['median_quiet_s'] == pytest.approx(2.0, abs=0.2)
    # Die Schonfrist MUSS kuerzer sein als die Pause, sonst sieht der Bot
    # nie Ruhe.
    assert 0 < timing['motion_grace_s'] < timing['median_quiet_s']
    assert 2 <= timing['quiet_frames'] <= 10


def test_suggest_timing_survives_a_recording_without_pauses():
    timing = C.suggest_timing([0.08] * 200, 10.0, C.derive([0.08] * 200))
    assert timing['motion_grace_s'] > 0 and timing['quiet_frames'] >= 2
    assert timing['note']


@pytest.mark.parametrize('junk', [None, [], 'kaputt'])
def test_suggest_timing_never_raises(junk):
    timing = C.suggest_timing(junk, 10.0, 0.05)
    assert timing['quiet_frames'] >= 2


def test_runs_splits_a_series_into_streaks():
    active, quiet = C.runs([0.1, 0.1, 0.0, 0.0, 0.0, 0.1], 0.05)
    assert active == [2, 1] and quiet == [3]
    assert C.runs([], 0.05) == ([], [])
