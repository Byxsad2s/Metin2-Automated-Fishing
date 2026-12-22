# -*- coding: utf-8 -*-
"""Abbau, getaktet vom Chat -- klicken, lesen, Y druecken. Sonst nichts.

Die Maus steht ueber der Ader, gehalten von DIR. Der Bot bewegt sie nicht;
er tut nur drei Dinge:

    1. Chat lesen        -- wartet auf die Ergebniszeile des Servers
    2. Y druecken        -- nach "Der Abbau war erfolgreich." (hebt den Drop auf)
    3. Links klicken     -- an Ort und Stelle, ohne die Maus zu bewegen

Damit faellt alles weg, was am 1600x1201-Client durchgefallen ist: keine
Ader-Vorlage, keine Bewegungsschwelle, keine Klick-Erfassung, keine Geometrie.
Der Nachklick kommt 1-2 s nach der ECHTEN Meldung statt nach geschaetzter Ruhe.

Bedienung
---------
    py mining_chat.py roi        # einmalig: Chatbereich markieren
    py mining_chat.py lernen     # 60 s von Hand abbauen -- prueft die Erkennung
    py mining_chat.py run        # scharf. F6 beendet.

Was der Bot NICHT kann (ehrlich):
  * Er sucht die Ader nicht und laeuft nicht. Das war so gewollt.
  * Ist der Chat verdeckt oder ausgeblendet, sieht er nichts -- dafuer gibt es
    den Wachhund (Notklick nach ``watchdog_s``) und den Abbruch bei Stille.
"""

import argparse
import ctypes
import json
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mining import chat as MC                                   # noqa: E402

CONFIG_NAME = 'mining_chat.json'
GAME_NAME = 'METIN2'

VK_F6 = 0x75
VK_F7 = 0x76
VK_F8 = 0x77

DEFAULTS = {
    'roi': None,               # [x0, y0, x1, y1] als Bruchteile der Clientflaeche
    'reclick_min_s': 1.0,      # Wartezeit nach der Meldung, bevor geklickt wird
    'reclick_max_s': 2.0,
    'pickup_key': 'y',
    'pickup_delay_s': 0.35,    # zwischen Y und dem naechsten Klick
    'always_pickup': True,     # Y auch bei unsicherer Erkennung -- kostet nichts
    'fps': 12.0,               # Bilder je Sekunde
    'watchdog_s': 14.0,        # so lange ohne Meldung -> trotzdem klicken (0 = aus)
    'silence_stop_s': 90.0,    # so lange gar nichts -> Ader vermutlich weg (0 = aus)
    'stopped_streak_stop': 3,  # so oft "Abbauen beendet." am Stueck -> Schluss
    'session_minutes': 0.0,    # 0 = kein Limit
    'click_jitter_px': 0,      # 0 = Maus bleibt, wo du sie hingestellt hast
    # -- Erkennung; "roi" misst die beiden Tinte-Werte selbst ein ------------
    'white_min': None,         # None = Standard aus mining/chat.py
    'max_spread': None,        # groesser, wenn Nachtlicht/f.lux laeuft
    'fail_ratio': None,        # Grenze Erfolg/Fehlschlag (Breitenverhaeltnis)
    'fail_glyphs': None,       # Grenze Erfolg/Fehlschlag (Zeichenzahl)
}


# -- Windows-Kleinkram -------------------------------------------------------

class _Point(ctypes.Structure):
    _fields_ = [('x', ctypes.c_long), ('y', ctypes.c_long)]


def key_down(vk):
    try:
        return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)
    except Exception:
        return False


def cursor_pos():
    try:
        p = _Point()
        if ctypes.windll.user32.GetCursorPos(ctypes.byref(p)):
            return (int(p.x), int(p.y))
    except Exception:
        pass
    return None


def _await_key(vk, stop_vk=VK_F6):
    """Auf ``vk`` warten. ``False``, wenn stattdessen gestoppt wurde."""
    while True:
        if key_down(vk):
            while key_down(vk):
                time.sleep(0.02)
            return True
        if stop_vk and key_down(stop_vk):
            return False
        time.sleep(0.02)


# -- Fenster + Einstellungen -------------------------------------------------

def open_window(title=None):
    import windowcapture
    import mining_cli
    return mining_cli._open_window(windowcapture, title)


