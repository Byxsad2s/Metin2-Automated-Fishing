# -*- coding: utf-8 -*-
"""Zustandsmaschine des Abbau-Bots -- **rein**, ohne Bild, Maus oder Uhr.

Sie bekommt pro Bild nur zwei Wahrheiten gereicht:

    ``active``     -- bewegt sich im Beobachtungsfeld gerade etwas?
    ``vein_ncc``   -- wie gut passt die gemerkte Ader-Vorlage noch? (optional)

und liefert eine Handlung: nichts, ``click`` oder ``stop``. Kein ``cv2``, kein
``pydirectinput``, keine ``time``-Aufrufe ausser ueber die injizierte Uhr ->
der komplette Ablauf ist ohne laufendes Spiel testbar, und eine Aufnahme laesst
sich offline durch dieselbe Maschine schicken (``tools_mining/replay.py``).

DER ABLAUF, IN WORTEN
---------------------
Der Nutzer klickt die Ader einmal selbst an und schaltet scharf. Ab da:

    SWINGING  Die Figur haut auf die Ader. Solange sich etwas bewegt,
              passiert nichts.
              -> Wird es ``quiet_frames`` Bilder lang ruhig, ist der Abbau
                 vorbei: Wartezeit ziehen, nach COOLDOWN.
    COOLDOWN  Absichtlich nichts tun, 1-3 s (einstellbar, gestreut).
              -> Faengt die Bewegung doch wieder an, war es nur eine Luecke in
                 der Animation: zurueck nach SWINGING, ohne Klick.
              -> Ist die Wartezeit um: Ader pruefen, klicken, SWINGING.
    STOPPED   Endzustand mit Grund (Ader weg / keine Reaktion / Sitzung um /
              vom Nutzer beendet).

DREI SICHERUNGEN, DIE IN VERSCHIEDENE RICHTUNGEN SCHUETZEN
----------------------------------------------------------
* **Wachhund** (``watchdog_s``): kam so lange kein Klick, wird geklickt --
  ungeachtet der Bewegungserkennung. Ein Klick auf eine noch laufende Ader ist
  im Spiel folgenlos; *gar nicht* zu klicken kostet die ganze Sitzung. Der
  Wachhund macht die Lebendigkeit unabhaengig von der Bildqualitaet.
* **Anlauf-Kontrolle** (``motion_grace_s`` / ``max_missed_starts``): nach einem
  Klick MUSS binnen kurzem Bewegung einsetzen. Tut sie das mehrfach nicht,
  klickt der Bot offenbar ins Leere -> Stopp statt Dauerklicken. Das ist
  dieselbe Detect-before-Action-Regel wie in den anderen Modulen.
* **Ader-Pruefung** (``vein_ncc``): sackt die Aehnlichkeit mehrfach in Folge
  unter die Schwelle, ist die Ader erschoepft/verschwunden -> Stopp.
  Standard ist ``strict=False``: dann wird nur protokolliert und weiter
  gearbeitet, weil eine schlecht gewaehlte Vorlage sonst laufend abbricht.

Alle Zeitwerte kommen von ``clock()`` (Default ``time.monotonic``), alle
Ziehungen von ``rng`` -- beides injizierbar, damit Tests deterministisch sind.
"""

import random
import time as _time

# -- Zustaende ---------------------------------------------------------------

IDLE = 'idle'            # nicht scharf
SWINGING = 'swinging'    # Abbau laeuft (oder soll gerade anlaufen)
COOLDOWN = 'cooldown'    # Abbau vorbei, Wartezeit laeuft
STOPPED = 'stopped'      # Endzustand

# -- Handlungen (was der Aufrufer tun soll) ----------------------------------

NOTHING = None
CLICK = 'click'
STOP = 'stop'

# -- Stopp-Gruende (stabile Schluessel fuers Log/i18n) -----------------------

REASON_VEIN_GONE = 'vein_gone'
REASON_NO_RESPONSE = 'no_response'
REASON_SESSION_OVER = 'session_over'
REASON_USER = 'user'

