# -*- coding: utf-8 -*-
"""Live-Verdrahtung des Abbau-Bots: Capture, Klick, Protokoll.

Hier -- und NUR hier -- treffen sich Fenster, Maus und die reine Logik aus
:mod:`mining`. Der Aufbau spiegelt ``interface.seher_runner``: alles Schwere
ist injizierbar, damit der Ablauf auch ohne laufendes Spiel getestet werden
kann; das echte Anklicken bleibt LIVE-only.

ABLAUF
------
1. ``MiningRunner.arm_by_click()`` -- der Nutzer klickt seine Ader **selbst**
   an (so hat er es verlangt). Wir hoeren nur zu: ``GetAsyncKeyState`` +
   ``GetCursorPos``, aufgeloest ueber ``WindowFromPoint`` -- exakt die
   Technik aus :mod:`window_mark`, also reine ``user32``-Lesezugriffe.
   Der geklickte Punkt wird zum Anker, der Ausschnitt dort zur Ader-Vorlage.
2. ``tick()`` je Bild: Bewegung messen, gelegentlich die Ader nachpruefen,
   die Zustandsmaschine fragen, und wenn sie es sagt: klicken.
3. Stopp ueber ``StopSignal`` (F6 wie ueberall), Sitzungsbudget oder eine der
   Sicherungen aus :mod:`mining.state`.

EINGABE-SEAM
------------
``set_input_backend()`` wie in allen anderen Modulen: Default ist das echte
``pydirectinput``; der Multiclient-Worker schiebt stattdessen den
Lease-Shim herein. Ohne diesen Seam waere das Modul nicht multiclient-faehig
und der Tripwire-Test ``test_no_direct_input`` wuerde anschlagen.
"""

import json
import os
import time

import human_mouse
from mining import calibration as MC
from mining import detect as MD
from mining import geometry as MG
from mining import state as MS

try:                                   # pragma: no cover - Windows-only
    import pydirectinput as _default_input
except Exception:                      # pragma: no cover
    _default_input = None

_input = _default_input


def set_input_backend(backend):
    """Eingabe-Treiber setzen (Multiclient-Lease-Shim oder ``pydirectinput``)."""
    global _input
    _input = backend
    return _input


def get_input_backend():
    return _input


#: Wie oft die Ader-Vorlage nachgeprueft wird (jedes N-te Bild). Die Suche ist
#: deutlich teurer als eine Bilddifferenz und muss nicht bei jedem Bild laufen:
#: eine Ader verschwindet nicht binnen 300 ms, und die Pruefung zaehlt ohnehin
#: erst beim naechsten Klick.
VEIN_CHECK_EVERY = 6

#: Ziel-Bildrate der Schleife. Hoeher bringt nichts (die Wartezeit ist 1-3 s),
#: kostet aber CPU, die der Spiel-Client besser gebrauchen kann.
DEFAULT_FPS = 10.0

#: Streuradius des Klicks in Pixeln bei Referenz-Hoehe 600. Wird mit der
#: Client-Hoehe skaliert. Eine Ader ist ein grosses Ziel -- hier ist Streuung
#: (anders als beim 45x17-"Ja"-Knopf des Puzzles) risikolos und sinnvoll.
CLICK_JITTER_PX_AT_600 = 5


def _now():
    return time.monotonic()


