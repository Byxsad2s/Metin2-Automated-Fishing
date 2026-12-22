# -*- coding: utf-8 -*-
"""Tests fuer die Chat-Erkennung des Abbaus.

Zwei Sorten, absichtlich:

* **Nachgebaute Zeilen** -- ein Zeichen ist ein Balken, ein Wort eine
  Balkengruppe. Damit laesst sich jeder Sonderfall erzeugen (drei Zeilen auf
  einmal, gescrollter Chat, Widerspruch der beiden Stimmen).
* **Ein echtes Spielbild** -- ``data/mining_chat_sample.png``, Ausschnitt aus
  dem Chat-Protokoll eines laufenden Abbaus (deutscher Client, 03:14 Uhr, also
  mit Windows-Nachtlicht). Daraus stammen die Schwellen in ``mining/chat.py``;
  dieser Test haelt sie fest.

Laeuft ohne Spiel und ohne Windows.
"""

import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mining import chat as MC        # noqa: E402

SAMPLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data',
                      'mining_chat_sample.png')


# -- Hilfen ------------------------------------------------------------------

CHAR_GAP, WORD_GAP, LINE_H, LINE_GAP = 1, 8, 12, 5

# Woerter als (Zeichenzahl, Zeichenbreite). Die Breite steht mit drin, weil die
# Chatschrift proportional ist: "Abbau" ist breit gesetzt, "erfolgreich."
# schmal -- genau darauf beruht das Breitenverhaeltnis.
SUCCESS_LINE = [(3, 6), (5, 7), (3, 6), (11, 4)]   # Der Abbau war erfolgreich.
FAIL_LINE = [(3, 6), (5, 7), (3, 6), (14, 5)]      # Der Abbau ist fehlgeschl..
STOPPED_LINE = [(7, 6), (8, 6)]                    # Abbauen beendet.
DROP_LINE = [(12, 6), (8, 6)]                      # Diamantstein erhalten
POINTS_LINE = [(5, 6), (12, 6), (4, 6), (10, 6), (13, 5)]   # Abbau-Punkte ...


def line_mask(words, width=520, height=LINE_H):
    m = np.zeros((height, width), np.uint8)
    x = 2
    for n, cw in words:
        for _ in range(n):
            m[1:height - 2, x:x + cw] = 1
            x += cw + CHAR_GAP
        x += WORD_GAP
    return m


def stack(*lines, **kw):
    width = kw.get('width', 520)
    out = [np.zeros((LINE_GAP, width), np.uint8)]
    for words in lines:
        out.append(line_mask(words, width))
        out.append(np.zeros((LINE_GAP, width), np.uint8))
    return np.vstack(out)


def classify_line(words):
    m = line_mask(words)
    bands = MC.line_bands(m)
    assert len(bands) == 1
    return MC.classify(MC.line_features(m, bands[0]))


# -- Tinte -------------------------------------------------------------------

def test_ink_mask_nimmt_weissen_text():
    img = np.zeros((4, 4, 3), np.uint8)
    img[1, 1] = (250, 250, 250)
    assert MC.ink_mask(img)[1, 1] == 1


def test_ink_mask_nimmt_text_trotz_nachtlicht():
    """Windows-Nachtlicht faerbt alles warm: Weiss wird zu (255,200,200).
    Eine zu enge Farbschwelle haette den Chat komplett uebersehen."""
    img = np.zeros((4, 4, 3), np.uint8)
    img[1, 1] = (200, 200, 255)                  # BGR
    assert MC.ink_mask(img)[1, 1] == 1


def test_ink_mask_verwirft_hellen_steinboden():
    boden = np.zeros((6, 6, 3), np.uint8)
    boden[:, :] = (120, 175, 225)                # hell UND braun
    assert MC.ink_mask(boden).sum() == 0


def test_ink_mask_verwirft_gras():
    gras = np.zeros((6, 6, 3), np.uint8)
    gras[:, :] = (90, 200, 110)
    assert MC.ink_mask(gras).sum() == 0


