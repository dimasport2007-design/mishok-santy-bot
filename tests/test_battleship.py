import unittest

from bot.battleship import (
    BOARD_SIZE,
    FLEET_SIZES,
    BattleshipMatch,
    Board,
    format_coord,
    parse_coord,
)


class TestBattleship(unittest.TestCase):
    def test_random_10x10_fleet_invariants(self) -> None:
        for _ in range(30):
            board = Board.generate_random()
            self.assertEqual(len(board.ships), len(FLEET_SIZES))
            self.assertEqual(sorted((len(s) for s in board.ships), reverse=True), list(FLEET_SIZES))
            self.assertEqual(board.remaining_hp(), 20)
            self.assertEqual(board.remaining_ships(), 10)

            # Verify no two distinct ships overlap or touch (including diagonals)
            for i, s1 in enumerate(board.ships):
                for j, s2 in enumerate(board.ships):
                    if i >= j:
                        continue
                    for r1, c1 in s1:
                        for r2, c2 in s2:
                            self.assertTrue(
                                max(abs(r1 - r2), abs(c1 - c2)) > 1,
                                f"Ships {i} and {j} touch at {(r1, c1)} and {(r2, c2)}",
                            )

    def test_coord_parsing_and_formatting(self) -> None:
        self.assertEqual(parse_coord("A1"), (0, 0))
        self.assertEqual(parse_coord("j10"), (9, 9))
        self.assertEqual(parse_coord(" b 4 "), (3, 1))
        self.assertIsNone(parse_coord("K1"))
        self.assertIsNone(parse_coord("A11"))
        self.assertEqual(format_coord(3, 1), "B4")
        self.assertEqual(format_coord(9, 9), "J10")

    def test_shooting_and_keyboard_limits(self) -> None:
        board = Board(ships=[{(0, 0), (0, 1)}, {(5, 5)}])
        self.assertEqual(board.shoot(2, 2), "miss")
        self.assertEqual(board.shoot(2, 2), "repeat")
        self.assertEqual(board.shoot(0, 0), "hit")
        self.assertEqual(board.shoot(0, 1), "sunk")
        self.assertEqual(board.remaining_hp(), 1)
        self.assertEqual(board.remaining_ships(), 1)
        self.assertEqual(board.shoot(5, 5), "sunk")
        self.assertEqual(board.remaining_hp(), 0)

        match = BattleshipMatch(
            match_id="abc123",
            chat_id=-1,
            p1_id=1,
            p1_name="Аня",
            p2_id=2,
            p2_name="Богдан",
            turn_user_id=1,
        )
        # Verify row picker & col picker respect Telegram's 8-buttons-per-row limit
        kb1 = match.build_board_keyboard()
        for row in kb1.inline_keyboard:
            self.assertLessEqual(len(row), 8)
        match.selected_row = 3
        kb2 = match.build_board_keyboard()
        for row in kb2.inline_keyboard:
            self.assertLessEqual(len(row), 8)
        self.assertEqual(len(board.render_labeled_grid().splitlines()), BOARD_SIZE + 1)


if __name__ == "__main__":
    unittest.main()
