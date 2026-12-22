# -*- coding: utf-8 -*-
"""Takt-Randomisierung: kein Metronom, sondern ein unregelmaessiger Rhythmus.

WARUM
-----
Die menschlichere Mausbahn (``human_mouse``) beantwortet die falsche Frage. Was
ueber die Leitung geht, sind nicht die Pixel, ueber die der Cursor gefahren ist,
sondern **Aktionen und ihre Zeitpunkte**: Box geklickt, Ja bestaetigt, Stein
gesetzt. Wie der Zeiger dorthin kam, sieht der Server nicht -- WANN es passiert,
sehr wohl.

Und genau da war der Bot bisher perfekt gleichmaessig: ``step_delay`` ist ein
fester Wert, jede Aktion folgte der vorigen im exakt selben Abstand. Ueber
Stunden ergibt das eine Aktionsdichte, die keine Hand erzeugt.

Dieses Modul streut deshalb die ZEIT, nicht den Ort:

* **Takt-Jitter** -- jede Wartezeit wird einzeln um denselben Mittelwert
  gewuerfelt (Standard +-35 %). Kostet im Mittel nichts: was eine Aktion
  laenger dauert, holt die naechste wieder herein.
* **Mikropausen** -- alle 15 bis 40 Aktionen einmal 0,4-2 s zusaetzlich, wie
  ein kurzes Aufschauen. Kostet ein paar Prozent.
* **Sitzungslaenge** -- optionale Obergrenze mit Streuung, die den Lauf nach
  dem naechsten fertigen Brett sauber beendet (nie mitten im Brett).

KEINE PAUSE ZWISCHEN DEN BRETTERN (entfernt in 1.6.19)
------------------------------------------------------
1.6.17 hatte hier zusaetzlich eine Pause von 20-90 s nach jedem geloesten
Brett. Sie ist wieder raus, weil sie mit dem Selbststart des Puzzles kollidiert:
nach dem Abholen der Belohnung schliesst das Spiel das Brett, und ``runHack``
prueft die Brett-Region VOR der Zustandsmaschine. Waehrend der Pause sah der Bot
also "kein Brett", hielt das fuer einen Fehler, versuchte das Spiel neu zu
oeffnen -- und stoppte nach drei Fehlversuchen sauber, aber eben: er stoppte.
Von aussen sah das aus, als bliebe der Bot nach jedem geloesten Puzzle stehen.

Eine Pause an dieser Stelle muesste die Brett-Pruefung mit stilllegen. Solange
das nicht gebaut ist, gibt es hier keine Pause -- ein halb funktionierender
Schalter ist schlechter als keiner.

EHRLICHE EINORDNUNG
-------------------
Das macht den Bot **unauffaelliger**, nicht **unsichtbar**. Wer neun Stunden am
selben Fleck steht, faellt einem Mitspieler auf, egal wie der Takt aussieht --
und das ist in der Praxis der haeufigste Weg zu einer Meldung. Die Pausen hier
helfen gegen maschinelle Auswertung von Aktionsabstaenden, gegen sonst nichts.

DISZIPLIN
---------
* Wirft NIE. Jeder Fehlerpfad liefert die unveraenderte Basiszeit zurueck.
* Keine Importe ausser Standardbibliothek -> headless testbar.
* **Blockiert nicht.** Jede Pause wird als Wartezeit an die bestehende
  Zustandsmaschine zurueckgegeben (``time() - timer_action > delay``), nicht
  als ``sleep`` -- sonst waere der STOP-Knopf fuer die Dauer der Pause taub.
* ``rng`` und ``clock`` sind injizierbar -> deterministisch testbar.
"""

import random
import time as _time


#: Standard-Streuung der Wartezeit je Aktion, in Prozent des Basiswerts.
#: 35 % heisst: aus 0,10 s wird eine Zahl zwischen 0,065 und 0,135 s. Der
#: Mittelwert bleibt der Basiswert -> kein Durchsatzverlust.
DEFAULT_JITTER_PCT = 35

#: Nach so vielen Aktionen kommt eine Mikropause (gleichverteilt gezogen).
DEFAULT_MICRO_EVERY = (15, 40)

#: Laenge einer Mikropause in Sekunden.
DEFAULT_MICRO_SECONDS = (0.4, 2.0)

#: Streuung der Sitzungslaenge in Prozent (nur wirksam mit session_minutes>0).
DEFAULT_SESSION_JITTER_PCT = 20

#: Obergrenze fuer eine einzelne gezogene Wartezeit. Schutz vor einer
#: verkonfigurierten Zahl, die den Bot faktisch anhaelt.
MAX_DELAY_S = 600.0


def _pair(value, fallback):
    """``(min, max)`` aus beliebiger Eingabe -- defensiv und immer sortiert."""
    try:
        low, high = float(value[0]), float(value[1])
    except Exception:
        return (float(fallback[0]), float(fallback[1]))
    if low < 0:
        low = 0.0
    if high < low:
        low, high = high, low
    return (low, high)