def load_config(path=CONFIG_NAME):
    cfg = dict(DEFAULTS)
    try:
        with open(path, 'r', encoding='utf-8') as fh:
            cfg.update(json.load(fh) or {})
    except Exception:
        pass
    return cfg


def save_config(cfg, path=CONFIG_NAME):
    try:
        with open(path, 'w', encoding='utf-8') as fh:
            json.dump(cfg, fh, indent=2, ensure_ascii=False)
        return True
    except Exception as exc:
        print('Einstellungen nicht gespeichert: %s' % exc)
        return False


def roi_pixels(cfg, cap):
    """Bruchteile -> Pixelrechteck im Client. ``None``, wenn nicht markiert."""
    frac = cfg.get('roi')
    if not frac or len(frac) != 4:
        return None
    w, h = int(cap.w), int(cap.h)
    x0 = max(0, min(w - 1, int(round(frac[0] * w))))
    y0 = max(0, min(h - 1, int(round(frac[1] * h))))
    x1 = max(x0 + 1, min(w, int(round(frac[2] * w))))
    y1 = max(y0 + 1, min(h, int(round(frac[3] * h))))
    return (x0, y0, x1, y1)


def ink_args(cfg):
    """``(white_min, max_spread)`` aus den Einstellungen, sonst Standard."""
    return (int(cfg.get('white_min') or MC.WHITE_MIN),
            int(cfg.get('max_spread') or MC.WHITE_MAX_SPREAD))


def make_tail(cfg, keep=8):
    return MC.ChatTail(keep,
                       fail_ratio=float(cfg.get('fail_ratio')
                                        or MC.FAIL_RATIO),
                       fail_glyphs=int(cfg.get('fail_glyphs')
                                       or MC.FAIL_GLYPHS))


def mask_of(cfg, region):
    return MC.ink_mask(region, *ink_args(cfg))


def grab_roi(cap, rect):
    """Ausschnitt aus einem frischen Bild. ``None``, wenn nichts kommt."""
    try:
        shot = cap.get_screenshot()
    except Exception:
        return None
    if shot is None:
        return None
    try:
        x0, y0, x1, y1 = rect
        return shot[y0:y1, x0:x1]
    except Exception:
        return None


# -- Eingabe -----------------------------------------------------------------

def get_input():
    """Eingabe-Treiber. Ueber ``mining_runner``, damit der Multiclient-Shim
    und der Tripwire-Test ``test_no_direct_input`` weiter greifen."""
    try:
        from interface import mining_runner as R
        inp = R.get_input_backend()
        if inp is not None:
            return inp
    except Exception:
        pass
    try:
        import pydirectinput as inp
        try:
            inp.FAILSAFE = False
        except Exception:
            pass
        return inp
    except Exception:
        return None


def do_click(inp, jitter_px=0):
    """Linksklick. OHNE Mausbewegung, solange ``jitter_px`` 0 ist -- die Maus
    steht ueber der Ader, und dort soll sie bleiben."""
    if inp is None:
        return False
    try:
        if jitter_px:
            pos = cursor_pos()
            if pos:
                inp.moveTo(pos[0] + random.randint(-jitter_px, jitter_px),
                           pos[1] + random.randint(-jitter_px, jitter_px))
        inp.click(button='left')
        return True
    except Exception as exc:
        print('\nKlick fehlgeschlagen: %s' % exc)
        return False


def do_pickup(inp, key='y'):
    if inp is None:
        return False
    try:
        inp.press(key)
        return True
    except Exception as exc:
        print('\n%s druecken fehlgeschlagen: %s' % (key.upper(), exc))
        return False


# -- roi ---------------------------------------------------------------------

