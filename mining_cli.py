# -*- coding: utf-8 -*-
"""Abbau-Bot von der Konsole -- aufnehmen, kalibrieren, laufen lassen.

Bewusst OHNE GUI. So laesst sich das Modul am echten Client verifizieren,
bevor irgendetwas an der laufenden 1.6.17 angefasst wird -- genau die
Reihenfolge, die die Roadmap fuer jedes neue Modul vorschreibt
("Live-Verifikation noetig vor Bau/Ship").

    py mining_cli.py record            # 1. Von Hand abbauen, Bot misst mit
    py mining_cli.py calibrate <datei> # 2. Schwelle ableiten (macht record schon)
    py mining_cli.py run               # 3. Scharf: Ader klicken, Bot uebernimmt
    py mining_cli.py replay <datei>    # offline: was HAETTE der Bot getan?

Ablauf von ``record`` und ``run`` ist derselbe:
  * Fenster suchen  -> ``METIN2``
  * "Klicke jetzt deine Ader an"  -> der Klick wird nur MITGEHOERT
  * ab da laeuft die Schleife; **F6** beendet sie (wie im ganzen Projekt)

Alles Windows-spezifische wird weich importiert: die Datei ist auch auf
Linux/CI importierbar (die Tests tun das), tut dort aber nichts.
"""

import argparse
import json
import os
import sys
import time

try:
    import constants
    GAME_NAME = getattr(constants, 'GAME_NAME', 'METIN2')
except Exception:                                      # pragma: no cover
    GAME_NAME = 'METIN2'

CONFIG_NAME = 'mining_config.json'


# -- Windows-Bruecke (weich) -------------------------------------------------

def _windows_bits():
    """``(windowcapture, window_mark, stop_signal)`` -- oder ``None``."""
    try:
        import stop_signal
        import window_mark
        import windowcapture
        return (windowcapture, window_mark, stop_signal)
    except Exception as exc:                           # pragma: no cover
        print('Dieses Kommando braucht Windows + pywin32 (%s)' % (exc,))
        return None


def list_windows():
    """Alle sichtbaren Fenster mit Titel. -> ``[(hwnd, titel), ...]``.

    Diagnose-Hilfe: ``WindowCapture`` sucht per ``FindWindow`` nach einem
    Titel, der EXAKT ``METIN2`` heisst. Heisst das Fenster anders (anderer
    Client, Privatserver, angehaengter Servername), findet es nichts -- und
    ohne diese Liste raet man, woran es liegt.
    """
    out = []
    try:
        import win32gui
    except Exception:
        return out

    def _cb(hwnd, _ctx):
        try:
            if win32gui.IsWindowVisible(hwnd):
                title = win32gui.GetWindowText(hwnd)
                if title:
                    out.append((hwnd, title))
        except Exception:
            pass
        return True

    try:
        win32gui.EnumWindows(_cb, None)
    except Exception:
        pass
    return out


def find_game_hwnd(needle='metin'):
    """Fenster suchen, dessen Titel ``needle`` enthaelt (Gross/klein egal).

    Rueckfallpfad, wenn der exakte Titel nicht passt. -> ``(hwnd, titel)``
    oder ``(None, None)``.
    """
    needle = str(needle).lower()
    for hwnd, title in list_windows():
        if needle in title.lower():
            return (hwnd, title)
    return (None, None)


def _open_window(windowcapture, title=None):
    """Spielfenster oeffnen. Exakter Titel zuerst, dann unscharfe Suche."""
    wanted = title or GAME_NAME
    try:
        return _report(windowcapture.WindowCapture(wanted))
    except Exception:
        pass

    # Rueckfall: irgendein sichtbares Fenster, dessen Titel "metin" enthaelt.
    hwnd, found = find_game_hwnd(title or 'metin')
    if hwnd:
        print('Titel ist nicht exakt "%s", benutze stattdessen "%s".'
              % (wanted, found))
        try:
            windowcapture.set_preferred_hwnd(hwnd)
            return _report(windowcapture.WindowCapture(found))
        except Exception as exc:
            print('Fenster "%s" liess sich nicht oeffnen: %s' % (found, exc))
            return None

    print('Kein Spielfenster gefunden (gesucht: "%s").\n'
          'Laeuft der Client, und zwar im FENSTERMODUS (nicht Vollbild)?\n'
          'Sichtbare Fenster ansehen:  py mining_cli.py windows' % wanted)
    return None