class Pacer:
    """Zieht Wartezeiten. Haelt den Zaehlerstand, sonst keinen Zustand.

    Der Aufrufer fragt vor jeder Aktion ``step_delay(basis)`` und bekommt die
    Zeit, die diesmal vergehen soll. ``session_over()`` sagt, ob das optionale
    Zeitbudget aufgebraucht ist.
    """

    def __init__(self, jitter_pct=DEFAULT_JITTER_PCT, micro_pause=True,
                 micro_every=DEFAULT_MICRO_EVERY,
                 micro_seconds=DEFAULT_MICRO_SECONDS,
                 session_minutes=0,
                 session_jitter_pct=DEFAULT_SESSION_JITTER_PCT,
                 rng=None, clock=None):
        self._rng = rng or random.Random()
        self._clock = clock or _time.time
        try:
            self.jitter = max(0.0, min(80.0, float(jitter_pct))) / 100.0
        except Exception:
            self.jitter = DEFAULT_JITTER_PCT / 100.0
        self.micro_pause = bool(micro_pause)
        self.micro_every = _pair(micro_every, DEFAULT_MICRO_EVERY)
        self.micro_seconds = _pair(micro_seconds, DEFAULT_MICRO_SECONDS)
        self._actions = 0
        self._next_micro = self._draw_micro_countdown()

        # Sitzungsbudget: 0 = aus. Die Streuung wird EINMAL beim Bau gezogen,
        # damit nicht jeder Lauf exakt nach derselben Minutenzahl endet.
        try:
            minutes = max(0.0, float(session_minutes))
        except Exception:
            minutes = 0.0
        if minutes > 0:
            try:
                spread = max(0.0, min(80.0, float(session_jitter_pct))) / 100.0
            except Exception:
                spread = DEFAULT_SESSION_JITTER_PCT / 100.0
            factor = 1.0 + self._rng.uniform(-spread, spread)
            self.session_seconds = minutes * 60.0 * factor
        else:
            self.session_seconds = 0.0
        self._started_at = self._clock()

    # -- Ziehungen ---------------------------------------------------------

    def _draw_micro_countdown(self):
        low, high = self.micro_every
        return int(self._rng.uniform(max(1.0, low), max(1.0, high)))

    def step_delay(self, base):
        """Wartezeit fuer die naechste Aktion. Wirft nie.

        Enthaelt den Takt-Jitter und gegebenenfalls eine faellige Mikropause.
        Zaehlt die Aktion.
        """
        try:
            value = float(base)
        except Exception:
            return base
        try:
            if self.jitter > 0:
                value *= 1.0 + self._rng.uniform(-self.jitter, self.jitter)

            self._actions += 1
            if self.micro_pause:
                self._next_micro -= 1
                if self._next_micro <= 0:
                    self._next_micro = self._draw_micro_countdown()
                    value += self._rng.uniform(*self.micro_seconds)

            return max(0.0, min(MAX_DELAY_S, value))
        except Exception:
            return float(base)

    def session_over(self):
        """True, sobald das (optionale) Zeitbudget aufgebraucht ist."""
        try:
            if self.session_seconds <= 0:
                return False
            return (self._clock() - self._started_at) >= self.session_seconds
        except Exception:
            return False

    # -- Diagnose ----------------------------------------------------------

    @property
    def actions(self):
        """Anzahl gezogener Wartezeiten (= Aktionen seit Start)."""
        return self._actions

    def describe(self):
        """Einzeiler fuer das Log beim Start -- was ist eigentlich aktiv?"""
        parts = ['Takt +-%d%%' % int(round(self.jitter * 100))]
        if self.micro_pause and self.micro_seconds[1] > 0:
            parts.append('Mikropause %.1f-%.1f s alle %d-%d Aktionen'
                         % (self.micro_seconds[0], self.micro_seconds[1],
                            int(self.micro_every[0]), int(self.micro_every[1])))
        if self.session_seconds > 0:
            parts.append('Sitzung ~%.0f min' % (self.session_seconds / 60.0))
        return ', '.join(parts)


def from_config(puzzle_cfg):
    """Baut einen :class:`Pacer` aus dem ``puzzle``-Abschnitt der Config.

    Ist jede Streuung abgeschaltet (Jitter 0, keine Mikropausen, keine
    Brettpause, kein Sitzungsbudget), wird ``None`` geliefert -> der Bot
    laeuft exakt wie vorher, ohne dass irgendwo eine Zufallszahl gezogen wird.
    """
    try:
        cfg = puzzle_cfg or {}
        jitter = cfg.get('pace_jitter_pct', DEFAULT_JITTER_PCT)
        micro = bool(cfg.get('micro_pause', True))
        micro_every = (cfg.get('micro_pause_every_min',
                               DEFAULT_MICRO_EVERY[0]),
                       cfg.get('micro_pause_every_max',
                               DEFAULT_MICRO_EVERY[1]))
        micro_seconds = (cfg.get('micro_pause_min_s', DEFAULT_MICRO_SECONDS[0]),
                         cfg.get('micro_pause_max_s', DEFAULT_MICRO_SECONDS[1]))
        minutes = cfg.get('session_minutes', 0)

        pacer = Pacer(jitter_pct=jitter, micro_pause=micro,
                      micro_every=micro_every, micro_seconds=micro_seconds,
                      session_minutes=minutes,
                      session_jitter_pct=cfg.get('session_jitter_pct',
                                                 DEFAULT_SESSION_JITTER_PCT))
        if (pacer.jitter <= 0 and not (pacer.micro_pause
                                       and pacer.micro_seconds[1] > 0)
                and pacer.session_seconds <= 0):
            return None
        return pacer
    except Exception:
        return None