# -- Standardwerte -----------------------------------------------------------

#: Wartefenster vor dem erneuten Klick, in Sekunden. Vom Nutzer vorgegeben:
#: "should repress the ore within 1-3 seconds".
DEFAULT_RECLICK = (1.0, 3.0)

#: So viele ruhige Bilder in Folge gelten als "Abbau vorbei". Bei ~10 Bildern/s
#: sind 4 Bilder ~0,4 s -- lang genug, dass eine kurze Animationsluecke oder
#: ein einzelnes Rausch-Bild nicht schon einen Zyklus ausloest, kurz genug,
#: dass der Klick trotzdem gut in das 1-3-s-Fenster faellt.
DEFAULT_QUIET_FRAMES = 4

#: Spaetestens so lange nach dem letzten Klick wird auf jeden Fall geklickt.
DEFAULT_WATCHDOG_S = 12.0

#: So lange nach einem Klick wird die Ruhe-Zaehlung ausgesetzt: die Figur muss
#: erst ausholen. Ohne diese Schonfrist wuerde der Bot sofort nach dem eigenen
#: Klick erneut "Abbau vorbei" melden.
#:
#: ACHTUNG, die wichtigste Zahl des Moduls: ist sie LAENGER als die echte
#: Pause zwischen zwei Schwuengen, sieht der Bot nie Ruhe und laeuft nur noch
#: ueber den Wachhund -- er klickt dann alle ``watchdog_s`` statt 1-3 s nach
#: dem Ende. Er funktioniert, ist aber um ein Vielfaches langsamer, und der
#: Takt wird dadurch ausgerechnet wieder gleichmaessig. 1,2 s ist ein
#: vorsichtiger Default fuer "die Figur steht bereits an der Ader";
#: ``mining.calibration.suggest_timing`` misst den richtigen Wert aus einer
#: echten Aufnahme.
DEFAULT_MOTION_GRACE_S = 1.2

#: So viele Klicks ohne jede Reaktion, dann Stopp.
DEFAULT_MAX_MISSED_STARTS = 3

#: So viele Ader-Pruefungen unter der Schwelle in Folge, dann Stopp
#: (nur wenn ``vein_strict``).
DEFAULT_MAX_VEIN_MISSES = 4

#: Standard-Schwelle der Ader-Aehnlichkeit (NCC). Bewusst niedrig: die Figur
#: steht beim Abbau VOR der Ader und verdeckt sie teilweise.
DEFAULT_VEIN_NCC_MIN = 0.62


def _f(value, fallback):
    try:
        out = float(value)
    except (TypeError, ValueError):
        return float(fallback)
    return float(fallback) if out != out else out


def _i(value, fallback):
    try:
        return int(value)
    except (TypeError, ValueError):
        return int(fallback)


class Action(object):
    """Was der Aufrufer nach diesem Bild tun soll.

    ``kind`` ist ``None`` (nichts), ``'click'`` oder ``'stop'``. ``reason``
    traegt bei ``'stop'`` einen stabilen Schluessel, bei ``'click'`` den
    Ausloeser (``'cycle'`` = regulaer, ``'watchdog'`` = Notklick).
    """

    __slots__ = ('kind', 'reason', 'detail')

    def __init__(self, kind=NOTHING, reason=None, detail=None):
        self.kind = kind
        self.reason = reason
        self.detail = detail or {}

    def __bool__(self):
        return self.kind is not None

    __nonzero__ = __bool__

    def __repr__(self):                                   # pragma: no cover
        return 'Action(%r, %r)' % (self.kind, self.reason)


_NOTHING = Action()


