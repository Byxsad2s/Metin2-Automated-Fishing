# -*- coding: utf-8 -*-
"""Menschliche Mausbewegung: eine Hand statt eines Setzbefehls.

WAS SICH GEGENUEBER 1.6.19 AENDERT
----------------------------------
Bis 1.6.19 gab es hier eine einzelne Bezierkurve mit gleichmaessig verteilten
Stuetzpunkten, rund 40-60 ms lang. Das war besser als ein Teleport, aber es
war immer noch eine MASCHINENBAHN: eine glatte Kurve, ein einziger Anlauf,
keine Korrektur, immer dieselbe Dauer-Formel, und am Ende exakt der Zielpixel.

Dieses Modul modelliert stattdessen, was eine Hand tatsaechlich tut. Die vier
Befunde aus der Bewegungsforschung, die den Unterschied ausmachen:

1. **Fitts' Gesetz.** Die Dauer einer Zeigebewegung haengt vom Verhaeltnis
   Weg/Zielgroesse ab, nicht vom Weg allein:  ``MT = a + b * log2(D/W + 1)``.
   Ein 400-px-Sprung auf einen 30-px-Knopf dauert eine halbe Sekunde, nicht
   50 ms. Wer schneller ist als Fitts, ist keine Hand.
2. **Teilbewegungen.** Eine Hand schiesst EINMAL ballistisch los (deckt 85-97 %
   der Strecke) und korrigiert danach ein- bis dreimal kurz nach. Zwischen den
   Teilbewegungen liegen 10-40 ms Ruhe. Genau diese Stufen fehlen einer
   Bezierkurve.
3. **Physiologischer Tremor.** Jede gehaltene Hand zittert mit 8-12 Hz um
   Bruchteile eines Pixels bis wenige Pixel. Auf dem Weg ist das Rauschen
   groesser, am Ziel wird es kleiner (die Hand stabilisiert sich).
4. **Streuung am Ziel.** Ein Mensch trifft nicht den Mittelpunkt, sondern eine
   Wolke um ihn. Die Wolke ist das, was eine Trefferquote < 100 % erzeugt --
   siehe :func:`aim_point`, das die Streuung aus einer GEWOLLTEN Trefferquote
   ausrechnet statt sie zu raten.

Dazu kommt, was ueber eine ganze Sitzung sichtbar wird:

* **Eine Hand pro Sitzung** (:class:`Hand`). Tempo, Zielgenauigkeit, die
  bevorzugte Kruemmungsrichtung, die Neigung zum Ueberschiessen und die
  Klick-Haltedauer werden EINMAL gezogen und bleiben dann stabil. Ein Mensch
  bewegt die Maus nicht jedes Mal anders verteilt -- er hat eine Handschrift.
* **Drift ueber die Zeit.** Das Tempo wandert als langsamer Zufallslauf
  (Muedigkeit, Aufmerksamkeit). Eine ueber Stunden konstante Verteilung ist
  selbst dann verdaechtig, wenn jeder Einzelwert gestreut ist.
* **Ruhe ist nicht Stillstand** (:func:`idle_drift`). Waehrend der Bot wartet,
  steht ein echter Cursor nie exakt still.

PROFILE
-------
``'human'``  volle Simulation (Default). Fitts-Zeiten, Teilbewegungen, Tremor.
``'fast'``   das Verhalten von 1.6.15-1.6.19: eine kurze Bogenbahn, ~40-60 ms.
``'jump'``   Direktsprung wie vor 1.6.15 (ein einziges ``moveTo``).

DISZIPLIN (unveraendert)
------------------------
* Wirft NIE. Jeder Fehlerpfad faellt auf den Direktsprung zurueck.
* Keine Importe ausser Standardbibliothek -> headless testbar.
* ``PAUSE`` des Treibers wird fuer die Dauer der Bahn auf 0 gesetzt und danach
  IMMER restauriert.
* Kennt der Treiber keine ``position()`` (Multiclient-Lease-Backend), gibt es
  keinen Startpunkt und damit keine Bahn -> Direktsprung. Dort ist das richtig:
  ein eigenstaendiges ``moveTo`` bewegt den physischen Cursor gar nicht.
* ``rng`` ist ueberall injizierbar -> deterministisch testbar.
"""

import math
import random
import time


# =====================================================================
# Legacy-Konstanten (1.6.15-1.6.19). Bleiben erhalten, weil das Profil
# 'fast' sie benutzt und Tests sie referenzieren.
# =====================================================================

#: Weglaenge in Pixeln je Zwischenschritt im Profil 'fast'.
PX_PER_STEP = 26.0

#: Schrittzahl-Grenzen im Profil 'fast'.
MIN_STEPS = 4
MAX_STEPS = 16

#: Dauer der 'fast'-Bahn: Grundzeit + entfernungsabhaengiger Anteil.
BASE_DURATION_S = 0.022
DURATION_PER_PX_S = 0.00016
DURATION_JITTER = (0.85, 1.15)

