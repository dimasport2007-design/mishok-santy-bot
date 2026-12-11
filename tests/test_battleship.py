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
        self.assertEqual(parse_coord("4-2"), (3, 1))
        self.assertEqual(parse_coord("10 10"), (9, 9))
        self.assertIsNone(parse_coord("K1"))
        self.assertIsNone(parse_coord("A11"))
        self.assertIsNone(parse_coord("11-1"))
        self.assertEqual(format_coord(3, 1), "4-2")
        self.assertEqual(format_coord(9, 9), "10-10")

    def test_shooting_and_keyboard_limits(self) -> None:
        board = Board(ships=[{(0, 0), (0, 1)}, {(5, 5)}])
        self.assertEqual(board.shoot(2, 2), "miss")
        self.assertEqual(board.shoot(2, 2), "repeat")
        self.assertEqual(board.shoot(0, 0), "hit")
        # Not sunk yet -> perimeter around (0, 0) stays unmarked
        self.assertEqual(board.cell_symbol(1, 0), "🌊")
        self.assertEqual(board.shoot(0, 1), "sunk")
        # Sunk 2-deck corner ship -> all 4 surrounding cells become ⬜
        for cell in ((0, 2), (1, 0), (1, 1), (1, 2)):
            self.assertEqual(board.cell_symbol(*cell), "⬜")
            self.assertEqual(board.shoot(*cell), "repeat")
        self.assertEqual(board.remaining_hp(), 1)
        self.assertEqual(board.remaining_ships(), 1)
        self.assertEqual(board.shoot(5, 5), "sunk")
        # Sunk 1-deck center ship -> all 8 surrounding cells become ⬜
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == 0 and dc == 0:
                    self.assertEqual(board.cell_symbol(5, 5), "💥")
                else:
                    self.assertEqual(board.cell_symbol(5 + dr, 5 + dc), "⬜")
        self.assertEqual(board.remaining_hp(), 0)

        # Sunk 4-deck ship in the interior -> all 14 perimeter cells become ⬜
        b4 = Board(ships=[{(4, 3), (4, 4), (4, 5), (4, 6)}])
        for c in (3, 4, 5):
            self.assertEqual(b4.shoot(4, c), "hit")
        self.assertEqual(b4.shoot(4, 6), "sunk")
        expected_halo = {
            (r, c)
            for r in (3, 4, 5)
            for c in range(2, 8)
            if not (r == 4 and 3 <= c <= 6)
        }
        self.assertEqual(len(expected_halo), 14)
        for cell in expected_halo:
            self.assertEqual(b4.cell_symbol(*cell), "⬜")
        # Cells outside the perimeter remain untouched water
        self.assertEqual(b4.cell_symbol(2, 4), "🌊")
        self.assertEqual(b4.cell_symbol(4, 1), "🌊")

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

    def test_manual_placement_autofill_and_dm_views(self) -> None:
        b = Board.empty()
        self.assertEqual(b.next_ship_length(), 4)
        # Out of bounds horizontally at col 8
        self.assertFalse(b.place_ship(0, 8, 4, horizontal=True))
        # Valid 4-cell horizontal ship at A1..D1
        self.assertTrue(b.place_ship(0, 0, 4, horizontal=True))
        self.assertEqual(b.next_ship_length(), 3)
        # Diagonal touch at E2 (row 1, col 4) must be rejected
        self.assertFalse(b.place_ship(1, 4, 3, horizontal=True))
        # Valid 3-cell vertical ship at A3..A5
        self.assertTrue(b.place_ship(2, 0, 3, horizontal=False))
        self.assertTrue(b.undo_last_ship())
        self.assertEqual(len(b.ships), 1)

        # Autofill remaining 9 ships cleanly
        self.assertTrue(b.autofill_remaining())
        self.assertTrue(b.is_fleet_complete())
        self.assertEqual(b.remaining_hp(), 20)

        match = BattleshipMatch(
            match_id="dm1234",
            chat_id=-100,
            p1_id=10,
            p1_name="Дмитро",
            p2_id=20,
            p2_name="Ваня",
            mode="dm",
            stage="playing",
            turn_user_id=10,
        )
        # Setup & battle keyboards respect Telegram's 8-buttons-per-row limit
        for row in match.build_dm_setup_keyboard(10).inline_keyboard:
            self.assertLessEqual(len(row), 8)
        for row in match.build_dm_battle_keyboard(10).inline_keyboard:
            self.assertLessEqual(len(row), 8)

        # Toggle between enemy and own view
        self.assertIn("ПОЛЕ СУПЕРНИКА", match.render_dm_battle_text(10))
        match.set_view(10, "own")
        self.assertIn("ТВОЄ ПОЛЕ", match.render_dm_battle_text(10))
        for row in match.build_dm_battle_keyboard(10).inline_keyboard:
            self.assertLessEqual(len(row), 8)


if __name__ == "__main__":
    unittest.main()