class MiningMachine(object):
    """Der Abbau-Zyklus als Zustandsmaschine.

    Benutzung::

        m = MiningMachine(pacer=pacer)
        m.arm(now)                       # der Nutzer hat die Ader geklickt
        while ...:
            act = m.observe(now, active, vein_ncc)
            if act.kind == 'click': klicke_die_ader()
            elif act.kind == 'stop': break

    ``observe`` darf beliebig oft je Sekunde gerufen werden; die Maschine
    rechnet in Zeit, nicht in Bildern -- mit einer Ausnahme, der Ruhe-Zaehlung
    (``quiet_frames``), die bewusst in Bildern zaehlt, weil sie ein Filter
    gegen einzelne Rausch-Bilder ist.
    """

    def __init__(self, reclick=DEFAULT_RECLICK,
                 quiet_frames=DEFAULT_QUIET_FRAMES,
                 watchdog_s=DEFAULT_WATCHDOG_S,
                 motion_grace_s=DEFAULT_MOTION_GRACE_S,
                 max_missed_starts=DEFAULT_MAX_MISSED_STARTS,
                 max_vein_misses=DEFAULT_MAX_VEIN_MISSES,
                 vein_ncc_min=DEFAULT_VEIN_NCC_MIN, vein_strict=False,
                 pacer=None, rng=None, clock=None):
        self._rng = rng or random.Random()
        self._clock = clock or _time.monotonic
        self.pacer = pacer

        low = _f(reclick[0] if reclick else DEFAULT_RECLICK[0],
                 DEFAULT_RECLICK[0])
        high = _f(reclick[1] if reclick else DEFAULT_RECLICK[1],
                  DEFAULT_RECLICK[1])
        if low < 0:
            low = 0.0
        if high < low:
            low, high = high, low
        self.reclick = (low, high)

        self.quiet_frames = max(1, _i(quiet_frames, DEFAULT_QUIET_FRAMES))
        self.watchdog_s = max(0.0, _f(watchdog_s, DEFAULT_WATCHDOG_S))
        self.motion_grace_s = max(0.0, _f(motion_grace_s,
                                          DEFAULT_MOTION_GRACE_S))
        self.max_missed_starts = max(1, _i(max_missed_starts,
                                           DEFAULT_MAX_MISSED_STARTS))
        self.max_vein_misses = max(1, _i(max_vein_misses,
                                         DEFAULT_MAX_VEIN_MISSES))
        self.vein_ncc_min = _f(vein_ncc_min, DEFAULT_VEIN_NCC_MIN)
        self.vein_strict = bool(vein_strict)

        self.state = IDLE
        self.stop_reason = None
        self.clicks = 0
        self.cycles = 0
        #: Wie oft die Bewegung waehrend der Wartezeit WIEDER anfing, sodass
        #: der faellige Klick entfiel. Im Betrieb ein gutes Zeichen (der Bot
        #: hat eine Animationsluecke richtig als solche erkannt). Beim
        #: Offline-Replay dagegen der Hinweis, dass die aufgezeichneten Pausen
        #: kuerzer waren als das eingestellte Nachklick-Fenster.
        self.resumed = 0
        self.missed_starts = 0
        self.vein_misses = 0
        self.last_vein_ncc = None

        self._quiet_run = 0
        self._last_click_at = 0.0
        self._resume_at = 0.0
        self._saw_motion_since_click = False
        self._armed_at = 0.0

    # -- Steuerung ----------------------------------------------------------

    def arm(self, now=None):
        """Scharf schalten. Der Nutzer hat die Ader gerade selbst angeklickt.

        Der eigene Klick des Nutzers zaehlt als Zyklus-Start: die Maschine geht
        direkt nach SWINGING und gewaehrt die Anlauf-Schonfrist. Sie klickt
        also NICHT sofort hinterher.
        """
        t = self._now(now)
        self.state = SWINGING
        self.stop_reason = None
        self._quiet_run = 0
        self._last_click_at = t
        self._armed_at = t
        self._saw_motion_since_click = False
        self.missed_starts = 0
        self.vein_misses = 0
        return self.state

    def stop(self, reason=REASON_USER):
        """Von aussen beenden (F6, Fenster weg, Nutzer)."""
        self.state = STOPPED
        self.stop_reason = reason
        return Action(STOP, reason)

    @property
    def running(self):
        return self.state in (SWINGING, COOLDOWN)

    # -- Kern ---------------------------------------------------------------

    def observe(self, now=None, active=False, vein_ncc=None):
        """Ein Bild verarbeiten. Liefert die faellige :class:`Action`."""
        if self.state in (IDLE, STOPPED):
            return _NOTHING
        t = self._now(now)

        if vein_ncc is not None:
            self.last_vein_ncc = float(vein_ncc)

        # Sitzungsbudget zuerst: es soll auch dann greifen, wenn gerade
        # gehackt wird -- aber erst NACH dem laufenden Schwung, deshalb nur
        # im ruhigen Zustand pruefen (nie mitten im Abbau abwuergen).
        if self.pacer is not None and self.state == COOLDOWN:
            try:
                if self.pacer.session_over():
                    return self.stop(REASON_SESSION_OVER)
            except Exception:
                pass

        if bool(active):
            if not self._saw_motion_since_click:
                self._saw_motion_since_click = True
                # Der Klick HAT gewirkt -> die Anlauf-Kontrolle beginnt wieder
                # bei null. Sie zaehlt bewusst nur AUFEINANDERFOLGENDE
                # Fehlversuche: ueber eine lange Sitzung sammeln sich sonst
                # drei ueber Stunden verstreute Ausrutscher an und halten
                # einen voellig gesunden Lauf an.
                self.missed_starts = 0

        if self.state == SWINGING:
            return self._tick_swinging(t, bool(active))
        return self._tick_cooldown(t, bool(active))

    # -- Zustaende ----------------------------------------------------------

    def _tick_swinging(self, t, active):
        grace = (t - self._last_click_at) < self.motion_grace_s

        if active:
            self._quiet_run = 0
        elif grace:
            # Schonfrist: die Figur laeuft evtl. noch zur Ader. Nicht zaehlen.
            self._quiet_run = 0
        else:
            self._quiet_run += 1

        # Kam nach dem Klick ueberhaupt nie Bewegung? Dann ging der Klick ins
        # Leere -- das ist der Fall, der zum Stopp fuehren MUSS, weil er sich
        # sonst endlos wiederholt.
        if (not grace) and (not self._saw_motion_since_click):
            self.missed_starts += 1
            self._saw_motion_since_click = True    # nur einmal je Klick zaehlen
            if self.missed_starts >= self.max_missed_starts:
                return self.stop(REASON_NO_RESPONSE)

        if self._quiet_run >= self.quiet_frames:
            self.cycles += 1
            self._enter_cooldown(t)
            return _NOTHING

        if self._watchdog_due(t):
            return self._emit_click(t, 'watchdog')
        return _NOTHING

    def _tick_cooldown(self, t, active):
        if active:
            # Der Abbau ging doch weiter (Animationsluecke, Nachschwung).
            # Zurueck ohne Klick -- so entsteht kein Doppelbefehl.
            self.state = SWINGING
            self._quiet_run = 0
            self.resumed += 1
            return _NOTHING

        if t < self._resume_at:
            if self._watchdog_due(t):
                return self._emit_click(t, 'watchdog')
            return _NOTHING

        # Wartezeit um -> vor dem Klick die Ader pruefen.
        if self.last_vein_ncc is not None:
            if self.last_vein_ncc < self.vein_ncc_min:
                self.vein_misses += 1
                if self.vein_strict and self.vein_misses >= self.max_vein_misses:
                    return self.stop(REASON_VEIN_GONE)
            else:
                self.vein_misses = 0

        return self._emit_click(t, 'cycle')

    # -- Hilfen -------------------------------------------------------------

    def _enter_cooldown(self, t):
        self.state = COOLDOWN
        self._resume_at = t + self.draw_delay()

    def draw_delay(self):
        """Wartezeit bis zum naechsten Klick ziehen.

        Grundwert ist eine Gleichverteilung im vom Nutzer gesetzten Fenster
        (1-3 s). Ist ein :class:`pacing.Pacer` verdrahtet, laeuft der Wert
        zusaetzlich durch dessen Takt-Streuung und Mikropausen -- das ist der
        Teil, der die Aktionsabstaende ueber Stunden unregelmaessig macht.
        Wirft nie: ohne Pacer bleibt es bei der reinen Ziehung.
        """
        try:
            base = self._rng.uniform(self.reclick[0], self.reclick[1])
        except Exception:
            base = DEFAULT_RECLICK[0]
        if self.pacer is None:
            return base
        try:
            return max(0.0, float(self.pacer.step_delay(base)))
        except Exception:
            return base

    def _watchdog_due(self, t):
        if self.watchdog_s <= 0:
            return False
        return (t - self._last_click_at) >= self.watchdog_s

    def _emit_click(self, t, trigger):
        self.state = SWINGING
        self.clicks += 1
        self._last_click_at = t
        self._quiet_run = 0
        self._saw_motion_since_click = False
        return Action(CLICK, trigger,
                      {'clicks': self.clicks, 'cycles': self.cycles,
                       'vein_ncc': self.last_vein_ncc})

    def _now(self, now):
        if now is not None:
            return _f(now, 0.0)
        try:
            return float(self._clock())
        except Exception:                              # pragma: no cover
            return 0.0

    # -- Diagnose -----------------------------------------------------------

    def snapshot(self):
        """Zustand als flaches dict -- fuers JSONL-Protokoll und die GUI."""
        return {
            'state': self.state,
            'clicks': self.clicks,
            'cycles': self.cycles,
            'resumed': self.resumed,
            'missed_starts': self.missed_starts,
            'vein_misses': self.vein_misses,
            'vein_ncc': (round(self.last_vein_ncc, 4)
                         if self.last_vein_ncc is not None else None),
            'stop_reason': self.stop_reason,
        }

    def describe(self):
        """Einzeiler fuers Log beim Start -- was ist eingestellt?"""
        parts = ['Nachklick %.1f-%.1f s' % self.reclick,
                 'Ruhe %d Bilder' % self.quiet_frames,
                 'Anlauf %.1f s' % self.motion_grace_s]
        if self.watchdog_s > 0:
            parts.append('Wachhund %.0f s' % self.watchdog_s)
        parts.append('Ader-Pruefung %s (NCC %.2f)'
                     % ('hart' if self.vein_strict else 'weich',
                        self.vein_ncc_min))
        if self.pacer is not None:
            try:
                parts.append(self.pacer.describe())
            except Exception:
                pass
        return ', '.join(parts)