#: Seitliche Auslenkung des Bezier-Kontrollpunkts ('fast').
ARC_MIN, ARC_MAX = 0.04, 0.16

#: Ueberschiessen im Profil 'fast'.
OVERSHOOT_MIN_DIST = 200.0
OVERSHOOT_CHANCE = 0.12
OVERSHOOT_PX = (4, 10)

#: Standard-Streuradius am Ziel. Gilt nur fuer GROSSE Ziele (Brett-Zellen,
#: 32 px). Knoepfe (45x17!) und Mess-Punkte werden exakt angefahren.
DEFAULT_JITTER_PX = 2


# =====================================================================
# Harte Schutzgrenzen. Sie sollen NICHT das Verhalten formen, sondern
# verhindern, dass eine verkonfigurierte Zahl den Bot faktisch anhaelt.
# =====================================================================

#: Hoechstens so viele ``moveTo`` je Bewegung (Summe aller Teilbewegungen).
MAX_POINTS = 190

#: Hoechstdauer einer einzelnen Bewegung in Sekunden.
MAX_DURATION_S = 2.2

#: Unter dieser Weglaenge lohnt keine Bahn -- ein Mensch zuckt dort nur.
TINY_DIST_PX = 3.0


# =====================================================================
# Profile
# =====================================================================

PROFILES = ('human', 'fast', 'jump')

DEFAULT_PROFILE = 'human'

#: Parameter-Baender je Profil. Aus ihnen zieht :class:`Hand` EINMAL ihre
#: festen Werte -- alles hier sind Grenzen fuer die Hand, nicht fuer die
#: einzelne Bewegung.
_PROFILE_BANDS = {
    # Volle Simulation. Die Fitts-Koeffizienten sind die in der Literatur
    # ueblichen Werte fuer eine Maus am Bildschirm: a = 0,05-0,15 s
    # Reaktions-/Anlaufanteil, b = 0,10-0,17 s je Bit Schwierigkeit.
    'human': {
        'fitts_a':      (0.055, 0.125),
        'fitts_b':      (0.100, 0.165),
        'tempo':        (0.86, 1.18),
        'sample_hz':    (62.0, 118.0),
        'tremor_px':    (0.30, 1.05),
        'curve':        (0.030, 0.105),
        'overshoot_p':  (0.10, 0.34),
        'corrections':  (1, 3),
        'primary_frac': (0.84, 0.99),
        # Verweilen zwischen Ankommen und Tastendruck. Der Wert gilt fuer
        # eine GEUEBTE Hand auf einem BEKANNTEN Ziel (der Bot klickt immer
        # dieselben Stellen) -- dort sind es 40-90 ms, nicht die 150-250 ms,
        # die ein Mensch beim ersten Suchen eines Knopfes braucht.
        'dwell_ms':     (25.0, 105.0),
        'hold_ms':      (48.0, 112.0),
        # Zielgenauigkeit der Hand als FAKTOR auf die Streuung. Das Band ist
        # bewusst eng: es geht quadratisch in die Trefferquote ein. Mit
        # 0,93-1,08 landet eine auf 95 % eingestellte Quote je nach Hand
        # zwischen rund 92 % und 97 % -- genug Unterschied zwischen zwei
        # Sitzungen, ohne dass die Einstellung ihren Sinn verliert.
        'precision':    (0.93, 1.08),
        'drift_px':     (0.8, 2.6),
    },
    # 1.6.15-1.6.19: eine kurze Bogenbahn. Bleibt waehlbar, wenn jemand den
    # Durchsatz ueber das Bewegungsmuster stellt.
    'fast': {
        'fitts_a':      (0.018, 0.030),
        'fitts_b':      (0.020, 0.040),
        'tempo':        (0.92, 1.10),
        'sample_hz':    (110.0, 150.0),
        'tremor_px':    (0.0, 0.25),
        'curve':        (0.040, 0.160),
        'overshoot_p':  (0.08, 0.16),
        'corrections':  (0, 1),
        'primary_frac': (0.94, 1.02),
        'dwell_ms':     (0.0, 12.0),
        'hold_ms':      (0.0, 0.0),
        'precision':    (0.9, 1.1),
        'drift_px':     (0.0, 0.0),
    },
}


def _band(name, key, r):
    lo, hi = _PROFILE_BANDS[name][key]
    return r.uniform(lo, hi)


# =====================================================================
# Die Hand
# =====================================================================