def test_ink_mask_ueberlebt_muell():
    assert MC.ink_mask(None) is None
    assert MC.ink_mask(np.zeros((0, 0, 3), np.uint8)) is None


# -- Zeilen ------------------------------------------------------------------

def test_line_bands_findet_jede_zeile():
    assert len(MC.line_bands(stack(SUCCESS_LINE, POINTS_LINE,
                                   STOPPED_LINE))) == 3


def test_line_bands_ignoriert_einzelne_sprenkel():
    m = stack(SUCCESS_LINE)
    m[0, 5] = 1
    assert len(MC.line_bands(m)) == 1


def test_line_features_zaehlt_woerter_und_zeichen():
    m = line_mask(SUCCESS_LINE)
    feat = MC.line_features(m, MC.line_bands(m)[0])
    assert feat['words'] == 4
    assert feat['glyphs'] == [n for n, _w in SUCCESS_LINE]
    assert abs(sum(feat['widths']) - 1.0) < 1e-3


# -- Klassifikation ----------------------------------------------------------

def test_erfolg_wird_erkannt():
    assert classify_line(SUCCESS_LINE) == (MC.SUCCESS, True)


def test_fehlschlag_wird_erkannt():
    assert classify_line(FAIL_LINE) == (MC.FAIL, True)


def test_abbauen_beendet_wird_erkannt():
    assert classify_line(STOPPED_LINE) == (MC.STOPPED, True)


def test_drop_zeile_loest_keinen_klick_aus():
    """"Diamantstein erhalten" hat dieselbe Form wie "Abbauen beendet."
    -- nur das erste Wort ist laenger. Sonst wuerde jeder Drop als
    Zyklusende zaehlen."""
    typ, _sure = classify_line(DROP_LINE)
    assert typ == MC.OTHER and typ not in MC.CYCLE_END


def test_punktezeile_loest_keinen_zyklus_aus():
    typ, _ = classify_line(POINTS_LINE)
    assert typ == MC.POINTS and typ not in MC.CYCLE_END


def test_fremde_meldung_bleibt_other():
    # "Der Gildenkrieg zwischen REBELS und DIAMONTRAX endet unentschieden."
    lang = [(3, 6), (11, 6), (8, 6), (6, 7), (3, 6), (10, 7), (5, 6), (15, 6)]
    assert classify_line(lang)[0] == MC.OTHER


def test_widerspruch_meldet_sich_als_unsicher():
    """Breitenverhaeltnis sagt Fehlschlag, Zeichenzahl sagt Erfolg."""
    typ, sure = classify_line([(3, 6), (2, 4), (3, 6), (8, 8)])
    assert typ == MC.FAIL and sure is False


def test_alle_zyklus_enden_sind_bekannt():
    assert set(MC.CYCLE_END) == {MC.SUCCESS, MC.FAIL, MC.STOPPED}


# -- ChatTail ----------------------------------------------------------------

def test_erster_blick_meldet_nichts():
    assert MC.ChatTail().update(stack(SUCCESS_LINE, POINTS_LINE)) == []


def test_neue_zeile_wird_gemeldet():
    tail = MC.ChatTail()
    tail.update(stack(FAIL_LINE, POINTS_LINE))
    neu = tail.update(stack(FAIL_LINE, POINTS_LINE, SUCCESS_LINE))
    assert [t for t, _s, _f in neu] == [MC.SUCCESS]


def test_drei_zeilen_auf_einmal():
    """Bei Erfolg kommen Ergebnis, Punkte und Drop dicht hintereinander --
    bei 12 Bildern/s faellt das auch mal in EIN Bild."""
    tail = MC.ChatTail()
    tail.update(stack(POINTS_LINE))
    neu = tail.update(stack(POINTS_LINE, SUCCESS_LINE, POINTS_LINE, DROP_LINE))
    assert [t for t, _s, _f in neu] == [MC.SUCCESS, MC.POINTS, MC.OTHER]