def from_config(cfg, pacer=None, rng=None, clock=None):
    """Baut eine :class:`MiningMachine` aus dem ``mining``-Configabschnitt.

    Unbekannte/kaputte Werte fallen einzeln auf ihren Default zurueck -- eine
    verkonfigurierte Zahl darf den Start nie verhindern.
    """
    cfg = cfg or {}
    return MiningMachine(
        reclick=(cfg.get('reclick_min_s', DEFAULT_RECLICK[0]),
                 cfg.get('reclick_max_s', DEFAULT_RECLICK[1])),
        quiet_frames=cfg.get('quiet_frames', DEFAULT_QUIET_FRAMES),
        watchdog_s=cfg.get('watchdog_s', DEFAULT_WATCHDOG_S),
        motion_grace_s=cfg.get('motion_grace_s', DEFAULT_MOTION_GRACE_S),
        max_missed_starts=cfg.get('max_missed_starts',
                                  DEFAULT_MAX_MISSED_STARTS),
        max_vein_misses=cfg.get('max_vein_misses', DEFAULT_MAX_VEIN_MISSES),
        vein_ncc_min=cfg.get('vein_ncc_min', DEFAULT_VEIN_NCC_MIN),
        vein_strict=cfg.get('vein_strict', False),
        pacer=pacer, rng=rng, clock=clock)
