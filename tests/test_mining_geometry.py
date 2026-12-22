# -*- coding: utf-8 -*-
"""Aufloesungs-Unabhaengigkeit der Abbau-Geometrie.

Der Nutzer hat ausdruecklich "in any resolution" verlangt -- diese Datei ist
der Beleg dafuer: dieselben relativen Groessen ergeben auf 800x600, 1024x768,
1920x1080 und 3440x1440 dieselben BRUCHTEILE, und kein Kasten verlaesst je den
Client-Bereich.
"""

import pytest

from mining import geometry as G

RESOLUTIONS = [(800, 600), (1024, 768), (1280, 720), (1600, 900),
               (1920, 1080), (2560, 1440), (3440, 1440), (640, 480)]


def _inside(rect, size):
    x, y, w, h = rect
    return (0 <= x and 0 <= y and w >= 1 and h >= 1
            and x + w <= size[0] and y + h <= size[1])


@pytest.mark.parametrize('size', RESOLUTIONS)
def test_char_box_scales_with_height_and_stays_inside(size):
    box = G.char_box(size)
    assert _inside(box, size), (box, size)
    # Breite UND Hoehe haengen an der Client-Hoehe -> auf einem Ultrawide
    # wird der Kasten nicht breiter, nur das Sichtfeld.
    assert box[2] == pytest.approx(G.CHAR_BOX_FRAC[0] * size[1], rel=0.02)
    assert box[3] == pytest.approx(G.CHAR_BOX_FRAC[1] * size[1], rel=0.02)


@pytest.mark.parametrize('size', RESOLUTIONS)
def test_char_box_is_centred_on_the_same_fraction(size):
    cx, cy = G.char_center(size)
    assert cx / float(size[0]) == pytest.approx(G.CHAR_CENTER_FRAC[0], abs=0.01)
    assert cy / float(size[1]) == pytest.approx(G.CHAR_CENTER_FRAC[1], abs=0.01)


@pytest.mark.parametrize('size', RESOLUTIONS)
def test_anchor_roundtrip_through_fractions(size):
    """Ein Punkt ueberlebt Speichern (Bruchteil) und Laden (Pixel)."""
    point = (int(size[0] * 0.62), int(size[1] * 0.41))
    frac = G.to_fraction(point, size)
    back = G.from_fraction(frac, size)
    assert abs(back[0] - point[0]) <= 1
    assert abs(back[1] - point[1]) <= 1


def test_fraction_carries_a_point_across_a_resolution_change():
    """Genau dafuer wird der Bruchteil gespeichert und nicht der Pixel."""
    small, big = (800, 600), (1920, 1080)
    point = (600, 300)                       # rechts der Mitte, leicht oben
    frac = G.to_fraction(point, small)
    moved = G.from_fraction(frac, big)
    assert moved[0] / float(big[0]) == pytest.approx(point[0] / 800.0, abs=0.01)
    assert moved[1] / float(big[1]) == pytest.approx(point[1] / 600.0, abs=0.01)


@pytest.mark.parametrize('size', RESOLUTIONS)
def test_activity_box_contains_both_character_and_vein(size):
    anchor = (int(size[0] * 0.58), int(size[1] * 0.52))
    box = G.activity_box(anchor, size)
    assert _inside(box, size)
    ch = G.char_box(size)
    an = G.anchor_box(anchor, size)
    for inner in (ch, an):
        assert box[0] <= inner[0] and box[1] <= inner[1]
        assert box[0] + box[2] >= inner[0] + inner[2]
        assert box[1] + box[3] >= inner[1] + inner[3]


@pytest.mark.parametrize('size', RESOLUTIONS)
def test_far_away_anchor_falls_back_to_the_character_box(size):
    """Ein Fehlklick am Bildrand darf kein halbes Bild zum Messfeld machen.

    Ein riesiges Messfeld misst vor allem die lebende Spielwelt -- fremde
    Spieler, Wetter, Mobs -- und nicht mehr die eigene Figur. Dann lieber nur
    die Figur beobachten.
    """
    box = G.activity_box((size[0] - 2, size[1] - 2), size)
    assert box == G.char_box(size)


def test_activity_box_without_anchor_is_the_character_box():
    assert G.activity_box(None, (1920, 1080)) == G.char_box((1920, 1080))


@pytest.mark.parametrize('size', RESOLUTIONS)
def test_search_box_is_larger_than_the_anchor_box_but_clamped(size):
    anchor = G.char_center(size)
    an = G.anchor_box(anchor, size)
    se = G.search_box(anchor, size)
    assert _inside(se, size)
    assert se[2] >= an[2] and se[3] >= an[3]


# -- Robustheit --------------------------------------------------------------

@pytest.mark.parametrize('bad', [None, (0, 0), (-5, 100), ('a', 'b'), (1, 1)])
def test_degenerate_client_size_never_raises(bad):
    box = G.char_box(bad)
    assert box[2] >= 1 and box[3] >= 1


@pytest.mark.parametrize('bad', [None, ('x', 'y'), (float('nan'), 3)])
def test_degenerate_anchor_never_raises(bad):
    size = (1280, 720)
    assert _inside(G.activity_box(bad, size), size)
    assert _inside(G.anchor_box(bad, size), size) if bad is not None else True


def test_clamp_rect_always_returns_something_usable():
    size = (800, 600)
    for rect in [(-100, -100, 50, 50), (790, 590, 500, 500), (0, 0, 0, 0),
                 ('a', 'b', 'c', 'd')]:
        out = G.clamp_rect(rect, size)
        assert _inside(out, size), (rect, out)


def test_union_is_the_bounding_box():
    assert G.union((10, 10, 10, 10), (30, 5, 10, 20)) == (10, 5, 30, 20)


def test_describe_mentions_the_resolution():
    text = G.describe((100, 200), (1920, 1080))
    assert '1920x1080' in text and 'Bewegungsfeld' in text