def _report(cap):
    print('Fenster gefunden: Client %dx%d  (Ecke %d,%d)'
          % (cap.w, cap.h, cap.offset_x, cap.offset_y))
    return cap


def cmd_windows(args):
    """Sichtbare Fenster auflisten -- die erste Frage bei "findet nichts"."""
    del args
    rows = list_windows()
    if not rows:
        print('Keine Fensterliste verfuegbar (pywin32 fehlt?).')
        return 2
    print('%d sichtbare Fenster:' % len(rows))
    for hwnd, title in rows:
        mark = '  <-- sieht nach dem Spiel aus' if 'metin' in title.lower() \
            else ''
        print('  %-10s %s%s' % (hwnd, title, mark))
    hwnd, found = find_game_hwnd()
    if found and found != GAME_NAME:
        print('\nHinweis: der Titel ist "%s", erwartet wird "%s". '
              'Der Bot nimmt ihn trotzdem automatisch.' % (found, GAME_NAME))
    elif not found:
        print('\nNichts mit "metin" im Titel. Client starten und im '
              'FENSTERMODUS laufen lassen (nicht Vollbild).')
    return 0


def _wait_for_user_click(cap, window_mark, prompt):
    """Blockiert, bis der Nutzer im Spielfenster klickt. -> Fensterpunkt."""
    from interface.mining_runner import ArmByClick, window_client_rect
    grabber = ArmByClick(lambda: window_client_rect(cap))
    grabber.arm()
    print(prompt)
    print('  (Abbrechen mit Strg+C)')
    while grabber.state == grabber.ARMED:
        pos = window_mark.cursor_pos() or (0, 0)
        grabber.step(window_mark.left_button_down(), pos)
        time.sleep(0.02)
    if grabber.state != grabber.CAPTURED:
        return None
    print('Ader uebernommen bei Fensterpunkt %s' % (grabber.point,))
    return grabber.point


def _stop_watcher(stop_signal, key='f6'):
    sig = stop_signal.StopSignal()
    try:
        watcher = stop_signal.StopHotkeyWatcher(sig, lambda: key)
        watcher.start()
        print('Stopp mit %s.' % key.upper())
    except Exception:                                  # pragma: no cover
        pass
    return sig


# -- Konfiguration -----------------------------------------------------------

def load_config(path=CONFIG_NAME):
    """``mining``-Abschnitt laden. Fehlt die Datei: sinnvolle Voreinstellung."""
    from mining import state as MS
    default = {
        'reclick_min_s': MS.DEFAULT_RECLICK[0],
        'reclick_max_s': MS.DEFAULT_RECLICK[1],
        'quiet_frames': MS.DEFAULT_QUIET_FRAMES,
        'motion_grace_s': MS.DEFAULT_MOTION_GRACE_S,
        'watchdog_s': MS.DEFAULT_WATCHDOG_S,
        'max_missed_starts': MS.DEFAULT_MAX_MISSED_STARTS,
        'vein_strict': False,
        'vein_ncc_min': MS.DEFAULT_VEIN_NCC_MIN,
        'activity_threshold': 0.02,
        'mouse_path': 'jump',
        'fps': 10.0,
        'session_minutes': 0,
        'pace_jitter_pct': 12,
        'micro_pause': True,
    }
    try:
        with open(path, 'r', encoding='utf-8') as fh:
            default.update(json.load(fh) or {})
    except Exception:
        pass
    return default


def save_config(cfg, path=CONFIG_NAME):
    try:
        with open(path, 'w', encoding='utf-8') as fh:
            json.dump(cfg, fh, indent=2, ensure_ascii=False)
        print('Einstellungen gespeichert: %s' % os.path.abspath(path))
        return True
    except Exception as exc:
        print('Konnte Einstellungen nicht speichern: %s' % (exc,))
        return False


def _pacer_from(cfg):
    try:
        import pacing
        return pacing.Pacer(
            jitter_pct=cfg.get('pace_jitter_pct', 12),
            micro_pause=bool(cfg.get('micro_pause', True)),
            board_pause=(0.0, 0.0),          # es gibt hier keine "Bretter"
            session_minutes=cfg.get('session_minutes', 0))
    except Exception:
        return None


