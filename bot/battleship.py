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
ROW_EMOJIS = ("1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟")
COL_EMOJI_HEADER = "".join(ROW_EMOJIS)
# Accepts either numeric "row-col" / "row col" / "row.col" (e.g. "4-2", "10 3") OR classic "B4", "J10"
COORD_RE = re.compile(
    r"^\s*(?:([A-Ja-j])\s*(10|[1-9])|(10|[1-9])[\s\-.,:/]+(10|[1-9]))\s*$"
)

ShotOutcome = Literal["repeat", "miss", "hit", "sunk"]
BattleMode = Literal["quick", "dm"]
BattleStage = Literal["lobby", "setup", "playing", "finished"]
BoardView = Literal["enemy", "own"]


def format_coord(r: int, c: int) -> str:
    return f"{r + 1}-{c + 1}"


def parse_coord(text: str) -> tuple[int, int] | None:
    """Parse coordinate like '4-2', '4 2', 'B4', or 'j10' into (row, col) 0-indexed."""
    m = COORD_RE.match(text)
    if not m:
        return None
    if m.group(1) is not None:
        col = COL_LABELS.index(m.group(1).upper())
        row = int(m.group(2)) - 1
        return row, col
    row = int(m.group(3)) - 1
    col = int(m.group(4)) - 1
    return row, col


@dataclass
class Board:
    ships: list[set[tuple[int, int]]] = field(default_factory=list)
    shots: set[tuple[int, int]] = field(default_factory=set)

    @classmethod
    def empty(cls) -> Board:
        return cls(ships=[], shots=set())

    @classmethod
    def generate_random(cls) -> Board:
        board = cls.empty()
        if not board.autofill_remaining():
            raise RuntimeError("Failed to generate random 10x10 Battleship board.")
        return board

    def _blocked_cells(self) -> set[tuple[int, int]]:
        blocked: set[tuple[int, int]] = set()
        for ship in self.ships:
            for sr, sc in ship:
                for dr in (-1, 0, 1):
                    for dc in (-1, 0, 1):
                        nr, nc = sr + dr, sc + dc
                        if 0 <= nr < BOARD_SIZE and 0 <= nc < BOARD_SIZE:
                            blocked.add((nr, nc))
        return blocked

    def next_ship_length(self) -> int | None:
        if len(self.ships) >= len(FLEET_SIZES):
            return None
        return FLEET_SIZES[len(self.ships)]

    def is_fleet_complete(self) -> bool:
        return len(self.ships) == len(FLEET_SIZES)

    def can_place(self, r: int, c: int, length: int, horizontal: bool) -> bool:
        if horizontal:
            if c + length > BOARD_SIZE:
                return False
            cells = {(r, c + i) for i in range(length)}
        else:
            if r + length > BOARD_SIZE:
                return False
            cells = {(r + i, c) for i in range(length)}

        return not (cells & self._blocked_cells())

    def place_ship(self, r: int, c: int, length: int, horizontal: bool) -> bool:
        if not self.can_place(r, c, length, horizontal):
            return False
        if horizontal:
            cells = {(r, c + i) for i in range(length)}
        else:
            cells = {(r + i, c) for i in range(length)}
        self.ships.append(cells)
        return True

    def undo_last_ship(self) -> bool:
        if not self.ships:
            return False
        self.ships.pop()
        return True

    def clear_ships(self) -> None:
        self.ships.clear()

    def autofill_remaining(self) -> bool:
        """Randomly place any remaining ships from FLEET_SIZES without touching existing ones."""
        if self.is_fleet_complete():
            return True

        remaining_lengths = FLEET_SIZES[len(self.ships) :]
        base_ships = [set(s) for s in self.ships]
        base_blocked = self._blocked_cells()

        for _ in range(400):
            blocked = set(base_blocked)
            added: list[set[tuple[int, int]]] = []
            ok = True

            for length in remaining_lengths:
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
                added.append(chosen)
                for sr, sc in chosen:
                    for dr in (-1, 0, 1):
                        for dc in (-1, 0, 1):
                            nr, nc = sr + dr, sc + dc
                            if 0 <= nr < BOARD_SIZE and 0 <= nc < BOARD_SIZE:
                                blocked.add((nr, nc))

            if ok:
                self.ships = base_ships + added
                return True

        return False

    def _ship_at(self, r: int, c: int) -> set[tuple[int, int]] | None:
        for ship in self.ships:
            if (r, c) in ship:
                return ship
        return None

    def is_ship_sunk(self, ship: set[tuple[int, int]]) -> bool:
        return ship.issubset(self.shots)

    def _mark_ship_perimeter(self, ship: set[tuple[int, int]]) -> None:
        """Auto-mark all cells surrounding a sunk ship as misses (no ship can touch it)."""
        for sr, sc in ship:
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    nr, nc = sr + dr, sc + dc
                    if (
                        0 <= nr < BOARD_SIZE
                        and 0 <= nc < BOARD_SIZE
                        and (nr, nc) not in ship
                    ):
                        self.shots.add((nr, nc))

    def shoot(self, r: int, c: int) -> ShotOutcome:
        if (r, c) in self.shots:
            return "repeat"
        self.shots.add((r, c))
        ship = self._ship_at(r, c)
        if ship is None:
            return "miss"
        if self.is_ship_sunk(ship):
            self._mark_ship_perimeter(ship)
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
            return "🟩" if reveal else "🌊"
        if (r, c) in self.shots:
            return "⬜"
        return "🌊"

    def render_labeled_grid(self, reveal: bool = False) -> str:
        lines = [f"⚓{COL_EMOJI_HEADER}"]
        for r in range(BOARD_SIZE):
            row_cells = "".join(
                self.cell_symbol(r, c, reveal=reveal) for c in range(BOARD_SIZE)
            )
            lines.append(f"{ROW_EMOJIS[r]}{row_cells}")
        return "\n".join(lines)


