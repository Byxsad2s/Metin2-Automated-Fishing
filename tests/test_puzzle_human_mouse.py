# -*- coding: utf-8 -*-
"""Die menschlichere Mausbewegung IM Puzzle-Bot (puzzle.PuzzleBot._click/_move).

Die uebrigen Puzzle-Tests fixieren bewusst den klassischen Klick-Vertrag und
schalten die Bahn dafuer ab. Hier wird der eingeschaltete Pfad geprueft: dass
wirklich gefahren statt gesprungen wird, dass der Klick im Zielbereich landet --
und dass am Farb-Sample EXAKT getroffen wird, weil dort gelesen wird.
"""

import unittest
from unittest import mock

import human_mouse
import puzzle


class FakeInput:
    PAUSE = 0.05

    def __init__(self):
        self.moves = []
        self.clicks = []
        self._pos = (0, 0)

    def position(self):
        return self._pos

    def moveTo(self, x, y):
        self.moves.append((x, y))
        self._pos = (x, y)

    def click(self, x=None, y=None, button='left'):
        self.clicks.append((x, y, button))


def _bot(jitter=3):
    bot = puzzle.PuzzleBot.__new__(puzzle.PuzzleBot)
    bot.human_mouse_enabled = True
    bot.mouse_jitter_px = jitter
    return bot


def _fast():
    return mock.patch.object(human_mouse.time, 'sleep', lambda *_a: None)


class TestClickWithPath(unittest.TestCase):
    def test_moves_along_a_path_instead_of_jumping(self):
        inp = FakeInput()
        with mock.patch.object(puzzle, '_input', inp), _fast():
            _bot()._click(400, 300)
        self.assertGreater(len(inp.moves), 4)

    def test_click_carries_no_coordinates(self):
        # Ein click(x=, y=) wuerde den Cursor erneut hart setzen und die Bahn
        # entwerten.
        inp = FakeInput()
        with mock.patch.object(puzzle, '_input', inp), _fast():
            _bot()._click(400, 300)
        self.assertEqual(len(inp.clicks), 1)
        self.assertEqual(inp.clicks[0][:2], (None, None))

    def test_lands_within_the_jitter_radius(self):
        for _ in range(25):
            inp = FakeInput()
            with mock.patch.object(puzzle, '_input', inp), _fast():
                point = _bot(jitter=3)._click(400, 300)
            self.assertLessEqual(abs(point[0] - 400), 3)
            self.assertLessEqual(abs(point[1] - 300), 3)
            self.assertEqual(inp.moves[-1], point)

    def test_target_is_not_always_the_same_pixel(self):
        seen = set()
        for _ in range(30):
            inp = FakeInput()
            with mock.patch.object(puzzle, '_input', inp), _fast():
                seen.add(_bot(jitter=3)._click(400, 300))
        self.assertGreater(len(seen), 3)

    def test_button_is_passed_through(self):
        inp = FakeInput()
        with mock.patch.object(puzzle, '_input', inp), _fast():
            _bot()._click(200, 200, button='right')
        self.assertEqual(inp.clicks[-1][2], 'right')


class TestExactWhereItMatters(unittest.TestCase):
    def test_move_without_jitter_is_exact(self):
        # Farb-Sample: der Stein erscheint AN DER MAUS und wird dort gelesen --
        # eine Streuung wuerde die Farbe an der falschen Stelle abgreifen.
        for _ in range(15):
            inp = FakeInput()
            with mock.patch.object(puzzle, '_input', inp), _fast():
                point = _bot(jitter=3)._move(310, 240, jitter=False)
            self.assertEqual(point, (310, 240))
            self.assertEqual(inp.moves[-1], (310, 240))

    def test_click_with_jitter_off_is_exact(self):
        inp = FakeInput()
        with mock.patch.object(puzzle, '_input', inp), _fast():
            point = _bot(jitter=3)._click(150, 90, jitter=False)
        self.assertEqual(point, (150, 90))