# -- record ------------------------------------------------------------------

def cmd_record(args):
    """Von Hand abbauen, waehrenddessen das Bewegungsmass mitschreiben."""
    bits = _windows_bits()
    if not bits:
        return 2
    windowcapture, window_mark, stop_signal = bits
    from mining import calibration as MC
    from mining import detect as MD
    from interface import mining_runner as R

    cap = _open_window(windowcapture, getattr(args, 'window', None))
    if cap is None:
        return 2
    point = _wait_for_user_click(
        cap, window_mark,
        '\nKlicke JETZT deine Erzader an und baue ganz normal von Hand ab.')
    if point is None:
        return 1

    cfg = load_config(args.config)
    meter, _vein = MD.build(point, (cap.w, cap.h), cfg)
    sig = _stop_watcher(stop_signal)
    path = args.out or ('mining_record_%s.jsonl'
                        % time.strftime('%Y%m%d_%H%M%S'))
    fps = float(cfg.get('fps', 10.0))
    period = 1.0 / max(1.0, fps)
    seconds = max(10, int(args.seconds))

    print('\nBaue %d s lang GANZ NORMAL von Hand ab (auch die Pausen dazwischen '
          '-- die braucht die Messung).' % seconds)
    values, started, frames = [], time.monotonic(), 0
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(json.dumps({'event': 'start', 'client': [cap.w, cap.h],
                             'anchor': list(point), 'fps': fps}) + '\n')
        while time.monotonic() - started < seconds and not sig.stopped():
            tick = time.monotonic()
            try:
                value, _active = meter.feed(cap.get_screenshot())
            except Exception:
                value = None
            if value is not None:
                values.append(value)
                fh.write(json.dumps({'t': round(time.monotonic() - started, 3),
                                     'activity': round(value, 6)}) + '\n')
                frames += 1
                if frames % int(max(1, fps)) == 0:
                    left = seconds - int(time.monotonic() - started)
                    sys.stdout.write('\r  %4d s uebrig   Bewegung %.4f    '
                                     % (left, value))
                    sys.stdout.flush()
            rest = period - (time.monotonic() - tick)
            if rest > 0:
                time.sleep(rest)

    real_fps = frames / max(0.001, time.monotonic() - started)
    print('\n\nAufnahme: %s  (%d Bilder, %.1f Bilder/s)'
          % (os.path.abspath(path), frames, real_fps))
    cal = MC.derive(values[1:])
    print(cal.describe())
    if cal.ok:
        timing = MC.suggest_timing(values[1:], real_fps, cal)
        print('Gemessen: Schwung ~%.2f s, Pause dazwischen ~%.2f s'
              '  ->  Ruhe %d Bilder, Anlauf %.2f s'
              % (timing['median_active_s'], timing['median_quiet_s'],
                 timing['quiet_frames'], timing['motion_grace_s']))
        if timing.get('note'):
            print('Hinweis: %s' % timing['note'])
    if cal.ok and not args.no_save:
        save_config(R.apply_calibration(cfg, cal, real_fps, values[1:]),
                    args.config)
    elif not cal.ok:
        print('\nNICHT uebernommen. Haeufigste Ursachen:\n'
              '  * es wurde zu wenig oder gar nicht abgebaut\n'
              '  * die Figur steht nicht in der Bildmitte (anderes Kamera-Zoom)\n'
              '  * zu viel fremde Bewegung im Bild (Spieler, Mobs, Wetter)\n'
              'Nochmal aufnehmen, moeglichst ohne Publikum.')
    return 0 if cal.ok else 1


# -- calibrate ---------------------------------------------------------------

def cmd_calibrate(args):
    from mining import calibration as MC
    from interface import mining_runner as R

    values = R.load_values(args.recording)
    if not values:
        print('Keine Messwerte in %s' % args.recording)
        return 2
    cal = MC.derive(values[1:])
    print(cal.describe())
    print(json.dumps(cal.as_dict(), indent=2, ensure_ascii=False))
    if cal.ok and not args.no_save:
        save_config(R.apply_calibration(load_config(args.config), cal,
                                        args.fps, values[1:]), args.config)
    return 0 if cal.ok else 1