class Hand:
    """Eine Hand: die Eigenheiten, die ueber eine ganze Sitzung gleich bleiben.

    Zwei Bewegungen derselben Hand unterscheiden sich, aber sie stammen aus
    DERSELBEN Verteilung -- und die ist fuer jede Sitzung eine andere. Genau
    das unterscheidet einen Menschen von einem Generator, der jedes Mal aus
    demselben fest verdrahteten Band zieht.

    Wirft nie; ein unbekanntes Profil faellt auf ``'human'`` zurueck.
    """

    def __init__(self, profile=DEFAULT_PROFILE, rng=None, seed=None):
        r = rng if rng is not None else random.Random(seed)
        self._rng = r
        if profile not in PROFILES:
            profile = DEFAULT_PROFILE
        self.profile = profile

        if profile == 'jump':
            # Keine Bahn -- alle Werte neutral, damit describe() trotzdem geht.
            self.fitts_a = self.fitts_b = 0.0
            self.tempo = 1.0
            self.sample_hz = 120.0
            self.tremor_px = 0.0
            self.curve = 0.0
            self.curve_bias = 0.0
            self.overshoot_p = 0.0
            self.corrections = 0
            self.primary_frac = 1.0
            self.dwell_ms = (0.0, 0.0)
            self.hold_ms = (0.0, 0.0)
            self.precision = 1.0
            self.drift_px = 0.0
            self._tempo_now = 1.0
            self._moves = 0
            return

        self.fitts_a = _band(profile, 'fitts_a', r)
        self.fitts_b = _band(profile, 'fitts_b', r)
        self.tempo = _band(profile, 'tempo', r)
        self.sample_hz = _band(profile, 'sample_hz', r)
        self.tremor_px = _band(profile, 'tremor_px', r)
        # Kruemmungs-STAERKE (Betrag) und eine bevorzugte SEITE. Menschen
        # ziehen ihre Boegen ueberwiegend in dieselbe Richtung -- die Seite
        # wuerfelt sich nicht bei jeder Bewegung neu.
        self.curve = _band(profile, 'curve', r)
        self.curve_bias = r.uniform(0.45, 0.85) * r.choice((-1.0, 1.0))
        self.overshoot_p = _band(profile, 'overshoot_p', r)
        clo, chi = _PROFILE_BANDS[profile]['corrections']
        self.corrections = r.randint(int(clo), int(chi))
        self.primary_frac = _band(profile, 'primary_frac', r)
        d_lo, d_hi = _PROFILE_BANDS[profile]['dwell_ms']
        mid = r.uniform(d_lo, d_hi)
        self.dwell_ms = (max(0.0, mid * 0.55), max(0.0, mid * 1.45))
        h_lo, h_hi = _PROFILE_BANDS[profile]['hold_ms']
        hmid = r.uniform(h_lo, h_hi)
        self.hold_ms = (max(0.0, hmid * 0.75), max(0.0, hmid * 1.3))
        self.precision = _band(profile, 'precision', r)
        self.drift_px = _band(profile, 'drift_px', r)

        # Laufzeit: das Tempo wandert langsam (Muedigkeit/Aufmerksamkeit).
        self._tempo_now = 1.0
        self._moves = 0

    # -- Tempo-Drift -------------------------------------------------------

    def _tick(self):
        """Langsamer Zufallslauf des Tempos. Wirft nie.

        WARUM: eine ueber Stunden KONSTANTE Verteilung ist maschinell leicht
        zu erkennen, auch wenn jeder Einzelwert gestreut ist. Ein Mensch wird
        ueber eine Sitzung mal schneller, mal langsamer -- in Bloecken, nicht
        von Bewegung zu Bewegung.
        """
        try:
            self._moves += 1
            if self._moves % 9 == 0:
                step = self._rng.gauss(0.0, 0.045)
                self._tempo_now = min(1.35, max(0.80, self._tempo_now + step))
        except Exception:
            pass
        return self._tempo_now

    # -- Abgeleitete Groessen ---------------------------------------------

    def movement_time(self, dist, width, rng=None):
        """Dauer einer Zeigebewegung nach Fitts (Shannon-Form). Wirft nie.

        :param dist: Weglaenge in Pixeln.
        :param width: effektive Zielbreite in Pixeln (kleiner = langsamer).
        """
        r = rng if rng is not None else self._rng
        try:
            w = max(2.0, float(width))
            d = max(1.0, float(dist))
            idx = math.log(d / w + 1.0, 2.0)
            mt = self.fitts_a + self.fitts_b * idx
            mt *= self.tempo * self._tick()
            # Je Bewegung nochmal streuen: die Streuung der Bewegungszeit
            # liegt beim Menschen bei rund 20 % (Fitts' Originaldaten).
            mt *= max(0.55, min(1.9, r.gauss(1.0, 0.18)))
            return max(0.012, min(MAX_DURATION_S, mt))
        except Exception:
            return 0.08

    def describe(self):
        """Einzeiler fuers Log: welche Hand spielt gerade?"""
        try:
            if self.profile == 'jump':
                return 'Maus: Direktsprung'
            return ('Maus: %s (Tempo %.2f, Fitts a=%.03f b=%.03f, '
                    'Tremor %.1f px, bis %d Korrekturen, Halt %.0f-%.0f ms)'
                    % (self.profile, self.tempo, self.fitts_a, self.fitts_b,
                       self.tremor_px, self.corrections,
                       self.hold_ms[0], self.hold_ms[1]))
        except Exception:
            return 'Maus: %s' % getattr(self, 'profile', '?')


# -- Modulweite Standard-Hand ------------------------------------------------

