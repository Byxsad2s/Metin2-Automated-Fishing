# -*- coding: utf-8 -*-
"""Abbau, minimal: immer wieder auf dieselbe Stelle klicken.

BEWUSST OHNE BILDERKENNUNG. Diese Datei benutzt weder ``get_screenshot()``
noch die Klick-Erfassung -- also genau die beiden Teile, die am 1600x1201-
Client gerade durchfallen. Sie laeuft deshalb, waehrend die Erkennung
repariert wird.

Traegt wird das von einer Eigenschaft des Spiels: **ein erneuter Klick auf
eine noch laufende Ader ist folgenlos** -- derselbe Befehl wird nur neu
erteilt. Zu oft klicken kostet also nichts; gar nicht mehr zu klicken kostet
die Sitzung. Ein fester Takt reicht damit voellig aus.

Was dabei fehlt (ehrlich):
  * Er klickt nach FESTEM Takt, nicht 1-3 s nach dem echten Ende.
  * Er merkt NICHT, wann die Ader erschoepft ist -- er haemmert dann auf
    leeren Boden. Genau das faellt Mitspielern auf, nicht der Takt. Deshalb
    ist ``--minutes 10`` die Voreinstellung: eine Ader lebt rund 10 Minuten.

Ablauf
------
    py mining_simple.py

  1. Ader im Spiel ganz normal anklicken -- der Abbau startet.
  2. Maus NICHT bewegen, **F7** druecken -> die Stelle ist gemerkt.
  3. Der Bot klickt sie im eingestellten Takt nach. **F6** beendet.
"""

import argparse
import ctypes
import random
import time

try:
    import pydirectinput as _inp
except Exception:                                   # pragma: no cover
    _inp = None

VK_F6 = 0x75
VK_F7 = 0x76


class _Point(ctypes.Structure):
    _fields_ = [('x', ctypes.c_long), ('y', ctypes.c_long)]


def _user32():
    return ctypes.windll.user32


def key_down(vk):
    """``True``, wenn Taste ``vk`` gerade gedrueckt ist. Wirft nie."""
    try:
        return bool(_user32().GetAsyncKeyState(vk) & 0x8000)
    except Exception:
        return False


def cursor_pos():
    """Cursorposition ``(x, y)`` in Bildschirmkoordinaten -- oder ``None``."""
    try:
        p = _Point()
        if _user32().GetCursorPos(ctypes.byref(p)):
            return (int(p.x), int(p.y))
    except Exception:
        pass
    return None


def _sleep_watching(seconds, stop_fn, step=0.05):
    """Schlafen, aber ``stop_fn`` weiter pollen. ``True`` = abgebrochen."""
    end = time.monotonic() + max(0.0, seconds)
    while time.monotonic() < end:
        if stop_fn():
            return True
        time.sleep(step)
    return stop_fn()


def wait_for_arm():
    """Auf F7 warten, Cursorposition merken. -> ``(x, y)`` oder ``None``."""
    print('\n1. Klick deine Erzader an -- ganz normal, der Abbau startet.')
    print('2. Maus DANN NICHT MEHR BEWEGEN und F7 druecken.')
    print('   (Abbrechen mit Strg+C)\n')
    while not key_down(VK_F7):
        if key_down(VK_F6):
            return None
        time.sleep(0.02)
    point = cursor_pos()
    while key_down(VK_F7):                          # Taste loslassen abwarten
        time.sleep(0.02)
    return point


def main():
    ap = argparse.ArgumentParser(
        description='Minimaler Abbau-Bot: dieselbe Stelle nachklicken.')
    ap.add_argument('--min', dest='lo', type=float, default=3.0,
                    help='kuerzester Abstand zwischen zwei Klicks (s)')
    ap.add_argument('--max', dest='hi', type=float, default=5.0,
                    help='laengster Abstand zwischen zwei Klicks (s)')
    ap.add_argument('--jitter', type=int, default=3,
                    help='Streuung des Klickpunkts in Pixeln')
    ap.add_argument('--minutes', type=float, default=10.0,
                    help='Sitzungsende in Minuten (0 = kein Limit). '
                         'Eine Ader lebt rund 10 Minuten.')
    args = ap.parse_args()

    if _inp is None:
        print('pydirectinput fehlt.  ->  py -m pip install pydirectinput')
        return 2
    try:
        _inp.FAILSAFE = False
    except Exception:
        pass

    lo, hi = min(args.lo, args.hi), max(args.lo, args.hi)
    jit = max(0, int(args.jitter))

    anchor = wait_for_arm()
    if anchor is None:
        print('Abgebrochen.')
        return 1

    limit = args.minutes * 60.0 if args.minutes > 0 else None
    print('Stelle gemerkt: %s   Takt %.1f-%.1f s   Streuung %d px'
          % (anchor, lo, hi, jit))
    print('Sitzung: %s   ---   F6 beendet.\n'
          % ('%.0f Minuten' % args.minutes if limit else 'ohne Limit'))

    rng = random.Random()
    started = time.monotonic()
    clicks = 0
    stop = lambda: key_down(VK_F6)

    try:
        while True:
            wait = rng.uniform(lo, hi)
            if _sleep_watching(wait, stop):
                print('\nMit F6 beendet.')
                break
            if limit is not None and time.monotonic() - started >= limit:
                print('\nSitzungsende erreicht (%.0f Minuten).' % args.minutes)
                break

            x = anchor[0] + rng.randint(-jit, jit)
            y = anchor[1] + rng.randint(-jit, jit)
            try:
                _inp.moveTo(x, y)
                _inp.click(button='left')
            except Exception as exc:
                print('\nKlick fehlgeschlagen: %s' % exc)
                break
            clicks += 1
            mins = (time.monotonic() - started) / 60.0
            print('\r  %4d Klicks   %5.1f min   zuletzt (%d,%d)   '
                  % (clicks, mins, x, y), end='', flush=True)
    except KeyboardInterrupt:
        print('\nMit Strg+C beendet.')

    print('\n%d Klicks in %.1f Minuten.'
          % (clicks, (time.monotonic() - started) / 60.0))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
