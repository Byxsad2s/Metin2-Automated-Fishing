# -*- coding: utf-8 -*-
"""Die Bewegungs-Schwelle aus einer echten Aufnahme ableiten (nur stdlib).

WARUM NICHT EINFACH EINE ZAHL HINSCHREIBEN
------------------------------------------
Wie stark sich Pixel beim Abbau aendern, haengt an Dingen, die niemand vorher
weiss: Aufloesung, Grafikeinstellungen, Waffe/Ruestung der Figur, Tageszeit im
Spiel, Wetter, wie viel Welt im Ausschnitt liegt. Eine fest verdrahtete
Schwelle waere auf genau einem Rechner richtig.

Deshalb misst der Bot sie selbst: der Nutzer baut eine Minute lang **von Hand**
ab, das Aufnahme-Werkzeug protokolliert je Bild das Bewegungsmass -- und dieses
Modul liest aus der Verteilung dieser Zahlen die Trennlinie ab.

Das funktioniert ohne jede Beschriftung, weil die Verteilung von Natur aus
**zweigipflig** ist: viele kleine Werte (Figur steht, nur Welt-Hintergrund) und
viele grosse (Figur schwingt). Gesucht ist das Tal dazwischen -- dieselbe
Aufgabe, die Otsu 1979 fuer Schwarz-Weiss-Schwellen geloest hat: die Trennung
maximiert die Varianz ZWISCHEN den beiden Gruppen.

WAS DAS MODUL NICHT TUT
-----------------------
Es entscheidet nicht, ob die Aufnahme taugt -- es SAGT es. ``Calibration.ok``
ist ``False``, wenn die beiden Gipfel zu dicht beieinander liegen (dann war
z.B. gar nicht abgebaut worden, oder der Ausschnitt sitzt falsch). Lieber eine
ehrliche Absage als eine Schwelle, die im Betrieb wuerfelt.

DISZIPLIN: nur stdlib, wirft nie, alle Rueckgaben sind einfache Datentypen.
"""

#: So viele Faecher hat das Histogramm der Bewegungsmasse.
BINS = 64

#: Die Werte werden bei diesem Bewegungsmass gedeckelt, bevor das Histogramm
#: gebaut wird. Ohne Deckel schiebt ein einzelner Extremwert (Bildwechsel,
#: Ladebildschirm) alle echten Werte in das unterste Fach -- dann findet Otsu
#: nichts mehr.
CLIP = 0.35

#: Wie weit die Gipfel auseinanderliegen muessen, damit die Trennung als
#: belastbar gilt (Anteil der Skala). Erfahrungswert mit Sicherheitsabstand.
MIN_SEPARATION = 0.012

#: Die Schwelle wird nicht mittig, sondern naeher am RUHIGEN Gipfel gesetzt.
#: Begruendung: eine zu niedrige Schwelle laesst den Bot laenger warten (er
#: haelt Ruhe faelschlich fuer Bewegung) -- harmlos, der Wachhund greift. Eine
#: zu hohe Schwelle laesst ihn waehrend des Abbaus klicken -- ebenfalls
#: harmlos, aber sie macht den Takt regelmaessiger, und das ist genau das,
#: was wir NICHT wollen. Also lieber vorsichtig.
BIAS = 0.35

#: Untergrenze fuer die abgeleitete Schwelle. Unter diesem Wert ist alles
#: Rauschen und der Bot wuerde nie Ruhe sehen.
MIN_THRESHOLD = 0.0025


def _clean(values):
    """Zahlenliste saeubern: nur endliche, nicht-negative Werte."""
    out = []
    for v in values or ():
        try:
            f = float(v)
        except (TypeError, ValueError):
            continue
        if f != f or f < 0:
            continue
        out.append(min(f, CLIP))
    return out


def _histogram(values, bins=BINS):
    """Histogramm ueber ``[0, CLIP]``. -> ``(counts, bin_width)``."""
    counts = [0] * bins
    width = CLIP / float(bins)
    for v in values:
        idx = int(v / width)
        if idx >= bins:
            idx = bins - 1
        counts[idx] += 1
    return (counts, width)