_HAND = None


def hand():
    """Die Hand dieser Sitzung (wird beim ersten Zugriff gezogen)."""
    global _HAND
    if _HAND is None:
        _HAND = Hand(DEFAULT_PROFILE)
    return _HAND


def configure(profile=DEFAULT_PROFILE, seed=None):
    """Zieht eine NEUE Hand fuer das gewuenschte Profil. Wirft nie.

    Wird beim Start aus der Config gerufen (siehe ``run_loop``). ``seed``
    macht einen Lauf reproduzierbar -- nur fuer Tests gedacht; im Betrieb
    soll jede Sitzung eine andere Hand haben.
    """
    global _HAND
    try:
        _HAND = Hand(profile, seed=seed)
    except Exception:
        _HAND = Hand(DEFAULT_PROFILE)
    return _HAND


def _rng(rng):
    return rng if rng is not None else random


def _pick_hand(h):
    return h if isinstance(h, Hand) else hand()


# =====================================================================
# Zielpunkt
# =====================================================================

def scatter_target(x, y, radius=DEFAULT_JITTER_PX, rng=None):
    """Zielpunkt um bis zu ``radius`` Pixel streuen (gleichverteilt in der Scheibe).

    ``radius <= 0`` gibt den Punkt unveraendert zurueck -- fuer Stellen, an denen
    exakt getroffen werden muss. Wirft nie.
    """
    try:
        if radius is None or radius <= 0:
            return (int(x), int(y))
        r = _rng(rng)
        ang = r.uniform(0.0, 2.0 * math.pi)
        # sqrt -> gleichmaessig ueber die FLAECHE statt Haeufung in der Mitte.
        dist = radius * math.sqrt(r.random())
        return (int(round(x + math.cos(ang) * dist)),
                int(round(y + math.sin(ang) * dist)))
    except Exception:
        return (int(x), int(y))


def sigma_for_hit_rate(target_radius, hit_rate):
    """Streuung (sigma je Achse), die genau ``hit_rate`` Treffer liefert.

    Der Abstand vom Zielmittelpunkt ist bei zwei unabhaengigen, gleich
    gestreuten Achsen Rayleigh-verteilt::

        P(r <= R) = 1 - exp(-R^2 / (2 sigma^2))

    nach sigma aufgeloest::

        sigma = R / sqrt(-2 * ln(1 - p))

    Beispiel: R = 12 px, p = 0,95 -> sigma = 12 / 2,448 = 4,9 px. Jeder
    zwanzigste Klick landet dann ausserhalb des Ziels -- und zwar KNAPP
    daneben, wie eine verrissene Handbewegung, nicht irgendwo.

    Wirft nie; unsinnige Eingaben ergeben 0 (= exakt treffen).
    """
    try:
        R = float(target_radius)
        p = float(hit_rate)
        if R <= 0:
            return 0.0
        if p >= 0.9995:
            return 0.0
        if p <= 0.0:
            p = 0.0
        return R / math.sqrt(-2.0 * math.log(1.0 - p))
    except Exception:
        return 0.0


def aim_point(x, y, target_radius, hit_rate, rng=None, hand_=None):
    """Zielpunkt einer Hand, die ``hit_rate`` der Ziele trifft. Wirft nie.

    Anders als :func:`scatter_target` (Gleichverteilung in einer Scheibe) ist
    das hier eine GAUSS-Wolke: dicht um die Mitte, mit einem duennen Rand
    ausserhalb des Ziels. Genau so sieht menschliches Zielen aus, und nur so
    laesst sich eine Trefferquote EINSTELLEN statt zu hoffen.

    ``hand_.precision`` skaliert die Streuung -- eine ruhigere Hand trifft
    besser als die eingestellte Quote, eine zittrige etwas schlechter.
    """
    try:
        h = _pick_hand(hand_)
        r = _rng(rng)
        sigma = sigma_for_hit_rate(target_radius, hit_rate)
        if sigma <= 0:
            return (int(x), int(y))
        sigma *= max(0.5, min(1.6, getattr(h, 'precision', 1.0)))
        # Abschneiden bei 3 sigma: ein Mensch verreisst, aber er klickt nicht
        # auf den halben Bildschirm.
        cap = 3.0 * sigma
        dx = max(-cap, min(cap, r.gauss(0.0, sigma)))
        dy = max(-cap, min(cap, r.gauss(0.0, sigma)))
        return (int(round(x + dx)), int(round(y + dy)))
    except Exception:
        return (int(x), int(y))


# =====================================================================
# Bahn
# =====================================================================

def _position(inp):
    """Aktuelle Cursorposition ueber den Treiber oder ``None``."""
    try:
        getter = getattr(inp, 'position', None)
        if not callable(getter):
            return None
        pos = getter()
        return (int(pos[0]), int(pos[1]))
    except Exception:
        return None