def cmd_roi(args):
    cap = open_window(args.window)
    if cap is None:
        return 2
    print('\nChatbereich markieren -- zwei Ecken, jeweils mit F8.')
    print('Nimm den Bereich, in dem die Abbau-Meldungen erscheinen:')
    print('  * offenes Chat-Protokoll: den Textteil des Fensters, ohne Rahmen')
    print('  * normaler Chat: die letzten Zeilen ueber der Eingabezeile')
    print('Grosszuegig ist gut, aber ohne Eingabezeile und ohne Reiter.\n')
    print('1. Maus in die OBERE LINKE Ecke  ->  F8   (F6 bricht ab)')
    if not _await_key(VK_F8):
        return 1
    p0 = cursor_pos()
    print('   %s' % (p0,))
    print('2. Maus in die UNTERE RECHTE Ecke  ->  F8')
    if not _await_key(VK_F8):
        return 1
    p1 = cursor_pos()
    print('   %s' % (p1,))
    if not p0 or not p1:
        print('Cursorposition nicht lesbar.')
        return 2

    ox, oy = int(cap.offset_x), int(cap.offset_y)
    x0, x1 = sorted((p0[0] - ox, p1[0] - ox))
    y0, y1 = sorted((p0[1] - oy, p1[1] - oy))
    if x1 - x0 < 20 or y1 - y0 < 10:
        print('Der Bereich ist zu klein (%dx%d Pixel).' % (x1 - x0, y1 - y0))
        return 2

    cfg = load_config(args.config)
    cfg['roi'] = [round(x0 / float(cap.w), 5), round(y0 / float(cap.h), 5),
                  round(x1 / float(cap.w), 5), round(y1 / float(cap.h), 5)]
    save_config(cfg, args.config)
    print('\nGemerkt: %d x %d Pixel im Client (als Bruchteil gespeichert, '
          'gilt damit in jeder Aufloesung).' % (x1 - x0, y1 - y0))

    rect = roi_pixels(cfg, cap)
    region = grab_roi(cap, rect)
    if region is None:
        print('WARNUNG: Es kommt kein Bild vom Fenster. Erst '
              '"py mining_clickcheck.py" laufen lassen.')
        return 2
    found = MC.calibrate_ink(region)
    if found:
        cfg['white_min'], cfg['max_spread'] = int(found[0]), int(found[1])
        save_config(cfg, args.config)
        print('Tinte eingemessen: Helligkeit >= %d, Farbstich <= %d.'
              % found)
        if found[1] >= 70:
            print('  (deutlicher Farbstich -- laeuft Windows-Nachtlicht oder '
                  'f.lux? Macht nichts, ist jetzt beruecksichtigt.)')
    else:
        print('WARNUNG: keine Textzeilen gefunden -- Standardwerte bleiben.')

    mask = mask_of(cfg, region)
    bands = MC.line_bands(mask)
    print('Testbild: %d Zeile(n) erkannt.' % len(bands))
    for b in bands[-4:]:
        feat = MC.line_features(mask, b)
        typ, sure = MC.classify(feat, float(cfg.get('fail_ratio')
                                            or MC.FAIL_RATIO),
                                int(cfg.get('fail_glyphs')
                                    or MC.FAIL_GLYPHS))
        print('  y=%3d-%3d  %d Woerter  -> %s%s'
              % (b[0], b[1], (feat or {}).get('words', 0), typ,
                 '' if sure else '  (unsicher)'))
    if not bands:
        print('Keine Textzeile gefunden. Steht Text im markierten Bereich?')
    _dump(region, 'mining_chat_roi.png')
    return 0


def _dump(region, path):
    try:
        from PIL import Image
        import numpy as np
        arr = np.asarray(region)
        if arr.ndim == 3 and arr.shape[2] >= 3:
            arr = arr[:, :, :3][:, :, ::-1]          # BGR -> RGB
        Image.fromarray(arr.astype('uint8')).save(path)
        print('Ausschnitt gespeichert: %s' % path)
    except Exception:
        pass


# -- lernen ------------------------------------------------------------------