def _otsu(counts):
    """Otsu-Trennung ueber ein Histogramm. -> ``(index, guete)``.

    ``index`` ist das letzte Fach der UNTEREN Gruppe. ``guete`` ist die
    maximale Zwischen-Klassen-Varianz (unnormiert) -- nur relativ nutzbar.
    """
    total = sum(counts)
    if total <= 0:
        return (0, 0.0)
    sum_all = sum(i * c for i, c in enumerate(counts))
    sum_b = 0.0
    w_b = 0.0
    best = (0, -1.0)
    for i, c in enumerate(counts):
        w_b += c
        if w_b == 0:
            continue
        w_f = total - w_b
        if w_f == 0:
            break
        sum_b += i * c
        m_b = sum_b / w_b
        m_f = (sum_all - sum_b) / w_f
        between = w_b * w_f * (m_b - m_f) ** 2
        if between > best[1]:
            best = (i, between)
    return best


def _mean(values):
    return sum(values) / float(len(values)) if values else 0.0


def _quantile(sorted_values, q):
    if not sorted_values:
        return 0.0
    idx = int(round(q * (len(sorted_values) - 1)))
    return sorted_values[min(max(idx, 0), len(sorted_values) - 1)]


class Calibration(object):
    """Ergebnis einer Kalibrierung -- bewusst ein Datenobjekt, keine Logik."""

    __slots__ = ('threshold', 'quiet_mean', 'active_mean', 'separation',
                 'ok', 'samples', 'note')

    def __init__(self, threshold, quiet_mean=0.0, active_mean=0.0,
                 separation=0.0, ok=False, samples=0, note=''):
        self.threshold = float(threshold)
        self.quiet_mean = float(quiet_mean)
        self.active_mean = float(active_mean)
        self.separation = float(separation)
        self.ok = bool(ok)
        self.samples = int(samples)
        self.note = str(note)

    def as_dict(self):
        return {'activity_threshold': round(self.threshold, 5),
                'quiet_mean': round(self.quiet_mean, 5),
                'active_mean': round(self.active_mean, 5),
                'separation': round(self.separation, 5),
                'ok': self.ok, 'samples': self.samples, 'note': self.note}

    def describe(self):
        head = 'OK' if self.ok else 'UNSICHER'
        return ('[%s] Schwelle %.4f  (ruhig ~%.4f | aktiv ~%.4f | Abstand '
                '%.4f, %d Messwerte)%s'
                % (head, self.threshold, self.quiet_mean, self.active_mean,
                   self.separation, self.samples,
                   ('  -- ' + self.note) if self.note else ''))


def derive(values, bins=BINS, bias=BIAS, min_separation=MIN_SEPARATION):
    """Schwelle aus einer Messreihe von Bewegungsmassen ableiten.

    :param values: Bewegungsmasse (0..1), wie ``ActivityMeter.feed`` sie
        liefert -- ungeordnet, unbeschriftet, direkt aus der Aufnahme.
    :returns: :class:`Calibration`. Wirft nie.
    """
    try:
        vals = _clean(values)
        if len(vals) < 30:
            return Calibration(MIN_THRESHOLD, samples=len(vals), ok=False,
                               note='zu wenige Messwerte (mind. 30, besser '
                                    'eine Minute Abbau)')

        counts, width = _histogram(vals, bins)
        idx, quality = _otsu(counts)
        split = (idx + 1) * width

        quiet = [v for v in vals if v <= split]
        active = [v for v in vals if v > split]
        if not quiet or not active:
            ordered = sorted(vals)
            return Calibration(max(MIN_THRESHOLD, _quantile(ordered, 0.5)),
                               quiet_mean=_mean(vals), samples=len(vals),
                               ok=False,
                               note='keine zwei Gruppen erkennbar -- wurde '
                                    'waehrend der Aufnahme wirklich abgebaut?')

        q_mean, a_mean = _mean(quiet), _mean(active)
        separation = a_mean - q_mean

        # Die Schwelle zwischen die Gipfel legen, aber naeher an den ruhigen.
        thresh = q_mean + max(0.0, min(1.0, bias)) * separation
        thresh = max(MIN_THRESHOLD, thresh)

        ok = separation >= min_separation and quality > 0
        note = ''
        if not ok:
            note = ('Gipfel liegen zu dicht beieinander (%.4f < %.4f) -- '
                    'Bewegung und Ruhe sind im Bild kaum zu unterscheiden'
                    % (separation, min_separation))
        elif len(active) < 0.05 * len(vals):
            note = ('nur %.1f %% der Bilder zeigten Bewegung -- laenger '
                    'abbauen fuer eine sicherere Schwelle'
                    % (100.0 * len(active) / len(vals)))
        return Calibration(thresh, q_mean, a_mean, separation, ok, len(vals),
                           note)
    except Exception as exc:                            # pragma: no cover
        return Calibration(MIN_THRESHOLD, ok=False,
                           note='Kalibrierung fehlgeschlagen: %s' % (exc,))


