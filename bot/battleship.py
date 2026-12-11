from __future__ import annotations

import re
import secrets
from dataclasses import dataclass, field
from html import escape
from typing import Literal

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

BOARD_SIZE = 10
# Classic 10x10 fleet: 1x4, 2x3, 3x2, 4x1 (10 ships, 20 HP total)
FLEET_SIZES = (4, 3, 3, 2, 2, 2, 1, 1, 1, 1)
COL_LABELS = ("A", "B", "C", "D", "E", "F", "G", "H", "I", "J")
COORD_RE = re.compile(r"^\s*([A-Ja-j])\s*(10|[1-9])\s*$")

ShotOutcome = Literal["repeat", "miss", "hit", "sunk"]


def format_coord(r: int, c: int) -> str:
    return f"{COL_LABELS[c]}{r + 1}"


def parse_coord(text: str) -> tuple[int, int] | None:
    """Parse human coordinate like 'B4' or 'j10' into (row, col) 0-indexed."""
    m = COORD_RE.match(text)
    if not m:
        return None
    col = COL_LABELS.index(m.group(1).upper())
    row = int(m.group(2)) - 1
    return row, col


@dataclass
class Board:
    ships: list[set[tuple[int, int]]]
    shots: set[tuple[int, int]] = field(default_factory=set)

    @classmethod
    def generate_random(cls) -> Board:
        """Place the classic 10-ship fleet on a 10x10 grid with no touching (including diagonals)."""
        for _ in range(500):
            blocked: set[tuple[int, int]] = set()
            ships: list[set[tuple[int, int]]] = []
            ok = True

            for length in FLEET_SIZES:
                candidates: list[set[tuple[int, int]]] = []
                for r in range(BOARD_SIZE):
                    for c in range(BOARD_SIZE):
                        if c + length <= BOARD_SIZE:
                            cells = {(r, c + i) for i in range(length)}
                            if not (cells & blocked):
                                candidates.append(cells)
                        if length > 1 and r + length <= BOARD_SIZE:
                            cells = {(r + i, c) for i in range(length)}
                            if not (cells & blocked):
                                candidates.append(cells)

                if not candidates:
                    ok = False
                    break

                chosen = secrets.choice(candidates)
                ships.append(chosen)
                for sr, sc in chosen:
                    for dr in (-1, 0, 1):
                        for dc in (-1, 0, 1):
                            nr, nc = sr + dr, sc + dc
                            if 0 <= nr < BOARD_SIZE and 0 <= nc < BOARD_SIZE:
                                blocked.add((nr, nc))

            if ok:
                return cls(ships=ships)

        raise RuntimeError("Failed to generate random 10x10 Battleship board.")

    def _ship_at(self, r: int, c: int) -> set[tuple[int, int]] | None:
        for ship in self.ships:
            if (r, c) in ship:
                return ship
        return None

    def is_ship_sunk(self, ship: set[tuple[int, int]]) -> bool:
        return ship.issubset(self.shots)

    def shoot(self, r: int, c: int) -> ShotOutcome:
        if (r, c) in self.shots:
            return "repeat"
        self.shots.add((r, c))
        ship = self._ship_at(r, c)
        if ship is None:
            return "miss"
        if self.is_ship_sunk(ship):
            return "sunk"
        return "hit"

    def remaining_hp(self) -> int:
        total = sum(len(s) for s in self.ships)
        hits = sum(1 for s in self.ships for cell in s if cell in self.shots)
        return total - hits

    def remaining_ships(self) -> int:
        return sum(1 for s in self.ships if not self.is_ship_sunk(s))

    def cell_symbol(self, r: int, c: int, reveal: bool = False) -> str:
        ship = self._ship_at(r, c)
        if ship is not None:
            if self.is_ship_sunk(ship):
                return "💥"
            if (r, c) in self.shots:
                return "🔥"
            return "🚢" if reveal else "🌊"
        if (r, c) in self.shots:
            return "⚪"
        return "🌊"

    def render_labeled_grid(self, reveal: bool = False) -> str:
        header = "   " + " ".join(COL_LABELS)
        lines = [header]
        for r in range(BOARD_SIZE):
            row_cells = "".join(
                self.cell_symbol(r, c, reveal=reveal) for c in range(BOARD_SIZE)
            )
            lines.append(f"{r + 1:>2} {row_cells}")
        return "\n".join(lines)