def cmd_lernen(args):
    cap = open_window(args.window)
    if cap is None:
        return 2
    cfg = load_config(args.config)
    rect = roi_pixels(cfg, cap)
    if rect is None:
        print('Kein Chatbereich markiert.  ->  py mining_chat.py roi')
        return 2

    print('\nBau %d s lang GANZ NORMAL von Hand ab. Ich schreibe mit, was ich '
          'im Chat lese -- und klicke nichts.' % int(args.seconds))
    print('F6 beendet frueher.\n')
    tail = make_tail(cfg)
    rows, t0 = [], time.monotonic()
    period = 1.0 / max(1.0, float(cfg.get('fps', 12.0)))
    counts = {}
    while time.monotonic() - t0 < args.seconds:
        if key_down(VK_F6):
            break
        region = grab_roi(cap, rect)
        if region is None:
            print('Kein Bild vom Fenster -- Abbruch.')
            return 2
        for typ, sure, feat in tail.update(mask_of(cfg, region)):
            counts[typ] = counts.get(typ, 0) + 1
            rows.append({'t': round(time.monotonic() - t0, 2), 'typ': typ,
                         'sicher': sure, 'woerter': feat['words'],
                         'breiten': feat['widths'], 'zeichen': feat['glyphs'],
                         'letztes_verhaeltnis': feat['last_ratio'],
                         'hoehe': feat['height']})
            print('  %6.1fs  %-8s %s w=%d  Verhaeltnis=%.2f  Zeichen=%s'
                  % (rows[-1]['t'], typ, ' ' if sure else '?', feat['words'],
                     feat['last_ratio'], feat['glyphs']))
        time.sleep(period)

    path = args.out or ('mining_chat_lernen_%s.jsonl'
                        % time.strftime('%Y%m%d_%H%M%S'))
    try:
        with open(path, 'w', encoding='utf-8') as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + '\n')
    except Exception as exc:
        print('Protokoll nicht geschrieben: %s' % exc)

    print('\n%d Zeilen gelesen: %s' % (len(rows), counts or '-'))
    ratios = {}
    for r in rows:
        if r['typ'] in (MC.SUCCESS, MC.FAIL):
            ratios.setdefault(r['typ'], []).append(r['letztes_verhaeltnis'])
    for typ, vals in sorted(ratios.items()):
        vals = sorted(vals)
        print('  %-8s Verhaeltnis %.2f - %.2f (Mitte %.2f), %d mal'
              % (typ, vals[0], vals[-1], vals[len(vals) // 2], len(vals)))
    if len(ratios) == 2:
        lo = max(ratios[MC.SUCCESS])
        hi = min(ratios[MC.FAIL])
        if hi > lo:
            print('  -> sauber getrennt. Grenze koennte %.2f sein '
                  '(im Code: FAIL_RATIO = %.2f).'
                  % ((lo + hi) / 2.0, MC.FAIL_RATIO))
        else:
            print('  -> UEBERLAPPUNG (%.2f vs %.2f). Melde dich mit dieser '
                  'Ausgabe, dann nehmen wir die Zeichenzahl als Hauptstimme.'
                  % (lo, hi))
    unsure = sum(1 for r in rows if not r['sicher'])
    if unsure:
        print('  %d Zeile(n) unsicher -- dort wird Y sicherheitshalber '
              'gedrueckt.' % unsure)
    if not rows:
        print('NICHTS gelesen. Entweder ist der Bereich falsch markiert '
              '(py mining_chat.py roi) oder der Chat war leer.')
    print('Protokoll: %s' % path)
    return 0


# -- run ---------------------------------------------------------------------

def cmd_run(args):
    cap = open_window(args.window)
    if cap is None:
        return 2
    cfg = load_config(args.config)
    rect = roi_pixels(cfg, cap)
    if rect is None:
        print('Kein Chatbereich markiert.  ->  py mining_chat.py roi')
        return 2
    inp = get_input()
    if inp is None:
        print('pydirectinput fehlt.  ->  py -m pip install pydirectinput')
        return 2

    lo = float(cfg.get('reclick_min_s', 1.0))
    hi = max(lo, float(cfg.get('reclick_max_s', 2.0)))
    key = str(cfg.get('pickup_key', 'y'))
    watchdog = float(cfg.get('watchdog_s', 0) or 0)
    silence = float(cfg.get('silence_stop_s', 0) or 0)
    streak_max = int(cfg.get('stopped_streak_stop', 0) or 0)
    jitter = int(cfg.get('click_jitter_px', 0) or 0)
    period = 1.0 / max(1.0, float(cfg.get('fps', 12.0)))
    limit = float(cfg.get('session_minutes', 0) or 0) * 60.0

    print('\nSo laeuft es:')
    print('  1. Maus ueber die Ader stellen und die Ader anklicken '
          '-- der Abbau startet.')
    print('  2. Maus DANN NICHT MEHR BEWEGEN und F7 druecken.')
    print('  3. Ab da: Meldung -> %.0f-%.0f s -> %s bei Erfolg -> Klick.'
          % (lo, hi, key.upper()))
    print('  F6 beendet jederzeit.\n')
    if not _await_key(VK_F7):
        print('Abgebrochen.')
        return 1

    tail = make_tail(cfg)
    tail.update(mask_of(cfg, grab_roi(cap, rect)))    # Ausgangsstand merken

    rng = random.Random()
    t0 = time.monotonic()
    last_msg = last_click = t0
    stats = {'success': 0, 'fail': 0, 'stopped': 0, 'clicks': 0,
             'pickups': 0, 'watchdog': 0, 'unsure': 0}
    stopped_streak = 0
    reason = 'user'

    def act(pickup):
        """Warten, aufheben, klicken."""
        wait = rng.uniform(lo, hi)
        end = time.monotonic() + wait
        while time.monotonic() < end:
            if key_down(VK_F6):
                return False
            time.sleep(0.03)
        if pickup:
            if do_pickup(inp, key):
                stats['pickups'] += 1
            time.sleep(max(0.0, float(cfg.get('pickup_delay_s', 0.35))))
        if do_click(inp, jitter):
            stats['clicks'] += 1
        return True

    try:
        while True:
            if key_down(VK_F6):
                break
            now = time.monotonic()
            if limit and now - t0 >= limit:
                reason = 'sitzungsende'
                break

            region = grab_roi(cap, rect)
            if region is None:
                reason = 'kein bild vom fenster'
                break

            for typ, sure, _feat in tail.update(mask_of(cfg, region)):
                if typ not in MC.CYCLE_END:
                    continue
                last_msg = time.monotonic()
                stats[typ] = stats.get(typ, 0) + 1
                if not sure:
                    stats['unsure'] += 1
                stopped_streak = stopped_streak + 1 if typ == MC.STOPPED else 0
                pickup = (typ == MC.SUCCESS) or \
                    (not sure and cfg.get('always_pickup', True))
                if not act(pickup):
                    reason = 'user'
                    raise KeyboardInterrupt
                last_click = time.monotonic()

            if streak_max and stopped_streak >= streak_max:
                reason = ('%dx "Abbauen beendet." am Stueck -- Ader vermutlich '
                          'weg' % stopped_streak)
                break
            now = time.monotonic()
            if silence and now - last_msg >= silence:
                reason = 'seit %.0f s keine Meldung -- Ader vermutlich weg' \
                    % (now - last_msg)
                break
            if watchdog and now - last_click >= watchdog:
                stats['watchdog'] += 1
                if not act(False):
                    break
                last_click = time.monotonic()

            mins = (time.monotonic() - t0) / 60.0
            sys.stdout.write('\r  %5.1f min   Erfolg %-4d Fehl %-4d  '
                             'Klicks %-4d  Y %-4d  Wachhund %-3d   '
                             % (mins, stats['success'], stats['fail'],
                                stats['clicks'], stats['pickups'],
                                stats['watchdog']))
            sys.stdout.flush()
            time.sleep(period)
    except KeyboardInterrupt:
        reason = 'user'

    dur = (time.monotonic() - t0) / 60.0
    tries = stats['success'] + stats['fail']
    print('\n\nEnde: %s' % reason)
    print('  %.1f Minuten, %d Versuche, davon %d erfolgreich%s'
          % (dur, tries, stats['success'],
             ' (%.0f%%)' % (100.0 * stats['success'] / tries) if tries else ''))
    print('  %d Klicks, %dx %s gedrueckt, %d Notklicks, %d unsichere Meldungen'
          % (stats['clicks'], stats['pickups'], key.upper(),
             stats['watchdog'], stats['unsure']))
    if stats['watchdog'] > max(2, 0.3 * max(1, stats['clicks'])):
        print('  Hinweis: viele Notklicks -- der Chat wird oft nicht gelesen. '
              'Bereich neu markieren (py mining_chat.py roi).')
    return 0


# -- Einstieg ----------------------------------------------------------------

def build_parser():
    ap = argparse.ArgumentParser(
        description='Abbau-Bot, getaktet vom Chat.')
    ap.add_argument('--config', default=CONFIG_NAME)
    ap.add_argument('--window', default=None,
                    help='Fenstertitel, falls nicht "%s"' % GAME_NAME)
    sub = ap.add_subparsers(dest='cmd')

    p = sub.add_parser('roi', help='Chatbereich einmalig markieren')
    p.set_defaults(func=cmd_roi)

    p = sub.add_parser('lernen', help='mitlesen ohne zu klicken')
    p.add_argument('--seconds', type=float, default=60.0)
    p.add_argument('--out', default=None)
    p.set_defaults(func=cmd_lernen)

    p = sub.add_parser('run', help='scharf')
    p.set_defaults(func=cmd_run)
    return ap


def main(argv=None):
    ap = build_parser()
    args = ap.parse_args(argv)
    if not getattr(args, 'func', None):
        ap.print_help()
        return 0
    return args.func(args)


if __name__ == '__main__':
    raise SystemExit(main())