@dataclass
class BattleshipMatch:
    match_id: str
    chat_id: int
    p1_id: int
    p1_name: str
    mode: BattleMode = "quick"
    stage: BattleStage = "lobby"
    p2_id: int | None = None
    p2_name: str | None = None
    board1: Board = field(default_factory=Board.generate_random)
    board2: Board = field(default_factory=Board.generate_random)
    turn_user_id: int = 0
    selected_row: int | None = None
    last_log: str = "Бій розпочався! Стріляйте по полю суперника."
    finished: bool = False
    board_message_id: int | None = None

    # DM-mode per-player state
    p1_ready: bool = False
    p2_ready: bool = False
    p1_dm_msg_id: int | None = None
    p2_dm_msg_id: int | None = None
    p1_view: BoardView = "enemy"
    p2_view: BoardView = "enemy"
    p1_horizontal: bool = True
    p2_horizontal: bool = True
    p1_setup_row: int | None = None
    p2_setup_row: int | None = None
    p1_shot_row: int | None = None
    p2_shot_row: int | None = None

    def is_player(self, user_id: int) -> bool:
        return user_id == self.p1_id or (self.p2_id is not None and user_id == self.p2_id)

    def player_board(self, user_id: int) -> Board:
        return self.board1 if user_id == self.p1_id else self.board2

    def enemy_board(self, user_id: int) -> Board:
        return self.board2 if user_id == self.p1_id else self.board1

    def player_name(self, user_id: int) -> str:
        return self.p1_name if user_id == self.p1_id else (self.p2_name or "Гравець 2")

    def enemy_name(self, user_id: int) -> str:
        return (self.p2_name or "Гравець 2") if user_id == self.p1_id else self.p1_name

    def defender_board(self) -> Board:
        return self.board2 if self.turn_user_id == self.p1_id else self.board1

    def active_player_name(self) -> str:
        return self.p1_name if self.turn_user_id == self.p1_id else (self.p2_name or "Гравець 2")

    def defender_player_name(self) -> str:
        return (self.p2_name or "Гравець 2") if self.turn_user_id == self.p1_id else self.p1_name

    def get_view(self, user_id: int) -> BoardView:
        return self.p1_view if user_id == self.p1_id else self.p2_view

    def set_view(self, user_id: int, view: BoardView) -> None:
        if user_id == self.p1_id:
            self.p1_view = view
            self.p1_shot_row = None
        else:
            self.p2_view = view
            self.p2_shot_row = None

    def get_horizontal(self, user_id: int) -> bool:
        return self.p1_horizontal if user_id == self.p1_id else self.p2_horizontal

    def toggle_horizontal(self, user_id: int) -> bool:
        if user_id == self.p1_id:
            self.p1_horizontal = not self.p1_horizontal
            return self.p1_horizontal
        self.p2_horizontal = not self.p2_horizontal
        return self.p2_horizontal

    def get_setup_row(self, user_id: int) -> int | None:
        return self.p1_setup_row if user_id == self.p1_id else self.p2_setup_row

    def set_setup_row(self, user_id: int, row: int | None) -> None:
        if user_id == self.p1_id:
            self.p1_setup_row = row
        else:
            self.p2_setup_row = row

    def get_shot_row(self, user_id: int) -> int | None:
        return self.p1_shot_row if user_id == self.p1_id else self.p2_shot_row

    def set_shot_row(self, user_id: int, row: int | None) -> None:
        if user_id == self.p1_id:
            self.p1_shot_row = row
        else:
            self.p2_shot_row = row

    def is_ready(self, user_id: int) -> bool:
        return self.p1_ready if user_id == self.p1_id else self.p2_ready

    def set_ready(self, user_id: int, ready: bool) -> None:
        if user_id == self.p1_id:
            self.p1_ready = ready
        else:
            self.p2_ready = ready

    def get_dm_msg_id(self, user_id: int) -> int | None:
        return self.p1_dm_msg_id if user_id == self.p1_id else self.p2_dm_msg_id

    def set_dm_msg_id(self, user_id: int, msg_id: int) -> None:
        if user_id == self.p1_id:
            self.p1_dm_msg_id = msg_id
        else:
            self.p2_dm_msg_id = msg_id

    def switch_turn(self) -> None:
        assert self.p2_id is not None
        self.selected_row = None
        self.p1_shot_row = None
        self.p2_shot_row = None
        self.turn_user_id = self.p2_id if self.turn_user_id == self.p1_id else self.p1_id

    # --- Quick (Group) Mode Keyboards & Views ---

    def build_board_keyboard(self) -> InlineKeyboardMarkup:
        """2-step mobile-friendly keyboard (5 buttons/row) for group 10x10 Battleship."""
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
                        text="👀 Моє поле (в ЛС)",
                        callback_data=f"bs_peek:{self.match_id}",
                    ),
                    InlineKeyboardButton(
                        text="🏳️ Здатися",
                        callback_data=f"bs_forfeit:{self.match_id}",
                    ),
                ]
            )
        else:
            r = self.selected_row
            target_board = self.defender_board()
            rows.append(
                [
                    InlineKeyboardButton(
                        text=f"{r + 1}-{c + 1} {target_board.cell_symbol(r, c, reveal=False)}",
                        callback_data=f"bs_shot:{self.match_id}:{r}:{c}",
                    )
                    for c in range(0, 5)
                ]
            )
            rows.append(
                [
                    InlineKeyboardButton(
                        text=f"{r + 1}-{c + 1} {target_board.cell_symbol(r, c, reveal=False)}",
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
            f"Обери стовпець (1–10) у <b>рядку {self.selected_row + 1}</b> (або напиши <code>4-2</code> / <code>B4</code>):"
            if self.selected_row is not None
            else "Обери рядок кнопкою нижче або напиши координату (напр. <code>4-2</code> або <code>B4</code>):"
        )
        return (
            "⚓ <b>Морський бій (10×10)</b>\n"
            f"🚢 <b>{p1}</b>: {self.board1.remaining_hp()}/20 ❤️ (кор.: {self.board1.remaining_ships()})\n"
            f"🚢 <b>{p2}</b>: {self.board2.remaining_hp()}/20 ❤️ (кор.: {self.board2.remaining_ships()})\n\n"
            f"<b>Поле {defender}:</b>\n"
            f"{grid}\n"
            "<i>🌊 вода • ⬜ мимо • 🔥 поранено • 💥 потоплено</i>\n\n"
            f"📜 {self.last_log}\n"
            f"🎯 Хід: <b>{active}</b> — {prompt}"
        )

    # --- DM Mode: Manual Setup Keyboards & Views ---

    def render_dm_setup_text(self, user_id: int, notice: str = "") -> str:
        board = self.player_board(user_id)
        enemy = escape(self.enemy_name(user_id))
        grid = board.render_labeled_grid(reveal=True)
        next_len = board.next_ship_length()
        orient_label = "➡️ Горизонтально" if self.get_horizontal(user_id) else "⬇️ Вертикально"

        if self.is_ready(user_id):
            status_line = "✅ <b>Ти готовий до бою!</b> Чекаємо, поки суперник завершить розстановку..."
        elif next_len is None:
            status_line = "🎉 <b>Усі 10 кораблів розставлено!</b> Натисни «✅ Готовий до бою!» або скасуй останній."
        else:
            sel = self.get_setup_row(user_id)
            where = (
                f"Обери стовпець (1–10) у <b>рядку {sel + 1}</b> (початок корабля):"
                if sel is not None
                else "Обери рядок кнопкою або напиши координату (напр. <code>4-2</code> або <code>B4</code>):"
            )
            status_line = (
                f"🚢 Корабель <b>{len(board.ships) + 1}/10</b>: "
                f"<b>{next_len}-палубний</b> ({orient_label})\n"
                f"<i>Кораблі не можуть торкатися навіть кутами.</i>\n{where}"
            )

        notice_line = f"\n⚠️ {escape(notice)}\n" if notice else "\n"
        return (
            f"⚓ <b>Розстановка флоту (10×10)</b> vs <b>{enemy}</b>\n\n"
            f"{grid}\n"
            "<i>🌊 вода • 🟩 твій корабель</i>"
            f"{notice_line}"
            f"{status_line}"
        )

    def build_dm_setup_keyboard(self, user_id: int) -> InlineKeyboardMarkup:
        board = self.player_board(user_id)
        rows: list[list[InlineKeyboardButton]] = []

        if self.is_ready(user_id):
            return InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="🏳️ Скасувати бій",
                            callback_data=f"bs_forfeit:{self.match_id}",
                        )
                    ]
                ]
            )

        next_len = board.next_ship_length()
        if next_len is None:
            rows.append(
                [
                    InlineKeyboardButton(
                        text="✅ Готовий до бою!",
                        callback_data=f"bs_ready:{self.match_id}",
                    )
                ]
            )
            rows.append(
                [
                    InlineKeyboardButton(
                        text="↩️ Скасувати останній",
                        callback_data=f"bs_undo:{self.match_id}",
                    ),
                    InlineKeyboardButton(
                        text="🧹 Очистити все",
                        callback_data=f"bs_clear:{self.match_id}",
                    ),
                ]
            )
            return InlineKeyboardMarkup(inline_keyboard=rows)

        sel_row = self.get_setup_row(user_id)
        if sel_row is None:
            rows.append(
                [
                    InlineKeyboardButton(
                        text=f"Ряд {r + 1}",
                        callback_data=f"bs_srow:{self.match_id}:{r}",
                    )
                    for r in range(0, 5)
                ]
            )
            rows.append(
                [
                    InlineKeyboardButton(
                        text=f"Ряд {r + 1}",
                        callback_data=f"bs_srow:{self.match_id}:{r}",
                    )
                    for r in range(5, 10)
                ]
            )
        else:
            rows.append(
                [
                    InlineKeyboardButton(
                        text=f"{sel_row + 1}-{c + 1} {board.cell_symbol(sel_row, c, reveal=True)}",
                        callback_data=f"bs_place:{self.match_id}:{sel_row}:{c}",
                    )
                    for c in range(0, 5)
                ]
            )
            rows.append(
                [
                    InlineKeyboardButton(
                        text=f"{sel_row + 1}-{c + 1} {board.cell_symbol(sel_row, c, reveal=True)}",
                        callback_data=f"bs_place:{self.match_id}:{sel_row}:{c}",
                    )
                    for c in range(5, 10)
                ]
            )
            rows.append(
                [
                    InlineKeyboardButton(
                        text="⬅️ Інший ряд",
                        callback_data=f"bs_sback:{self.match_id}",
                    )
                ]
            )

        orient_btn = "🔄 ➡️ Горизонтально" if self.get_horizontal(user_id) else "🔄 ⬇️ Вертикально"
        rows.append(
            [
                InlineKeyboardButton(text=orient_btn, callback_data=f"bs_orient:{self.match_id}"),
                InlineKeyboardButton(text="🎲 Авто-розстановка", callback_data=f"bs_auto:{self.match_id}"),
            ]
        )
        ctrl_row: list[InlineKeyboardButton] = []
        if board.ships:
            ctrl_row.append(
                InlineKeyboardButton(text="↩️ Назад", callback_data=f"bs_undo:{self.match_id}")
            )
            ctrl_row.append(
                InlineKeyboardButton(text="🧹 Очистити", callback_data=f"bs_clear:{self.match_id}")
            )
        ctrl_row.append(
            InlineKeyboardButton(text="🏳️ Здатися", callback_data=f"bs_forfeit:{self.match_id}")
        )
        rows.append(ctrl_row)
        return InlineKeyboardMarkup(inline_keyboard=rows)

    # --- DM Mode: Dual-Board Battle Keyboards & Views ---

    def render_dm_battle_text(self, user_id: int) -> str:
        my_board = self.player_board(user_id)
        opp_board = self.enemy_board(user_id)
        opp_name = escape(self.enemy_name(user_id))
        view = self.get_view(user_id)
        is_my_turn = self.turn_user_id == user_id

        if view == "own":
            board_title = "🚢 <b>ТВОЄ ПОЛЕ</b> (видно твої кораблі та постріли ворога):"
            grid = my_board.render_labeled_grid(reveal=True)
        else:
            board_title = f"🎯 <b>ПОЛЕ СУПЕРНИКА ({opp_name})</b>:"
            grid = opp_board.render_labeled_grid(reveal=False)

        if is_my_turn:
            shot_row = self.get_shot_row(user_id)
            if view == "own":
                turn_line = "🎯 <b>ТВІЙ ХІД!</b> Перемкнись на поле суперника (або напиши <code>4-2</code> / <code>B4</code>)."
            elif shot_row is not None:
                turn_line = f"🎯 <b>ТВІЙ ХІД!</b> Обери стовпець (1–10) у <b>рядку {shot_row + 1}</b>:"
            else:
                turn_line = "🎯 <b>ТВІЙ ХІД!</b> Обери рядок нижче або напиши координату (напр. <code>4-2</code>):"
        else:
            turn_line = f"⏳ Зараз хід <b>{opp_name}</b>… (можеш поки переглядати своє поле!)"

        legend = (
            "<i>🌊 вода • 🟩 корабель • ⬜ мимо • 🔥 поранено • 💥 потоплено</i>"
            if view == "own"
            else "<i>🌊 вода • ⬜ мимо • 🔥 поранено • 💥 потоплено</i>"
        )
        return (
            f"⚓ <b>Морський бій (10×10)</b> vs <b>{opp_name}</b>\n"
            f"🚢 Твій флот: <b>{my_board.remaining_hp()}/20 ❤️</b> (кор.: {my_board.remaining_ships()})\n"
            f"🎯 Флот ворога: <b>{opp_board.remaining_hp()}/20 ❤️</b> (кор.: {opp_board.remaining_ships()})\n\n"
            f"{board_title}\n"
            f"{grid}\n"
            f"{legend}\n\n"
            f"📜 {self.last_log}\n"
            f"{turn_line}"
        )

    def build_dm_battle_keyboard(self, user_id: int) -> InlineKeyboardMarkup:
        view = self.get_view(user_id)
        is_my_turn = self.turn_user_id == user_id
        rows: list[list[InlineKeyboardButton]] = []

        if view == "enemy" and is_my_turn:
            shot_row = self.get_shot_row(user_id)
            if shot_row is None:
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
            else:
                opp_board = self.enemy_board(user_id)
                rows.append(
                    [
                        InlineKeyboardButton(
                            text=f"{shot_row + 1}-{c + 1} {opp_board.cell_symbol(shot_row, c, reveal=False)}",
                            callback_data=f"bs_shot:{self.match_id}:{shot_row}:{c}",
                        )
                        for c in range(0, 5)
                    ]
                )
                rows.append(
                    [
                        InlineKeyboardButton(
                            text=f"{shot_row + 1}-{c + 1} {opp_board.cell_symbol(shot_row, c, reveal=False)}",
                            callback_data=f"bs_shot:{self.match_id}:{shot_row}:{c}",
                        )
                        for c in range(5, 10)
                    ]
                )
                rows.append(
                    [
                        InlineKeyboardButton(
                            text="⬅️ Інший ряд",
                            callback_data=f"bs_back:{self.match_id}",
                        )
                    ]
                )

        toggle_btn = (
            InlineKeyboardButton(
                text="🎯 Поле суперника",
                callback_data=f"bs_view:{self.match_id}:enemy",
            )
            if view == "own"
            else InlineKeyboardButton(
                text="🚢 Моє поле",
                callback_data=f"bs_view:{self.match_id}:own",
            )
        )
        rows.append(
            [
                toggle_btn,
                InlineKeyboardButton(
                    text="🏳️ Здатися",
                    callback_data=f"bs_forfeit:{self.match_id}",
                ),
            ]
        )
        return InlineKeyboardMarkup(inline_keyboard=rows)

    def render_gameover_text(self, winner_name: str, reason: str) -> str:
        p1 = escape(self.p1_name)
        p2 = escape(self.p2_name or "Гравець 2")
        return (
            f"🏆 <b>МОРСЬКИЙ БІЙ (10×10) ЗАВЕРШЕНО!</b>\n"
            f"Переможець: <b>{escape(winner_name)}</b> ({reason})\n\n"
            f"🚢 <b>Флот {p1}:</b>\n{self.board1.render_labeled_grid(reveal=True)}\n\n"
            f"🚢 <b>Флот {p2}:</b>\n{self.board2.render_labeled_grid(reveal=True)}"
        )