def _ease(u, skew):
    """Geschwindigkeitsprofil einer EINZELNEN Teilbewegung.

    Grundform ist das Minimum-Jerk-Profil ``10u^3 - 15u^4 + 6u^5`` (die
    glockenfoermige Geschwindigkeit, die eine Hand tatsaechlich erzeugt).
    ``skew`` verzieht die Zeitachse: < 1 heisst frueher Geschwindigkeitsgipfel
    und langer Auslauf -- so sieht eine ballistische Bewegung aus.
    """
    t = u ** skew
    return t * t * t * (10.0 + t * (-15.0 + 6.0 * t))


def _leg_points(p0, p1, steps, curve, tremor, skew, rng):
    """Punkte EINER Teilbewegung: gekruemmt, ungleichmaessig, leicht zittrig."""
    (x0, y0), (x1, y1) = p0, p1
    dx, dy = x1 - x0, y1 - y0
    dist = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / dist, dx / dist            # Normale zur Verbindungslinie

    # Kontrollpunkt der quadratischen Bezierkurve: seitlich ausgelenkt, der
    # Scheitel nicht exakt mittig (sonst ist die Kurve immer symmetrisch).
    off = dist * curve
    mid = rng.uniform(0.33, 0.67)
    cx = x0 + dx * mid + nx * off
    cy = y0 + dy * mid + ny * off

    # Tremor: zwei Sinus im physiologischen Band (8-12 Hz) mit zufaelliger
    # Phase, quer zur Bewegungsrichtung. Nahe am Ziel faehrt die Hand ihn
    # herunter -- deshalb der Faktor (0.3 + 0.7 * (1-u)).
    f1 = rng.uniform(7.5, 12.5)
    f2 = rng.uniform(7.5, 12.5)
    ph1 = rng.uniform(0.0, 6.283185)
    ph2 = rng.uniform(0.0, 6.283185)

    pts = []
    for i in range(1, steps + 1):
        u = i / float(steps)
        t = _ease(u, skew)
        v = 1.0 - t
        px = v * v * x0 + 2.0 * v * t * cx + t * t * x1
        py = v * v * y0 + 2.0 * v * t * cy + t * t * y1
        if tremor > 0:
            damp = 0.30 + 0.70 * (1.0 - u)
            wob = tremor * damp * (
                math.sin(6.283185 * f1 * u + ph1)
                + 0.55 * math.sin(6.283185 * f2 * u + ph2))
            px += nx * wob + rng.gauss(0.0, tremor * 0.35 * damp)
            py += ny * wob + rng.gauss(0.0, tremor * 0.35 * damp)
        pts.append((int(round(px)), int(round(py))))
    pts[-1] = (int(round(x1)), int(round(y1)))
    return pts