# -- replay ------------------------------------------------------------------

def cmd_replay(args):
    """Aufnahme offline durch die Zustandsmaschine schicken.

    Beantwortet ohne Spiel die eigentliche Frage: *haette der Bot an den
    richtigen Stellen geklickt?* -- und zwar auf DEINEN echten Messwerten,
    nicht auf synthetischen. Das ist die billigste Art, die Einstellungen zu
    pruefen, bevor sie scharf laufen.
    """
    from mining import calibration as MC
    from mining import state as MS
    from interface import mining_runner as R

    values = R.load_values(args.recording)
    if len(values) < 10:
        print('Zu wenige Messwerte in %s' % args.recording)
        return 2
    cfg = load_config(args.config)
    thresh = args.threshold if args.threshold is not None \
        else cfg.get('activity_threshold', MC.derive(values[1:]).threshold)
    fps = float(args.fps or cfg.get('fps', 10.0))

    machine = MS.from_config(cfg)
    machine.arm(0.0)
    t, dt = 0.0, 1.0 / max(1.0, fps)
    clicks, prev_active = [], None
    for value in values[1:]:
        active = value >= thresh
        act = machine.observe(t, active)
        if act.kind == MS.CLICK:
            clicks.append((t, act.reason))
        elif act.kind == MS.STOP:
            print('  -> STOPP bei %.1f s: %s' % (t, act.reason))
            break
        prev_active = active
        t += dt
    del prev_active

    print('Schwelle %.4f, %.1f Bilder/s, %.1f s Aufnahme'
          % (thresh, fps, len(values) * dt))
    watchdogs = sum(1 for _t, why in clicks if why == 'watchdog')
    print('%d Klicks (davon %d nur vom Wachhund), %d entfallene Klicks '
          '(Bewegung ging waehrend der Wartezeit weiter)'
          % (len(clicks), watchdogs, machine.resumed))
    if clicks:
        print('  %s' % (', '.join('%.1fs/%s' % c for c in clicks[:12])
                        + (' ...' if len(clicks) > 12 else '')))
    if len(clicks) > 1:
        gaps = [b[0] - a[0] for a, b in zip(clicks, clicks[1:])]
        print('Abstand zwischen den Klicks: %.1f-%.1f s (Mittel %.1f s)'
              % (min(gaps), max(gaps), sum(gaps) / len(gaps)))
    print(machine.describe())

    # -- Diagnose. Die beiden Fehlerbilder sehen aehnlich aus (wenige Klicks,
    # Wachhund dominiert), haben aber GEGENSAETZLICHE Ursachen -- deshalb
    # werden sie hier getrennt benannt statt pauschal "stell die Schonfrist um".
    timing = MC.suggest_timing(values[1:], fps, thresh)
    med_quiet = timing['median_quiet_s']
    hints = []
    if med_quiet > 0 and machine.motion_grace_s >= 0.8 * med_quiet:
        hints.append(
            'Die Anlauf-Schonfrist (%.2f s) ist zu lang fuer die gemessenen '
            'Pausen (~%.2f s): der Bot sieht nie Ruhe und laeuft nur ueber '
            'den Wachhund.\n     -> "motion_grace_s": %.2f, "quiet_frames": %d'
            % (machine.motion_grace_s, med_quiet, timing['motion_grace_s'],
               timing['quiet_frames']))
    if machine.resumed > len(clicks) and med_quiet > 0 \
            and med_quiet < machine.reclick[1]:
        hints.append(
            'Die aufgezeichneten Pausen (~%.2f s) sind KUERZER als dein '
            'Nachklick-Fenster (%.1f-%.1f s). Beim Replay entfallen dadurch '
            'Klicks -- im Spiel passiert das nicht, weil die Pause dort so '
            'lange dauert, bis der Bot klickt. Willst du wirklich schneller '
            'nachklicken, setze "reclick_max_s" kleiner.'
            % (med_quiet, machine.reclick[0], machine.reclick[1]))
    if watchdogs > 0.4 * max(1, len(clicks)) and not hints:
        hints.append(
            'Der Wachhund traegt den Lauf. Meist ist die Bewegungs-Schwelle '
            'zu hoch -- neu aufnehmen (record) oder --threshold niedriger '
            'ausprobieren.')
    for hint in hints:
        print('\nACHTUNG: %s' % hint)
    if not hints and clicks:
        print('\nSieht gut aus: der Takt kommt aus der Bewegungserkennung, '
              'nicht aus dem Wachhund.')
    return 0


