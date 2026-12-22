# -*- coding: utf-8 -*-
"""Diagnose fuer den Abbau-Bot: warum kommt keine Aufnahme zustande?

Beantwortet in EINEM Lauf die beiden offenen Fragen:

  1. Liefert ``cap.get_screenshot()`` ueberhaupt ein Bild?
     (Die leeren Aufnahmen von 00:22 und 00:24 deuten auf "nein" --
     im Aufnahme-Loop wird die Ausnahme stillschweigend verschluckt.)
  2. Faellt dein Ader-Klick in das Rechteck, das ``ArmByClick`` prueft?
     (Klicks ausserhalb werden ohne jede Meldung ignoriert.)

Aufruf im Projektordner:   py mining_clickcheck.py
"""

import time
import traceback

import mining_cli as CLI
import window_mark
import windowcapture
from interface.mining_runner import window_client_rect


def main():
    cap = CLI._open_window(windowcapture, None)
    if cap is None:
        return 2

    # -- Frage 1: Bildaufnahme ------------------------------------------
    print('\n--- 1. Bildaufnahme ---')
    ok_shots = 0
    for i in range(3):
        try:
            img = cap.get_screenshot()
            shape = getattr(img, 'shape', None)
            if shape is None:
                print('  Versuch %d: KEIN Bild (None zurueck)' % (i + 1))
            else:
                ok_shots += 1
                print('  Versuch %d: Bild %s' % (i + 1, (shape,)))
        except Exception:
            print('  Versuch %d: AUSNAHME --' % (i + 1))
            traceback.print_exc()
        time.sleep(0.2)
    print('  -> %d von 3 Bildern bekommen.' % ok_shots)

    # -- Frage 2: Klick-Rechteck ----------------------------------------
    rect = window_client_rect(cap)
    print('\n--- 2. Klick-Erkennung ---')
    print('  Geprueftes Rechteck (Bildschirmkoordinaten):')
    print('    links=%d  oben=%d  rechts=%d  unten=%d' % rect)
    print('  Klicke jetzt 20 s lang mehrmals INS SPIELFENSTER.\n')

    prev, seen, inside_n = False, 0, 0
    t0 = time.monotonic()
    while time.monotonic() - t0 < 20:
        down = window_mark.left_button_down()
        pos = window_mark.cursor_pos()
        if down and not prev:
            seen += 1
            if pos is None:
                print('  Klick %d: Cursorposition NICHT lesbar' % seen)
            else:
                x, y = pos
                inside = rect[0] <= x < rect[2] and rect[1] <= y < rect[3]
                inside_n += 1 if inside else 0
                print('  Klick %d: Cursor (%d,%d)  ->  %s'
                      % (seen, x, y,
                         'INNERHALB' if inside else 'AUSSERHALB'))
        prev = down
        time.sleep(0.02)

    # -- Befund ----------------------------------------------------------
    print('\n--- Befund ---')
    if ok_shots == 0:
        print('  * Bildaufnahme kaputt -> deshalb waren die Aufnahmen leer.')
    else:
        print('  * Bildaufnahme funktioniert.')
    if seen == 0:
        print('  * Kein einziger Klick registriert -> die Maustaste wird')
        print('    gar nicht gesehen (Rechte-/Fokus-Problem).')
    elif inside_n == 0:
        print('  * %d Klicks gesehen, aber ALLE ausserhalb des Rechtecks')
        print('    -> das Fenster-Rechteck stimmt nicht (Offsets/DPI).')
    else:
        print('  * %d von %d Klicks lagen innerhalb -> Klick-Erkennung ok.'
              % (inside_n, seen))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