class MiningRunner(object):
    """Ein Abbau-Lauf an genau einer Ader.

    :param wincap: ``windowcapture.WindowCapture`` (oder ein Doppel mit
        ``get_screenshot()``, ``w``/``h`` und ``get_screen_position()``).
    :param cfg: der ``mining``-Abschnitt der Config.
    :param pacer: optionaler :class:`pacing.Pacer` (Takt-Streuung, Sitzung).
    :param stop_signal: :class:`stop_signal.StopSignal` (F6).
    :param log_path: JSONL-Protokoll; ``None`` = nicht protokollieren.
    """

    def __init__(self, wincap, cfg=None, pacer=None, stop_signal=None,
                 log_path=None, clock=None, rng=None, input_backend=None):
        self.wincap = wincap
        self.cfg = dict(cfg or {})
        self.pacer = pacer
        self.stop_signal = stop_signal
        self.clock = clock or _now
        self.rng = rng
        self._input = input_backend
        self.log_path = log_path

        self.anchor = None                # Fenster-Koordinaten der Ader
        self.anchor_frac = None           # dieselbe Stelle als Bruchteil
        self.client_size = self._client_size()
        self.meter = None
        self.vein = None
        self.machine = MS.from_config(self.cfg, pacer=pacer, rng=rng,
                                      clock=self.clock)
        self.frames = 0
        self.started_at = None
        self.last_error = None
        self._vein_learned = False

    # -- Eingabe ------------------------------------------------------------

    @property
    def input(self):
        return self._input if self._input is not None else _input

    # -- Aufbau -------------------------------------------------------------

    def _client_size(self):
        try:
            return (int(self.wincap.w), int(self.wincap.h))
        except Exception:
            return (800, 600)

    def set_anchor(self, point_in_window, screenshot=None):
        """Ader festlegen (Fenster-Koordinaten) und die Erkennung aufbauen.

        ``screenshot`` sollte das Bild sein, in dem die Ader noch FREI zu sehen
        ist -- also der Moment unmittelbar vor/bei dem Klick des Nutzers. Aus
        ihm wird die erste Ader-Vorlage geschnitten.
        """
        self.client_size = self._client_size()
        self.anchor = (int(point_in_window[0]), int(point_in_window[1]))
        self.anchor_frac = MG.to_fraction(self.anchor, self.client_size)
        self.meter, self.vein = MD.build(self.anchor, self.client_size,
                                         self.cfg)
        self._vein_learned = False
        if screenshot is not None:
            self.vein.add_from(screenshot,
                               MG.anchor_box(self.anchor, self.client_size))
        return self.anchor

    def restore_anchor(self, frac):
        """Gespeicherten Anker (Bruchteil) auf die aktuelle Groesse umrechnen.

        Das ist der Pfad nach einem Aufloesungswechsel: der Punkt sitzt danach
        ungefaehr richtig. Eine Ader-Vorlage gibt es dabei NICHT -- die muss
        neu gegriffen werden, sonst prueft der Bot gegen ein Bild aus einer
        anderen Aufloesung.
        """
        self.client_size = self._client_size()
        return self.set_anchor(MG.from_fraction(frac, self.client_size))

    def arm(self, screenshot=None):
        """Scharf schalten (der Nutzer hat gerade geklickt)."""
        if self.anchor is None:
            raise ValueError('arm(): kein Anker gesetzt -- erst set_anchor()')
        if screenshot is not None and self.vein is not None \
                and not self.vein.refs:
            self.vein.add_from(screenshot,
                               MG.anchor_box(self.anchor, self.client_size))
        self.started_at = self.clock()
        self.machine.arm(self.started_at)
        self._log('arm', anchor=list(self.anchor),
                  anchor_frac=[round(v, 4) for v in (self.anchor_frac or ())],
                  client=list(self.client_size),
                  setup=self.machine.describe(),
                  geometry=MG.describe(self.anchor, self.client_size))
        return self.machine.state

    # -- Schleife -----------------------------------------------------------

    def tick(self, screenshot=None):
        """Ein Bild verarbeiten. Liefert die ausgefuehrte :class:`MS.Action`.

        Wirft nie: ein Fehler beim Greifen des Bildes wird protokolliert und
        als "nichts passiert" behandelt -- ein einzelnes verlorenes Bild darf
        keinen Lauf beenden, und der Wachhund faengt eine laengere Stoerung.
        """
        if not self.machine.running:
            return MS.Action()
        if self.stop_signal is not None:
            try:
                if self.stop_signal.stopped():
                    return self._finish(self.machine.stop(MS.REASON_USER))
            except Exception:
                pass

        try:
            frame = screenshot if screenshot is not None \
                else self.wincap.get_screenshot()
        except Exception as exc:
            self.last_error = exc
            self._log('capture_error', error=str(exc))
            return MS.Action()

        self.frames += 1
        value, active = self.meter.feed(frame)

        ncc = None
        if self.vein is not None and self.vein.ready \
                and self.frames % VEIN_CHECK_EVERY == 0:
            ncc, _center = self.vein.score(frame)

        # Die verdeckte Ansicht EINMAL dazulernen, wenn wir sicher sind, dass
        # die Ader noch da ist: naemlich waehrend gehackt wird. Danach ist die
        # Ader-Pruefung auch dann belastbar, wenn die Figur davorsteht.
        if (active and not self._vein_learned and self.vein is not None
                and self.machine.cycles >= 1):
            if self.vein.learn(frame, MG.anchor_box(self.anchor,
                                                    self.client_size)):
                self._vein_learned = True
                self._log('vein_learned')

        act = self.machine.observe(self.clock(), active, ncc)

        if act.kind == MS.CLICK:
            self._do_click(act, value)
        elif act.kind == MS.STOP:
            return self._finish(act)
        return act

    def run(self, max_seconds=0, sleep=None, fps=DEFAULT_FPS):
        """Blocking-Schleife bis Stopp. Liefert den Stopp-Grund.

        Fuer den GUI-Betrieb ist ``tick()`` in der bestehenden Tick-Schleife
        die bessere Wahl (nicht blockierend, F6 bleibt scharf). ``run()`` ist
        fuer den eigenstaendigen Konsolen-Start (``mining_cli.py``) da.
        """
        sleep = sleep or time.sleep
        period = 1.0 / max(1.0, float(fps))
        deadline = (self.clock() + max_seconds) if max_seconds else None
        while self.machine.running:
            started = self.clock()
            self.tick()
            if deadline is not None and self.clock() >= deadline:
                self._finish(self.machine.stop(MS.REASON_SESSION_OVER))
                break
            rest = period - (self.clock() - started)
            if rest > 0:
                if self.stop_signal is not None:
                    try:
                        self.stop_signal.wait(rest)
                        continue
                    except Exception:
                        pass
                sleep(rest)
        return self.machine.stop_reason

    # -- Aktionen -----------------------------------------------------------

    def click_point(self):
        """Bildschirm-Koordinaten des naechsten Klicks (inkl. Streuung)."""
        radius = self.cfg.get('click_jitter_px')
        if radius is None:
            radius = max(1, int(round(CLICK_JITTER_PX_AT_600
                                      * self.client_size[1] / 600.0)))
        x, y = human_mouse.scatter_target(self.anchor[0], self.anchor[1],
                                          int(radius), self.rng)
        # Innerhalb des Fensters bleiben -- ein gestreuter Klick darf nie
        # daneben, auf den Desktop oder in ein anderes Fenster gehen.
        x, y, _w, _h = MG.clamp_rect((x, y, 1, 1), self.client_size)
        try:
            return self.wincap.get_screen_position((x, y))
        except Exception:
            return (x, y)

    def _do_click(self, act, value):
        point = self.click_point()
        inp = self.input
        try:
            if inp is None:
                raise RuntimeError('kein Eingabe-Treiber gesetzt')
            if str(self.cfg.get('mouse_path', 'jump')).lower() == 'arc':
                human_mouse.click(inp, point[0], point[1], jitter_px=0,
                                  rng=self.rng)
            else:
                # Direktsprung -- die 2026-06 getroffene Entscheidung:
                # Tempo vor Bewegungsmuster. Gestreut wird der ZIELPUNKT
                # (click_point), unregelmaessig ist der TAKT (Pacer); was
                # ueber die Leitung geht, ist ohnehin nur Aktion + Zeitpunkt.
                inp.moveTo(point[0], point[1])
                inp.click(button='left')
        except Exception as exc:
            self.last_error = exc
            self._log('click_error', error=str(exc), point=list(point))
            return False
        self._log('click', trigger=act.reason, point=list(point),
                  activity=round(float(value), 5), **self.machine.snapshot())
        return True

    def _finish(self, act):
        self._log('stop', reason=act.reason, frames=self.frames,
                  seconds=round((self.clock() - (self.started_at or 0)), 1),
                  **self.machine.snapshot())
        return act

    # -- Protokoll ----------------------------------------------------------

    def _log(self, event, **fields):
        if not self.log_path:
            return
        row = {'t': round(time.time(), 3), 'event': event}
        row.update(fields)
        try:
            with open(self.log_path, 'a', encoding='utf-8') as fh:
                fh.write(json.dumps(row, ensure_ascii=False) + '\n')
        except Exception:
            pass

    def stats(self):
        snap = self.machine.snapshot()
        snap.update({'frames': self.frames,
                     'anchor': list(self.anchor) if self.anchor else None,
                     'client': list(self.client_size),
                     'activity': round(self.meter.last_value, 5)
                     if self.meter else 0.0,
                     'threshold': round(self.meter.threshold, 5)
                     if self.meter else 0.0})
        return snap