def runs(values, threshold):
    """Laengen der zusammenhaengenden Aktiv- und Ruhe-Strecken (in Bildern).

    -> ``(aktiv_laengen, ruhe_laengen)``. Daraus wird abgeleitet, wie lang ein
    Schwung und wie lang die Pause dazwischen typischerweise ist -- und genau
    daran haengen ``quiet_frames`` und ``motion_grace_s``.
    """
    active_runs, quiet_runs = [], []
    current, is_active = 0, None
    try:
        for value in _clean(values):
            state = value >= float(threshold)
            if state is is_active:
                current += 1
                continue
            if is_active is not None:
                (active_runs if is_active else quiet_runs).append(current)
            is_active, current = state, 1
        if is_active is not None and current:
            (active_runs if is_active else quiet_runs).append(current)
    except Exception:
        return ([], [])
    return (active_runs, quiet_runs)


def _median(values):
    if not values:
        return 0.0
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return float(ordered[mid])
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def suggest_timing(values, fps, calibration):
    """``quiet_frames`` und ``motion_grace_s`` aus der Aufnahme ableiten.

    DIE FALLE, die das hier vermeidet
    ---------------------------------
    ``motion_grace_s`` setzt nach jedem Klick die Ruhe-Zaehlung fuer eine
    Weile aus (die Figur muss erst ausholen). Ist diese Schonfrist LAENGER
    als die tatsaechliche Pause zwischen zwei Schwuengen, sieht der Bot nie
    Ruhe -- er laeuft dann nur noch ueber den Wachhund und klickt alle 12 s
    statt 1-3 s nach dem Ende. Der Lauf funktioniert, ist aber um ein
    Vielfaches langsamer, und der Takt wird ausgerechnet dadurch wieder
    gleichmaessig.

    Deshalb werden beide Werte aus den GEMESSENEN Strecken abgeleitet:
    die Schonfrist auf die halbe typische Pause, die Ruhe-Zaehlung auf ein
    Viertel davon. Beide bleiben in vernuenftigen Grenzen.

    -> ``dict`` mit ``quiet_frames``, ``motion_grace_s`` und den Messwerten.
    """
    out = {'quiet_frames': 4, 'motion_grace_s': 1.2,
           'median_active_s': 0.0, 'median_quiet_s': 0.0, 'note': ''}
    try:
        rate = float(fps)
        if rate <= 0:
            rate = 10.0
        thresh = getattr(calibration, 'threshold', None)
        if thresh is None:
            thresh = float(calibration)
        active_runs, quiet_runs = runs(values, thresh)
        med_active = _median(active_runs) / rate
        med_quiet = _median(quiet_runs) / rate
        out['median_active_s'] = round(med_active, 2)
        out['median_quiet_s'] = round(med_quiet, 2)
        if med_quiet <= 0:
            out['note'] = ('keine Ruhepausen gemessen -- Voreinstellung '
                           'behalten und den Lauf beobachten')
            return out
        out['motion_grace_s'] = round(max(0.3, min(2.5, 0.5 * med_quiet)), 2)
        out['quiet_frames'] = int(max(2, min(10,
                                             round(0.25 * med_quiet * rate))))
        if med_quiet < 0.5:
            out['note'] = ('sehr kurze Pausen (%.2f s) -- der Nachklick kann '
                           'knapp werden' % med_quiet)
        return out
    except Exception:
        return out


def suggest_quiet_frames(values, fps, calibration, target_s=0.45):
    """Passende ``quiet_frames`` zur gemessenen Bildrate vorschlagen.

    ``quiet_frames`` zaehlt Bilder, die Wirkung ist aber eine ZEIT. Bei 5
    Bildern/s sind 4 Bilder 0,8 s, bei 20 nur 0,2 s. Diese Funktion rechnet
    das um, damit die Voreinstellung auf jedem Rechner ungefaehr dieselbe
    Verzoegerung ergibt.
    """
    try:
        del values, calibration          # (nur fuer eine einheitliche Signatur)
        rate = float(fps)
        if rate <= 0:
            return 4
        return max(2, min(12, int(round(float(target_s) * rate))))
    except Exception:
        return 4