@dataclass
class BattleshipMatch:
    match_id: str
    chat_id: int
    p1_id: int
    p1_name: str
    p2_id: int | None = None
    p2_name: str | None = None
    board1: Board = field(default_factory=Board.generate_random)
    board2: Board = field(default_factory=Board.generate_random)
    turn_user_id: int = 0
    selected_row: int | None = None
    last_log: str = "Бій розпочався! Стріляйте по полю суперника."
    finished: bool = False
    board_message_id: int | None = None

    def defender_board(self) -> Board:
        return self.board2 if self.turn_user_id == self.p1_id else self.board1

    def active_player_name(self) -> str:
        return self.p1_name if self.turn_user_id == self.p1_id else (self.p2_name or "Гравець 2")

    def defender_player_name(self) -> str:
        return (self.p2_name or "Гравець 2") if self.turn_user_id == self.p1_id else self.p1_name

    def switch_turn(self) -> None:
        assert self.p2_id is not None
        self.selected_row = None
        self.turn_user_id = self.p2_id if self.turn_user_id == self.p1_id else self.p1_id

    def build_board_keyboard(self) -> InlineKeyboardMarkup:
        """2-step mobile-friendly keyboard (5 buttons/row) for 10x10 coordinates."""
        rows: list[list[InlineKeyboardButton]] = []
        if self.selected_row is None:
            rows.append(
                [
                    InlineKeyboardButton(
                        text=f"Ряд {r + 1}",
                        callback_data=f"bs_row:{self.match_id}:{r}",
                    )
                    for r in range(0, 5)
                ]
            )
            rows.append(
                [
                    InlineKeyboardButton(
                        text=f"Ряд {r + 1}",
                        callback_data=f"bs_row:{self.match_id}:{r}",
                    )
                    for r in range(5, 10)
                ]
            )
            rows.append(
                [
                    InlineKeyboardButton(
                        text="🏳️ Здатися",
                        callback_data=f"bs_forfeit:{self.match_id}",
                    )
                ]
            )
        else:
            r = self.selected_row
            target_board = self.defender_board()
            rows.append(
                [
                    InlineKeyboardButton(
                        text=f"{COL_LABELS[c]}{r + 1} {target_board.cell_symbol(r, c, reveal=False)}",
                        callback_data=f"bs_shot:{self.match_id}:{r}:{c}",
                    )
                    for c in range(0, 5)
                ]
            )
            rows.append(
                [
                    InlineKeyboardButton(
                        text=f"{COL_LABELS[c]}{r + 1} {target_board.cell_symbol(r, c, reveal=False)}",
                        callback_data=f"bs_shot:{self.match_id}:{r}:{c}",
                    )
                    for c in range(5, 10)
                ]
            )
            rows.append(
                [
                    InlineKeyboardButton(
                        text="⬅️ Інший ряд",
                        callback_data=f"bs_back:{self.match_id}",
                    ),
                    InlineKeyboardButton(
                        text="🏳️ Здатися",
                        callback_data=f"bs_forfeit:{self.match_id}",
                    ),
                ]
            )
        return InlineKeyboardMarkup(inline_keyboard=rows)

    def render_status_text(self) -> str:
        p1 = escape(self.p1_name)
        p2 = escape(self.p2_name or "???")
        active = escape(self.active_player_name())
        defender = escape(self.defender_player_name())
        grid = self.defender_board().render_labeled_grid(reveal=False)
        prompt = (
            f"Обери стовпець у <b>рядку {self.selected_row + 1}</b> (або напиши координату в чат, напр. <code>B4</code>):"
            if self.selected_row is not None
            else "Обери рядок кнопкою нижче або просто напиши координату в чат (напр. <code>B4</code>):"
        )
        return (
            "⚓ <b>Морський бій (10×10)</b>\n"
            f"🚢 <b>{p1}</b>: {self.board1.remaining_hp()}/20 ❤️ (кор.: {self.board1.remaining_ships()})\n"
            f"🚢 <b>{p2}</b>: {self.board2.remaining_hp()}/20 ❤️ (кор.: {self.board2.remaining_ships()})\n\n"
            f"<b>Поле {defender}:</b>\n"
            f"<pre>{grid}</pre>\n"
            f"📜 {self.last_log}\n"
            f"🎯 Хід: <b>{active}</b> — {prompt}"
        )

    def render_gameover_text(self, winner_name: str, reason: str) -> str:
        p1 = escape(self.p1_name)
        p2 = escape(self.p2_name or "Гравець 2")
        return (
            f"🏆 <b>МОРСЬКИЙ БІЙ (10×10) ЗАВЕРШЕНО!</b>\n"
            f"Переможець: <b>{escape(winner_name)}</b> ({reason})\n\n"
            f"🚢 <b>Флот {p1}:</b>\n<pre>{self.board1.render_labeled_grid(reveal=True)}</pre>\n"
            f"🚢 <b>Флот {p2}:</b>\n<pre>{self.board2.render_labeled_grid(reveal=True)}</pre>"
        )