# -- Scharfschalten per Nutzer-Klick -----------------------------------------

class ArmByClick(object):
    """Wartet auf den EIGENEN Klick des Nutzers auf die Ader.

    Reiner Stepper wie ``window_mark.ClickCapture``: die GUI (oder die
    Konsolen-Schleife) fuettert ihn mit dem aktuellen Tastenzustand und der
    Cursorposition. Er meldet den Klick erst, nachdem die Taste einmal
    losgelassen war -- sonst wuerde der Klick auf den "Scharf"-Knopf selbst
    schon als Ader-Klick durchgehen.

    Bewusst KEIN globaler Tastatur-/Maus-Hook: Polling ueber
    ``GetAsyncKeyState`` ist derselbe rein lesende ``user32``-Zugriff, den das
    Projekt schon fuer die Fenster-Markierung benutzt.
    """

    IDLE = 'idle'
    ARMED = 'armed'
    CAPTURED = 'captured'
    CANCELLED = 'cancelled'

    def __init__(self, window_rect_fn, valid_fn=None):
        """:param window_rect_fn: ``() -> (left, top, right, bottom)`` des
        Client-Bereichs auf dem Bildschirm -- damit ein Klick ausserhalb des
        Spielfensters ignoriert wird.
        """
        self._rect = window_rect_fn
        self._valid = valid_fn
        self.state = self.IDLE
        self.point = None              # Fenster-Koordinaten
        self.screen_point = None
        self._clean = False

    def arm(self):
        self.state = self.ARMED
        self.point = None
        self.screen_point = None
        self._clean = False
        return self.state

    def cancel(self):
        self.state = self.CANCELLED
        return self.state

    def step(self, left_down, cursor_pos):
        if self.state != self.ARMED:
            return self.state
        if not left_down:
            self._clean = True
            return self.state
        if not self._clean:
            return self.state
        try:
            left, top, right, bottom = self._rect()
            x, y = int(cursor_pos[0]), int(cursor_pos[1])
        except Exception:
            self._clean = False
            return self.state
        if not (left <= x < right and top <= y < bottom):
            self._clean = False        # Klick ausserhalb -> weiter warten
            return self.state
        if self._valid is not None:
            try:
                if not self._valid():
                    self._clean = False
                    return self.state
            except Exception:
                pass
        self.screen_point = (x, y)
        self.point = (x - left, y - top)
        self.state = self.CAPTURED
        return self.state