def _plan_human(start, target, h, rng, width, max_duration=None):
    """Teilbewegungen einer Hand: ein Anlauf, dann Korrekturen.

    Liefert eine Liste ``[(punkte, dauer_s, pause_danach_s), ...]``.

    MODELL (Meyer u.a., "optimized initial impulse"): die erste Bewegung ist
    ballistisch und deckt 85-99 % der Strecke; sie kann auch ueberschiessen.
    Was uebrig bleibt, holen kurze, langsamere Korrekturen -- jede deckt
    wieder den groessten Teil des Rests. Sobald der Rest kleiner ist als die
    Genauigkeit, mit der die Hand ueberhaupt arbeitet, hoert sie auf.

    ``max_duration`` deckelt die Gesamtzeit. Das ist KEIN Schummeln am Modell,
    sondern der Unterschied zwischen ZEIGEN und VERFOLGEN: Fitts beschreibt
    das Ansteuern eines RUHENDEN Ziels. Wer einem bewegten Ziel folgt, hat es
    schon im Blick und ist deutlich schneller. Beim Angeln ist genau das der
    Fall -- deshalb bekommt der Fischklick dort eine Obergrenze.
    """
    x0, y0 = start
    x1, y1 = target
    dist = math.hypot(x1 - x0, y1 - y0)
    total = h.movement_time(dist, width, rng)
    if max_duration is not None:
        try:
            cap = float(max_duration)
            if cap > 0 and total > cap:
                # Nicht hart abschneiden (das erzeugt einen Klumpen genau auf
                # dem Grenzwert -- selbst ein Muster), sondern weich stauchen.
                total = cap * rng.uniform(0.74, 1.0)
        except Exception:
            pass

    # Genauigkeit, ab der nicht mehr nachkorrigiert wird.
    accept = max(1.0, min(6.0, width * 0.22))

    legs = []
    cur = (float(x0), float(y0))
    budget_left = total

    # -- 1. ballistischer Anlauf ---------------------------------------
    frac = h.primary_frac * max(0.80, min(1.10, rng.gauss(1.0, 0.045)))
    if rng.random() < h.overshoot_p:
        # Ueberschiessen: bewusst ueber das Ziel hinaus.
        frac = max(frac, 1.0) + rng.uniform(0.01, 0.06)
    aim = (cur[0] + (x1 - cur[0]) * frac, cur[1] + (y1 - cur[1]) * frac)
    primary_share = rng.uniform(0.66, 0.82)
    legs.append((cur, aim, total * primary_share))
    cur = aim
    budget_left = total * (1.0 - primary_share)

    # -- 2. Korrekturen -------------------------------------------------
    n = 0
    while n < h.corrections:
        rest = math.hypot(x1 - cur[0], y1 - cur[1])
        if rest <= accept:
            break
        n += 1
        take = max(0.70, min(1.04, rng.gauss(0.90, 0.09)))
        nxt = (cur[0] + (x1 - cur[0]) * take, cur[1] + (y1 - cur[1]) * take)
        share = 0.58 if n < h.corrections else 1.0
        legs.append((cur, nxt, max(0.022, budget_left * share)))
        budget_left = max(0.0, budget_left - budget_left * share)
        cur = nxt

    # Letzte Teilbewegung endet IMMER exakt auf dem Zielpunkt -- die
    # gewollte Ungenauigkeit steckt schon im Zielpunkt selbst
    # (:func:`aim_point` / :func:`scatter_target`), nicht in der Bahn.
    if legs:
        s, _e, d = legs[-1]
        legs[-1] = (s, (float(x1), float(y1)), d)

    # -- Punkte erzeugen -------------------------------------------------
    out = []
    budget_points = MAX_POINTS
    for idx, (s, e, dur) in enumerate(legs):
        d = math.hypot(e[0] - s[0], e[1] - s[1])
        steps = int(round(dur * h.sample_hz))
        steps = max(2, min(int(budget_points), steps))
        # Sehr kurze Wege brauchen keine 40 Stuetzpunkte.
        steps = min(steps, max(2, int(d) + 1))
        budget_points -= steps
        curve = 0.0
        if idx == 0 and d > 24:
            # Nur der Anlauf ist gekruemmt; Korrekturen sind kurz und gerade.
            curve = (h.curve * h.curve_bias
                     * max(0.3, min(1.7, rng.gauss(1.0, 0.25))))
        skew = rng.uniform(0.80, 1.05) if idx == 0 else rng.uniform(0.95, 1.20)
        tremor = h.tremor_px * (1.0 if idx == 0 else 0.6)
        pts = _leg_points(s, e, steps, curve, tremor, skew, rng)
        pause = 0.0
        if idx < len(legs) - 1:
            # Ruhe zwischen zwei Teilbewegungen: die Zeit, die das Auge zum
            # Bewerten braucht.
            pause = rng.uniform(0.010, 0.042)
        out.append((pts, max(0.0, dur), pause))
        if budget_points <= 2:
            break
    return out


def _plan_fast(start, target, h, rng, width):
    """Die Bahn von 1.6.15-1.6.19: eine Bezierkurve, optional ein Ueberschuss."""
    x0, y0 = start
    x1, y1 = target
    dist = math.hypot(x1 - x0, y1 - y0)
    steps = int(dist / PX_PER_STEP) + rng.randint(0, 3)
    steps = max(MIN_STEPS, min(MAX_STEPS, steps))
    duration = ((BASE_DURATION_S + dist * DURATION_PER_PX_S)
                * rng.uniform(*DURATION_JITTER))

    aim = (x1, y1)
    overshot = dist >= OVERSHOOT_MIN_DIST and rng.random() < OVERSHOOT_CHANCE
    if overshot:
        ux, uy = (x1 - x0) / (dist or 1.0), (y1 - y0) / (dist or 1.0)
        extra = rng.randint(*OVERSHOOT_PX)
        aim = (x1 + ux * extra, y1 + uy * extra)

    curve = (dist * rng.uniform(ARC_MIN, ARC_MAX) * rng.choice((-1.0, 1.0))
             / (dist or 1.0))
    legs = [(_leg_points((x0, y0), aim, steps, curve, h.tremor_px,
                         rng.uniform(1.6, 2.6) / 2.0, rng), duration, 0.0)]
    if overshot:
        legs.append((_leg_points(aim, (x1, y1), rng.randint(2, 4), 0.0,
                                 0.0, 1.0, rng),
                     duration * rng.uniform(0.2, 0.4), 0.0))
    return legs


def _walk(inp, legs, rng):
    """Faehrt den Plan ab. Jede Teilpause wird einzeln verwuerfelt.

    Die Pausen laufen gegen eine SOLL-UHR statt einfach aufsummiert zu werden:
    jeder Schritt wartet nur noch die Zeit, die bis zu seinem Soll-Zeitpunkt
    fehlt. Ohne das addiert sich die Laufzeit der ``moveTo``-Aufrufe (unter
    Windows je 0,1-0,5 ms) und die Ungenauigkeit von ``sleep`` auf die
    geplante Dauer drauf -- eine 0,3-s-Bewegung braeuchte dann leicht 0,5 s,
    und die ganze Fitts-Rechnung waere Makulatur.
    """
    for pts, duration, pause in legs:
        n = len(pts)
        if n <= 0:
            continue
        t0 = time.perf_counter()
        base = max(duration, 0.0) / float(n)
        due = 0.0
        for px, py in pts:
            inp.moveTo(px, py)
            due += base * rng.uniform(0.72, 1.28)
            rest = due - (time.perf_counter() - t0)
            if rest > 0.0008:
                time.sleep(rest)
        if pause > 0:
            time.sleep(pause)