def test_gescrollter_chat_wiederholt_nichts():
    tail = MC.ChatTail()
    tail.update(stack(SUCCESS_LINE, POINTS_LINE, FAIL_LINE))
    neu = tail.update(stack(POINTS_LINE, FAIL_LINE, POINTS_LINE))
    assert [t for t, _s, _f in neu] == [MC.POINTS]


def test_unveraenderter_chat_meldet_nichts():
    tail = MC.ChatTail()
    frame = stack(SUCCESS_LINE, POINTS_LINE)
    tail.update(frame)
    assert tail.update(frame) == []


def test_leerer_bereich_wirft_nicht():
    tail = MC.ChatTail()
    assert tail.update(np.zeros((40, 200), np.uint8)) == []
    assert tail.update(None) == []


def test_eigene_schwellen_werden_durchgereicht():
    tail = MC.ChatTail(fail_ratio=99.0, fail_glyphs=99)
    tail.update(stack(POINTS_LINE))
    neu = tail.update(stack(POINTS_LINE, FAIL_LINE))
    assert neu[0][0] == MC.SUCCESS      # mit absurden Schwellen nie "fail"


def test_zaehler_laeuft_mit():
    tail = MC.ChatTail()
    tail.update(stack(POINTS_LINE))
    tail.update(stack(POINTS_LINE, SUCCESS_LINE))
    tail.update(stack(POINTS_LINE, SUCCESS_LINE, FAIL_LINE))
    assert tail.seen == 2


# -- echtes Spielbild --------------------------------------------------------

def _sample_bgr():
    Image = pytest.importorskip('PIL.Image', reason='Pillow fehlt')
    if not os.path.exists(SAMPLE):
        pytest.skip('Beispielbild fehlt')
    return np.asarray(Image.open(SAMPLE).convert('RGB'))[:, :, ::-1].copy()


def test_echtes_chatbild_wird_zeilenweise_gelesen():
    mask = MC.ink_mask(_sample_bgr())
    bands = MC.line_bands(mask)
    assert len(bands) == 5
    typen = [MC.classify(MC.line_features(mask, b))[0] for b in bands]
    #  Punkte / "Der Abbau war erfolgreich." / Punkte /
    #  "Diamantstein erhalten" / "Der Abbau ist fehlgeschlagen."
    assert typen == [MC.POINTS, MC.SUCCESS, MC.POINTS, MC.OTHER, MC.FAIL]


def test_echtes_chatbild_trennt_erfolg_und_fehlschlag_sicher():
    """Die beiden Ergebniszeilen muessen SICHER auseinandergehen -- daran
    haengt, ob Y gedrueckt wird."""
    mask = MC.ink_mask(_sample_bgr())
    feats = [MC.line_features(mask, b) for b in MC.line_bands(mask)]
    erfolg, fehl = feats[1], feats[4]
    assert MC.classify(erfolg) == (MC.SUCCESS, True)
    assert MC.classify(fehl) == (MC.FAIL, True)
    assert erfolg['last_ratio'] < MC.FAIL_RATIO <= fehl['last_ratio']
    assert erfolg['glyphs'][-1] < MC.FAIL_GLYPHS <= fehl['glyphs'][-1]


def test_echtes_chatbild_neue_zeilen():
    """Zwei aufeinanderfolgende Bilder aus demselben Ausschnitt: das zweite
    zeigt eine Zeile mehr -- genau die muss gemeldet werden."""
    bgr = _sample_bgr()
    tail = MC.ChatTail()
    tail.update(MC.ink_mask(bgr[:40]))          # ohne die letzten zwei Zeilen
    neu = tail.update(MC.ink_mask(bgr))
    assert [t for t, _s, _f in neu] == [MC.OTHER, MC.FAIL]


if __name__ == '__main__':
    raise SystemExit(pytest.main([__file__, '-q']))