def cmd_run(args):
    bits = _windows_bits()
    if not bits:
        return 2
    windowcapture, window_mark, stop_signal = bits
    from interface import mining_runner as R

    cfg = load_config(args.config)
    if 'calibrated' not in cfg:
        print('WARNUNG: noch nicht kalibriert. Erst "py mining_cli.py record" '
              'laufen lassen -- sonst raet der Bot die Bewegungs-Schwelle.\n')

    cap = _open_window(windowcapture, getattr(args, 'window', None))
    if cap is None:
        return 2
    sig = _stop_watcher(stop_signal)
    runner = R.MiningRunner(cap, cfg, pacer=_pacer_from(cfg), stop_signal=sig,
                            log_path=args.log or R.default_log_path())

    shot = None
    try:
        shot = cap.get_screenshot()
    except Exception:
        pass
    point = _wait_for_user_click(
        cap, window_mark,
        '\nKlicke JETZT deine Erzader an -- ab dann uebernimmt der Bot.')
    if point is None:
        return 1

    runner.set_anchor(point, screenshot=shot)
    runner.arm(screenshot=shot)
    print(runner.machine.describe())
    print('Laeuft. F6 beendet.\n')

    last_print = 0.0
    try:
        while runner.machine.running:
            started = time.monotonic()
            runner.tick()
            if started - last_print >= 2.0:
                last_print = started
                s = runner.stats()
                sys.stdout.write('\r  %-9s Klicks %-4d Zyklen %-4d '
                                 'Bewegung %.4f/%.4f    '
                                 % (s['state'], s['clicks'], s['cycles'],
                                    s['activity'], s['threshold']))
                sys.stdout.flush()
            rest = 1.0 / max(1.0, float(cfg.get('fps', 10.0))) \
                - (time.monotonic() - started)
            if rest > 0:
                sig.wait(rest)
    except KeyboardInterrupt:
        runner.machine.stop('user')
    print('\n\nEnde: %s' % (runner.machine.stop_reason or 'user'))
    print(json.dumps(runner.stats(), indent=2, ensure_ascii=False))
    return 0


# -- Einstieg ----------------------------------------------------------------

def build_parser():
    p = argparse.ArgumentParser(
        prog='mining_cli', description='Metin2 MultiTool -- Erz-Abbau')
    p.add_argument('--config', default=CONFIG_NAME,
                   help='Einstellungsdatei (Default: %s)' % CONFIG_NAME)
    sub = p.add_subparsers(dest='cmd')

    win = sub.add_parser('windows', help='sichtbare Fenster auflisten')
    win.set_defaults(func=cmd_windows)

    rec = sub.add_parser('record', help='von Hand abbauen, Schwelle messen')
    rec.add_argument('--seconds', type=int, default=90)
    rec.add_argument('--out', default=None)
    rec.add_argument('--window', default=None,
                     help='Fenstertitel, falls nicht "%s"' % GAME_NAME)
    rec.add_argument('--no-save', action='store_true')
    rec.set_defaults(func=cmd_record)

    cal = sub.add_parser('calibrate', help='Schwelle aus einer Aufnahme')
    cal.add_argument('recording')
    cal.add_argument('--fps', type=float, default=10.0)
    cal.add_argument('--no-save', action='store_true')
    cal.set_defaults(func=cmd_calibrate)

    rep = sub.add_parser('replay', help='Aufnahme offline durchspielen')
    rep.add_argument('recording')
    rep.add_argument('--threshold', type=float, default=None)
    rep.add_argument('--fps', type=float, default=None)
    rep.set_defaults(func=cmd_replay)

    run = sub.add_parser('run', help='scharf laufen lassen')
    run.add_argument('--log', default=None)
    run.add_argument('--window', default=None,
                     help='Fenstertitel, falls nicht "%s"' % GAME_NAME)
    run.set_defaults(func=cmd_run)
    return p


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, 'func', None):
        parser.print_help()
        return 1
    return args.func(args)


if __name__ == '__main__':                             # pragma: no cover
    raise SystemExit(main())