# =====================================================================
# Oeffentliche Bewegung
# =====================================================================

def move(inp, x, y, jitter_px=0, rng=None, hand_=None,
         target_radius=None, hit_rate=None, width=None, max_duration=None):
    """Faehrt den Cursor nach ``(x, y)`` -- wie eine Hand, nicht wie ein Setzbefehl.

    :param inp: Eingabe-Treiber (``pydirectinput`` oder ein Shim davon).
    :param jitter_px: Streuradius am Ziel (Gleichverteilung). ``0`` = exakt.
    :param target_radius: Radius des ZIELS in Pixeln. Steuert zusammen mit
        ``hit_rate`` die gewollte Fehlerquote und (immer) die Bewegungszeit
        nach Fitts -- auf ein kleines Ziel faehrt eine Hand langsamer.
    :param hit_rate: gewollte Trefferquote (z.B. ``0.95``). Nur zusammen mit
        ``target_radius`` wirksam; ersetzt dann ``jitter_px``.
    :param width: effektive Zielbreite fuer Fitts, falls sie von
        ``target_radius`` abweicht. Normalerweise nicht noetig.
    :param max_duration: Obergrenze der Bewegungszeit in Sekunden. Fuer Ziele,
        die sich BEWEGEN (der Fisch im Minispiel) -- dort verfolgt die Hand,
        statt neu zu zeigen, und ist deutlich schneller als Fitts.
    :returns: der tatsaechlich angefahrene Punkt ``(x, y)``.

    Wirft nie -- im Fehlerfall (oder ohne bekannte Startposition) genau der
    bisherige Direktsprung.
    """
    r = _rng(rng)
    h = _pick_hand(hand_)

    # -- Zielpunkt bestimmen -------------------------------------------
    if hit_rate is not None and target_radius:
        target = aim_point(x, y, target_radius, hit_rate, r, h)
    else:
        target = scatter_target(x, y, jitter_px, r)

    if getattr(h, 'profile', DEFAULT_PROFILE) == 'jump':
        try:
            inp.moveTo(target[0], target[1])
        except Exception:
            pass
        return target

    try:
        start = _position(inp)
        if start is None:
            # Kein bekannter Startpunkt (Multiclient-Lease-Backend) -> keine
            # Bahn moeglich, also der bisherige Direktsprung.
            inp.moveTo(target[0], target[1])
            return target
        if start == target:
            # Schon da. Ein ``moveTo`` auf denselben Pixel ist ein Ereignis
            # OHNE Bewegung -- genau die Art Artefakt, die eine Aufzeichnung
            # verraet, und es kostet einen Treiber-Aufruf umsonst.
            return target

        dist = math.hypot(target[0] - start[0], target[1] - start[1])
        if dist < TINY_DIST_PX:
            # Unter drei Pixeln faehrt keine Hand eine Bahn -- sie zuckt.
            inp.moveTo(target[0], target[1])
            return target

        # Effektive Zielbreite fuer Fitts. Ohne Angabe wird die Zielgroesse
        # aus dem Streuradius geschaetzt; ganz ohne beides nimmt das Modell
        # ein kleines Standardziel an (Knopfgroesse).
        if width is None:
            if target_radius:
                width = 2.0 * float(target_radius)
            elif jitter_px:
                width = 2.0 * float(jitter_px) + 8.0
            else:
                width = 16.0

        # PAUSE stilllegen: sie gilt pro Treiber-Aufruf und wuerde die Bahn
        # um Sekunden strecken. Wird IMMER restauriert (finally).
        old_pause = getattr(inp, 'PAUSE', None)
        try:
            if old_pause is not None:
                inp.PAUSE = 0
            if h.profile == 'fast':
                legs = _plan_fast(start, target, h, r, width)
            else:
                legs = _plan_human(start, target, h, r, width,
                                   max_duration=max_duration)
            _walk(inp, legs, r)
        finally:
            if old_pause is not None:
                inp.PAUSE = old_pause
        return target
    except Exception:
        try:
            inp.moveTo(target[0], target[1])
        except Exception:
            pass
        return target


def dwell(rng=None, hand_=None):
    """Kurze Ruhe zwischen Ankommen und Klicken. Wirft nie.

    Eine Hand klickt nicht in dem Augenblick, in dem sie das Ziel erreicht --
    zwischen Ankunft und Tastendruck liegen einige Zehntelsekunden-Bruchteile.
    Ohne diese Pause ist der Abstand ``letzte Bewegung -> Klick`` konstant 0
    und damit selbst ein Fingerabdruck.
    """
    try:
        h = _pick_hand(hand_)
        lo, hi = h.dwell_ms
        if hi <= 0:
            return 0.0
        r = _rng(rng)
        s = r.uniform(lo, hi) / 1000.0
        if s > 0:
            time.sleep(s)
        return s
    except Exception:
        return 0.0