def window_client_rect(wincap):
    """``(left, top, right, bottom)`` des Client-Bereichs auf dem Bildschirm."""
    left, top = wincap.offset_x, wincap.offset_y
    return (left, top, left + wincap.w, top + wincap.h)


# -- Kalibrierung aus einer Aufnahme -----------------------------------------

def apply_calibration(cfg, cal, fps=DEFAULT_FPS, values=None):
    """Kalibrierungs-Ergebnis in einen ``mining``-Configabschnitt schreiben.

    Gesetzt werden nur die GEMESSENEN Groessen -- Bewegungsschwelle,
    Ruhe-Zaehlung und Anlauf-Schonfrist. Alles, was der Nutzer eingestellt hat
    (Nachklick-Fenster, Wachhund, Ader-Pruefung), bleibt unberuehrt.

    Werden die Rohwerte (``values``) mitgegeben, kommen Ruhe-Zaehlung und
    Schonfrist aus den tatsaechlich gemessenen Schwung-/Pausenlaengen statt
    aus einer Faustformel -- das ist der Unterschied zwischen "klickt 1-3 s
    nach dem Ende" und "klickt nur noch ueber den Wachhund".
    """
    out = dict(cfg or {})
    out['activity_threshold'] = round(cal.threshold, 5)
    meta = {'quiet_mean': round(cal.quiet_mean, 5),
            'active_mean': round(cal.active_mean, 5),
            'separation': round(cal.separation, 5),
            'samples': cal.samples, 'fps': round(float(fps), 2),
            'ok': bool(cal.ok)}
    if values:
        timing = MC.suggest_timing(values, fps, cal)
        out['quiet_frames'] = timing['quiet_frames']
        out['motion_grace_s'] = timing['motion_grace_s']
        meta['median_active_s'] = timing['median_active_s']
        meta['median_quiet_s'] = timing['median_quiet_s']
        if timing.get('note'):
            meta['timing_note'] = timing['note']
    else:
        out['quiet_frames'] = MC.suggest_quiet_frames(None, fps, cal)
    out['calibrated'] = meta
    return out


def load_values(path):
    """Bewegungsmasse aus einer Aufnahme-JSONL lesen. Wirft nie."""
    values = []
    try:
        with open(path, 'r', encoding='utf-8') as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except Exception:
                    continue
                if isinstance(row, dict) and 'activity' in row:
                    values.append(row['activity'])
    except Exception:
        return values
    return values


def default_log_path(name='mining'):
    """Protokollpfad im Datenordner (fuer die EXE) oder neben dem Skript."""
    try:
        from interface.config.paths import data_dir
        base = data_dir()
    except Exception:
        base = os.path.abspath('.')
    try:
        os.makedirs(base, exist_ok=True)
    except Exception:
        base = os.path.abspath('.')
    return os.path.join(base, '%s_%s.jsonl'
                        % (name, time.strftime('%Y%m%d_%H%M%S')))