class TestSwitchedOffIsTheOldBehaviour(unittest.TestCase):
    def test_click_is_a_single_direct_call(self):
        bot = _bot()
        bot.human_mouse_enabled = False
        inp = FakeInput()
        with mock.patch.object(puzzle, '_input', inp), _fast():
            bot._click(400, 300)
        self.assertEqual(inp.moves, [])
        self.assertEqual(inp.clicks, [(400, 300, 'left')])

    def test_move_is_a_single_direct_jump(self):
        bot = _bot()
        bot.human_mouse_enabled = False
        inp = FakeInput()
        with mock.patch.object(puzzle, '_input', inp), _fast():
            bot._move(400, 300)
        self.assertEqual(inp.moves, [(400, 300)])


class TestNeverBreaksTheRun(unittest.TestCase):
    def test_failing_path_falls_back_to_a_direct_click(self):
        inp = FakeInput()
        with mock.patch.object(puzzle, '_input', inp), \
             mock.patch.object(human_mouse, 'click',
                               side_effect=RuntimeError('kaputt')), _fast():
            _bot()._click(400, 300)
        self.assertEqual(inp.clicks, [(400, 300, 'left')])

    def test_failing_move_falls_back_to_a_direct_jump(self):
        inp = FakeInput()
        with mock.patch.object(puzzle, '_input', inp), \
             mock.patch.object(human_mouse, 'move',
                               side_effect=RuntimeError('kaputt')), _fast():
            _bot()._move(400, 300)
        self.assertEqual(inp.moves, [(400, 300)])


class TestDefaultIsTheDirectJump(unittest.TestCase):
    """Seit 1.6.16 ist die Bahn AUS, solange sie niemand einschaltet.

    Gemessen kostete sie pro Aktion mehr, als das Bewegungsmuster wert war.
    Diese Tests fixieren, dass ein frisch gebauter Bot OHNE gesetzte Attribute
    exakt springt -- nicht faehrt und nicht streut.
    """

    def test_fresh_bot_clicks_directly_and_exactly(self):
        bot = puzzle.PuzzleBot.__new__(puzzle.PuzzleBot)
        inp = FakeInput()
        with mock.patch.object(puzzle, '_input', inp), _fast():
            bot._click(400, 300)
        self.assertEqual(inp.moves, [])
        self.assertEqual(inp.clicks, [(400, 300, 'left')])

    def test_fresh_bot_moves_directly(self):
        bot = puzzle.PuzzleBot.__new__(puzzle.PuzzleBot)
        inp = FakeInput()
        with mock.patch.object(puzzle, '_input', inp), _fast():
            bot._move(400, 300)
        self.assertEqual(inp.moves, [(400, 300)])

    def test_class_defaults(self):
        self.assertFalse(puzzle.PuzzleBot.human_mouse_enabled)
        self.assertEqual(puzzle.PuzzleBot.mouse_jitter_px, 0)


class TestButtonsAreNeverScattered(unittest.TestCase):
    """Die Knoepfe sind 45x17 px gross -- dort ist jede Streuung ein Fehlklick.

    Auch wenn jemand die Bahn samt Streuung bewusst einschaltet, muss
    ``_click_board_point`` (Ja / OK / Wegwerfen) den Punkt exakt treffen.
    """

    def _bot_with_geometry(self):
        bot = _bot(jitter=8)
        bot.board_size = (260, 170)
        bot.key_points = {}
        bot.puzzle_offset = (100, 50)
        bot.wincap = mock.Mock(offset_x=8, offset_y=30)
        return bot

    def test_board_point_click_hits_exactly(self):
        for _ in range(20):
            bot = self._bot_with_geometry()
            inp = FakeInput()
            with mock.patch.object(puzzle, '_input', inp), _fast():
                bot._click_board_point(lambda size, kp: (40, 20), 'confirm',
                                       'left')
            # 40 + 100 + 8 / 20 + 50 + 30
            self.assertEqual(inp.moves[-1], (148, 100))

    def test_cells_still_vary(self):
        # Gegenprobe: die 32-px-Zellen duerfen streuen, wenn die Bahn laeuft --
        # dort sitzt die Wiederholung, die man einem Bot ansieht.
        seen = set()
        for _ in range(30):
            inp = FakeInput()
            with mock.patch.object(puzzle, '_input', inp), _fast():
                seen.add(_bot(jitter=4)._click(400, 300))
        self.assertGreater(len(seen), 3)


if __name__ == '__main__':
    unittest.main()