def _press(inp, button, hold_s):
    """Klick mit Haltedauer, wenn der Treiber es kann. Wirft nie.

    Ein ``click()`` von pydirectinput schickt Down und Up ohne Abstand -- eine
    Haltedauer von 0 ms, die keine Hand erzeugt (real sind es 50-110 ms). Wo
    der Treiber ``mouseDown``/``mouseUp`` anbietet, wird deshalb gehalten;
    sonst bleibt es beim gewohnten ``click()``.

    :returns: True, wenn gehalten wurde (dann ist der Klick schon raus).
    """
    if hold_s <= 0:
        return False
    down = getattr(inp, 'mouseDown', None)
    up = getattr(inp, 'mouseUp', None)
    if not callable(down) or not callable(up):
        return False
    try:
        down(button=button)
    except Exception:
        return False
    try:
        time.sleep(hold_s)
    finally:
        # Die Taste MUSS losgehen -- ein haengender Mausknopf waere im Spiel
        # ein Dauer-Drag.
        try:
            up(button=button)
        except Exception:
            try:
                up()
            except Exception:
                pass
    return True


def click(inp, x, y, button='left', jitter_px=DEFAULT_JITTER_PX, rng=None,
          hand_=None, target_radius=None, hit_rate=None, hold=True,
          max_duration=None):
    """Faehrt nach ``(x, y)`` und klickt dort.

    Der Klick geht bewusst OHNE ``x``/``y`` raus: der Cursor steht durch
    :func:`move` bereits am Ziel, und ein erneutes ``click(x=, y=)`` wuerde ihn
    noch einmal hart dorthin setzen -- also genau den Sprung erzeugen, den die
    Bahn vermeiden soll. Wirft nie; im Fehlerfall der bisherige Direktklick.

    :param hold: Klick mit menschlicher Haltedauer (50-110 ms), wenn der
        Treiber ``mouseDown``/``mouseUp`` kennt. ``False`` = wie bisher.
    """
    point = move(inp, x, y, jitter_px, rng, hand_,
                 target_radius=target_radius, hit_rate=hit_rate,
                 max_duration=max_duration)
    try:
        h = _pick_hand(hand_)
        dwell(rng, h)
        hold_s = 0.0
        if hold:
            lo, hi = h.hold_ms
            if hi > 0:
                hold_s = _rng(rng).uniform(lo, hi) / 1000.0
        if _press(inp, button, hold_s):
            return point
        inp.click(button=button)
        return point
    except Exception:
        try:
            inp.click(x=point[0], y=point[1], button=button)
        except Exception:
            pass
        return point


# =====================================================================
# Ruhe ist nicht Stillstand
# =====================================================================

def idle_drift(inp, rng=None, hand_=None, max_px=None):
    """Winziger Versatz waehrend einer Wartezeit. Wirft nie.

    Ein echter Cursor steht nie exakt still: die Hand liegt auf der Maus, und
    sie atmet. Ueber eine Stunde ist ein Cursor, der zwischen zwei Aktionen
    auf demselben Pixel verharrt, eines der eindeutigsten Bot-Merkmale --
    eindeutiger als jede Klickfolge.

    Bewegt hoechstens wenige Pixel und kehrt nicht zurueck; der naechste
    echte Klick faehrt ohnehin ein neues Ziel an.

    :returns: True, wenn etwas bewegt wurde.
    """
    try:
        h = _pick_hand(hand_)
        limit = max_px if max_px is not None else h.drift_px
        if not limit or limit <= 0:
            return False
        start = _position(inp)
        if start is None:
            return False
        r = _rng(rng)
        ang = r.uniform(0.0, 2.0 * math.pi)
        d = limit * math.sqrt(r.random())
        tx = int(round(start[0] + math.cos(ang) * d))
        ty = int(round(start[1] + math.sin(ang) * d))
        if (tx, ty) == start:
            return False
        old_pause = getattr(inp, 'PAUSE', None)
        try:
            if old_pause is not None:
                inp.PAUSE = 0
            steps = r.randint(2, 5)
            for i in range(1, steps + 1):
                u = i / float(steps)
                inp.moveTo(int(round(start[0] + (tx - start[0]) * u)),
                           int(round(start[1] + (ty - start[1]) * u)))
                time.sleep(r.uniform(0.008, 0.030))
        finally:
            if old_pause is not None:
                inp.PAUSE = old_pause
        return True
    except Exception:
        return False


__all__ = ['Hand', 'PROFILES', 'DEFAULT_PROFILE', 'configure', 'hand',
           'move', 'click', 'dwell', 'idle_drift',
           'scatter_target', 'aim_point', 'sigma_for_hit_rate',
           'PX_PER_STEP', 'MIN_STEPS', 'MAX_STEPS', 'MAX_POINTS',
           'DEFAULT_JITTER_PX']
