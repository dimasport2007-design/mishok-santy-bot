from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import aiosqlite

GameStatus = Literal["open", "drawn", "cancelled"]
MessageDirection = Literal["santa_to_target", "target_to_santa"]
BotMode = Literal["santa", "everyday"]


@dataclass(frozen=True)
class Game:
    id: int
    chat_id: int
    chat_title: str
    title: str
    creator_id: int
    status: GameStatus
    control_message_id: int | None
    created_at: str
    drawn_at: str | None


@dataclass(frozen=True)
class Participant:
    game_id: int
    user_id: int
    full_name: str
    username: str | None
    joined_at: str
    wishlist: str | None = None


@dataclass(frozen=True)
class AssignmentView:
    game: Game
    giver: Participant
    receiver: Participant


@dataclass(frozen=True)
class UserGameSummary:
    game: Game
    receiver: Participant | None
    my_wishlist: str | None = None


@dataclass(frozen=True)
class PrizeWinner:
    prize_key: str
    user_id: int
    full_name: str
    username: str | None
    chat_id: int
    claimed_at: str


@dataclass(frozen=True)
class UserChatStats:
    chat_id: int
    user_id: int
    full_name: str
    username: str | None
    messages_count: int
    swear_count: int
    typo_count: int
    caps_count: int


@dataclass(frozen=True)
class GroupThemeBackup:
    chat_id: int
    theme_name: str
    original_title: str | None
    original_photo: bytes | None


@dataclass(frozen=True)
class Reminder:
    id: int
    chat_id: int
    user_id: int
    full_name: str
    username: str | None
    text: str
    due_at: int
    created_at: str


@dataclass(frozen=True)
class ChatQuote:
    id: int
    chat_id: int
    author_id: int | None
    author_name: str
    author_username: str | None
    text: str
    saved_by_id: int
    created_at: str


@dataclass(frozen=True)
class ChatNote:
    id: int
    chat_id: int
    author_id: int
    author_name: str
    text: str
    created_at: str


@dataclass(frozen=True)
class ChatBirthday:
    chat_id: int
    user_id: int
    full_name: str
    username: str | None
    day: int
    month: int
    last_congratulated_year: int | None


@dataclass(frozen=True)
class Meetup:
    id: int
    chat_id: int
    title: str
    creator_id: int
    created_at: str


@dataclass(frozen=True)
class MeetupRsvp:
    meetup_id: int
    user_id: int
    full_name: str
    username: str | None
    status: Literal["yes", "maybe", "no"]


@dataclass(frozen=True)
class ChatDebt:
    id: int
    chat_id: int
    creditor_id: int
    creditor_name: str
    debtor_id: int | None
    debtor_name: str
    amount: float
    currency: str
    reason: str
    created_at: str


@dataclass(frozen=True)
class DuelStat:
    chat_id: int
    user_id: int
    full_name: str
    username: str | None
    wins: int
    losses: int
    best_ms: int | None


@dataclass(frozen=True)
class DailyTitleRecord:
    chat_id: int
    day_key: str
    user_id: int
    full_name: str
    username: str | None
    title: str


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS games (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id INTEGER NOT NULL,
    chat_title TEXT NOT NULL,
    title TEXT NOT NULL,
    creator_id INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'drawn', 'cancelled')),
    control_message_id INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    drawn_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_games_chat_status ON games(chat_id, status);

CREATE TABLE IF NOT EXISTS participants (
    game_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    full_name TEXT NOT NULL,
    username TEXT,
    joined_at TEXT NOT NULL DEFAULT (datetime('now')),
    wishlist TEXT,
    PRIMARY KEY (game_id, user_id),
    FOREIGN KEY (game_id) REFERENCES games(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS assignments (
    game_id INTEGER NOT NULL,
    giver_id INTEGER NOT NULL,
    receiver_id INTEGER NOT NULL,
    PRIMARY KEY (game_id, giver_id),
    UNIQUE (game_id, receiver_id),
    CHECK (giver_id != receiver_id),
    FOREIGN KEY (game_id) REFERENCES games(id) ON DELETE CASCADE,
    FOREIGN KEY (game_id, giver_id) REFERENCES participants(game_id, user_id) ON DELETE CASCADE,
    FOREIGN KEY (game_id, receiver_id) REFERENCES participants(game_id, user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS anon_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER NOT NULL,
    sender_id INTEGER NOT NULL,
    recipient_id INTEGER NOT NULL,
    direction TEXT NOT NULL CHECK (direction IN ('santa_to_target', 'target_to_santa')),
    content_type TEXT NOT NULL DEFAULT 'text',
    body TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (game_id) REFERENCES games(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS claimed_prizes (
    prize_key TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    full_name TEXT NOT NULL,
    username TEXT,
    chat_id INTEGER NOT NULL,
    claimed_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS chat_user_stats (
    chat_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    full_name TEXT NOT NULL,
    username TEXT,
    messages_count INTEGER NOT NULL DEFAULT 0,
    swear_count INTEGER NOT NULL DEFAULT 0,
    typo_count INTEGER NOT NULL DEFAULT 0,
    caps_count INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (chat_id, user_id)
);

CREATE TABLE IF NOT EXISTS chat_user_words (
    chat_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    word TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (chat_id, user_id, word)
);

CREATE TABLE IF NOT EXISTS chat_settings (
    chat_id INTEGER PRIMARY KEY,
    roast_enabled INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS group_theme_state (
    chat_id INTEGER PRIMARY KEY,
    theme_name TEXT NOT NULL,
    original_title TEXT,
    original_photo BLOB,
    activated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS bot_state (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chat_modes (
    chat_id INTEGER PRIMARY KEY,
    mode TEXT NOT NULL CHECK (mode IN ('santa', 'everyday'))
);

CREATE TABLE IF NOT EXISTS reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    full_name TEXT NOT NULL,
    username TEXT,
    text TEXT NOT NULL,
    due_at INTEGER NOT NULL,
    delivered INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_reminders_due ON reminders(delivered, due_at);

CREATE TABLE IF NOT EXISTS chat_quotes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id INTEGER NOT NULL,
    author_id INTEGER,
    author_name TEXT NOT NULL,
    author_username TEXT,
    text TEXT NOT NULL,
    saved_by_id INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_quotes_chat ON chat_quotes(chat_id);

CREATE TABLE IF NOT EXISTS chat_notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id INTEGER NOT NULL,
    author_id INTEGER NOT NULL,
    author_name TEXT NOT NULL,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_notes_chat ON chat_notes(chat_id);

CREATE TABLE IF NOT EXISTS chat_birthdays (
    chat_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    full_name TEXT NOT NULL,
    username TEXT,
    day INTEGER NOT NULL,
    month INTEGER NOT NULL,
    last_congratulated_year INTEGER,
    PRIMARY KEY (chat_id, user_id)
);

CREATE TABLE IF NOT EXISTS meetups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    creator_id INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS meetup_rsvps (
    meetup_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    full_name TEXT NOT NULL,
    username TEXT,
    status TEXT NOT NULL CHECK (status IN ('yes', 'maybe', 'no')),
    PRIMARY KEY (meetup_id, user_id),
    FOREIGN KEY (meetup_id) REFERENCES meetups(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS chat_debts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id INTEGER NOT NULL,
    creditor_id INTEGER NOT NULL,
    creditor_name TEXT NOT NULL,
    debtor_id INTEGER,
    debtor_name TEXT NOT NULL,
    amount REAL NOT NULL,
    currency TEXT NOT NULL DEFAULT 'крон',
    reason TEXT NOT NULL DEFAULT '',
    paid INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_debts_chat_paid ON chat_debts(chat_id, paid);

CREATE TABLE IF NOT EXISTS duel_stats (
    chat_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    full_name TEXT NOT NULL,
    username TEXT,
    wins INTEGER NOT NULL DEFAULT 0,
    losses INTEGER NOT NULL DEFAULT 0,
    best_ms INTEGER,
    PRIMARY KEY (chat_id, user_id)
);

CREATE TABLE IF NOT EXISTS daily_titles (
    chat_id INTEGER NOT NULL,
    day_key TEXT NOT NULL,
    user_id INTEGER NOT NULL,
    full_name TEXT NOT NULL,
    username TEXT,
    title TEXT NOT NULL,
    PRIMARY KEY (chat_id, day_key)
);
"""


class Database:
    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self._conn: aiosqlite.Connection | None = None

    async def connect(self) -> None:
        if str(self.db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(str(self.db_path))
        self._conn.row_factory = aiosqlite.Row
        await self._conn.executescript(SCHEMA_SQL)
        # Safe migration for existing databases created before wishlist support
        cursor = await self._conn.execute("PRAGMA table_info(participants)")
        columns = {row["name"] for row in await cursor.fetchall()}
        if "wishlist" not in columns:
            await self._conn.execute("ALTER TABLE participants ADD COLUMN wishlist TEXT")
        await self._conn.commit()

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    @property
    def conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("Database is not connected.")
        return self._conn

    @staticmethod
    def _row_to_game(row: aiosqlite.Row) -> Game:
        return Game(
            id=row["id"],
            chat_id=row["chat_id"],
            chat_title=row["chat_title"],
            title=row["title"],
            creator_id=row["creator_id"],
            status=row["status"],
            control_message_id=row["control_message_id"],
            created_at=row["created_at"],
            drawn_at=row["drawn_at"],
        )

    @staticmethod
    def _row_to_participant(row: aiosqlite.Row) -> Participant:
        return Participant(
            game_id=row["game_id"],
            user_id=row["user_id"],
            full_name=row["full_name"],
            username=row["username"],
            joined_at=row["joined_at"],
            wishlist=row["wishlist"],
        )

    async def get_active_game_by_chat(self, chat_id: int) -> Game | None:
        cursor = await self.conn.execute(
            """
            SELECT * FROM games
            WHERE chat_id = ? AND status IN ('open', 'drawn')
            ORDER BY id DESC
            LIMIT 1
            """,
            (chat_id,),
        )
        row = await cursor.fetchone()
        return self._row_to_game(row) if row else None

    async def get_game(self, game_id: int) -> Game | None:
        cursor = await self.conn.execute("SELECT * FROM games WHERE id = ?", (game_id,))
        row = await cursor.fetchone()
        return self._row_to_game(row) if row else None

    async def create_game(
        self,
        chat_id: int,
        chat_title: str,
        title: str,
        creator_id: int,
    ) -> Game:
        cursor = await self.conn.execute(
            """
            INSERT INTO games (chat_id, chat_title, title, creator_id, status)
            VALUES (?, ?, ?, ?, 'open')
            """,
            (chat_id, chat_title, title, creator_id),
        )
        await self.conn.commit()
        game_id = cursor.lastrowid
        assert game_id is not None
        game = await self.get_game(game_id)
        assert game is not None
        return game

    async def set_control_message_id(self, game_id: int, message_id: int) -> None:
        await self.conn.execute(
            "UPDATE games SET control_message_id = ? WHERE id = ?",
            (message_id, game_id),
        )
        await self.conn.commit()

    async def migrate_chat_id(self, old_chat_id: int, new_chat_id: int) -> None:
        await self.conn.execute(
            "UPDATE games SET chat_id = ? WHERE chat_id = ?",
            (new_chat_id, old_chat_id),
        )
        await self.conn.commit()

    async def add_participant(
        self,
        game_id: int,
        user_id: int,
        full_name: str,
        username: str | None,
    ) -> bool:
        """Add participant if not already in game. Returns True if newly added."""
        cursor = await self.conn.execute(
            "SELECT 1 FROM participants WHERE game_id = ? AND user_id = ?",
            (game_id, user_id),
        )
        exists = await cursor.fetchone() is not None
        if exists:
            await self.conn.execute(
                """
                UPDATE participants
                SET full_name = ?, username = ?
                WHERE game_id = ? AND user_id = ?
                """,
                (full_name, username, game_id, user_id),
            )
            await self.conn.commit()
            return False

        await self.conn.execute(
            """
            INSERT INTO participants (game_id, user_id, full_name, username)
            VALUES (?, ?, ?, ?)
            """,
            (game_id, user_id, full_name, username),
        )
        await self.conn.commit()
        return True

    async def remove_participant(self, game_id: int, user_id: int) -> bool:
        cursor = await self.conn.execute(
            "DELETE FROM participants WHERE game_id = ? AND user_id = ?",
            (game_id, user_id),
        )
        await self.conn.commit()
        return cursor.rowcount > 0
    async def list_participants(self, game_id: int) -> list[Participant]:
        cursor = await self.conn.execute(
            """
            SELECT * FROM participants
            WHERE game_id = ?
            ORDER BY joined_at ASC, user_id ASC
            """,
            (game_id,),
        )
        rows = await cursor.fetchall()
        return [self._row_to_participant(r) for r in rows]

    async def get_participant(self, game_id: int, user_id: int) -> Participant | None:
        cursor = await self.conn.execute(
            "SELECT * FROM participants WHERE game_id = ? AND user_id = ?",
            (game_id, user_id),
        )
        row = await cursor.fetchone()
        return self._row_to_participant(row) if row else None

    async def set_wishlist(
        self, game_id: int, user_id: int, wishlist: str | None
    ) -> bool:
        cleaned = wishlist.strip() if wishlist else None
        cursor = await self.conn.execute(
            """
            UPDATE participants
            SET wishlist = ?
            WHERE game_id = ? AND user_id = ?
            """,
            (cleaned or None, game_id, user_id),
        )
        await self.conn.commit()
        return cursor.rowcount > 0
    async def save_draw(self, game_id: int, assignments: dict[int, int]) -> bool:
        """Atomically transition an open game to drawn and persist assignments.

        Returns False if the game is no longer open (e.g., concurrent click).
        """
        if self.conn.in_transaction:
            await self.conn.commit()
        await self.conn.execute("BEGIN IMMEDIATE")
        try:
            cursor = await self.conn.execute(
                """
                UPDATE games
                SET status = 'drawn', drawn_at = datetime('now')
                WHERE id = ? AND status = 'open'
                """,
                (game_id,),
            )
            if cursor.rowcount == 0:
                await self.conn.rollback()
                return False

            await self.conn.executemany(
                """
                INSERT INTO assignments (game_id, giver_id, receiver_id)
                VALUES (?, ?, ?)
                """,
                [(game_id, giver_id, receiver_id) for giver_id, receiver_id in assignments.items()],
            )
            await self.conn.commit()
            return True
        except Exception:
            await self.conn.rollback()
            raise

    async def cancel_game(self, game_id: int) -> bool:
        cursor = await self.conn.execute(
            """
            UPDATE games
            SET status = 'cancelled'
            WHERE id = ? AND status IN ('open', 'drawn')
            """,
            (game_id,),
        )
        await self.conn.commit()
        return cursor.rowcount > 0
    async def get_assignment_for_santa(
        self, game_id: int, santa_id: int
    ) -> AssignmentView | None:
        game = await self.get_game(game_id)
        if not game or game.status != "drawn":
            return None

        cursor = await self.conn.execute(
            """
            SELECT
                g.game_id AS g_game_id, g.user_id AS g_user_id,
                g.full_name AS g_full_name, g.username AS g_username,
                g.joined_at AS g_joined_at, g.wishlist AS g_wishlist,
                r.game_id AS r_game_id, r.user_id AS r_user_id,
                r.full_name AS r_full_name, r.username AS r_username,
                r.joined_at AS r_joined_at, r.wishlist AS r_wishlist
            FROM assignments a
            JOIN participants g ON g.game_id = a.game_id AND g.user_id = a.giver_id
            JOIN participants r ON r.game_id = a.game_id AND r.user_id = a.receiver_id
            WHERE a.game_id = ? AND a.giver_id = ?
            """,
            (game_id, santa_id),
        )
        row = await cursor.fetchone()
        if not row:
            return None

        return AssignmentView(
            game=game,
            giver=Participant(
                game_id=row["g_game_id"],
                user_id=row["g_user_id"],
                full_name=row["g_full_name"],
                username=row["g_username"],
                joined_at=row["g_joined_at"],
                wishlist=row["g_wishlist"],
            ),
            receiver=Participant(
                game_id=row["r_game_id"],
                user_id=row["r_user_id"],
                full_name=row["r_full_name"],
                username=row["r_username"],
                joined_at=row["r_joined_at"],
                wishlist=row["r_wishlist"],
            ),
        )

    async def get_santa_for_receiver(
        self, game_id: int, receiver_id: int
    ) -> AssignmentView | None:
        game = await self.get_game(game_id)
        if not game or game.status != "drawn":
            return None

        cursor = await self.conn.execute(
            """
            SELECT
                g.game_id AS g_game_id, g.user_id AS g_user_id,
                g.full_name AS g_full_name, g.username AS g_username,
                g.joined_at AS g_joined_at, g.wishlist AS g_wishlist,
                r.game_id AS r_game_id, r.user_id AS r_user_id,
                r.full_name AS r_full_name, r.username AS r_username,
                r.joined_at AS r_joined_at, r.wishlist AS r_wishlist
            FROM assignments a
            JOIN participants g ON g.game_id = a.game_id AND g.user_id = a.giver_id
            JOIN participants r ON r.game_id = a.game_id AND r.user_id = a.receiver_id
            WHERE a.game_id = ? AND a.receiver_id = ?
            """,
            (game_id, receiver_id),
        )
        row = await cursor.fetchone()
        if not row:
            return None

        return AssignmentView(
            game=game,
            giver=Participant(
                game_id=row["g_game_id"],
                user_id=row["g_user_id"],
                full_name=row["g_full_name"],
                username=row["g_username"],
                joined_at=row["g_joined_at"],
                wishlist=row["g_wishlist"],
            ),
            receiver=Participant(
                game_id=row["r_game_id"],
                user_id=row["r_user_id"],
                full_name=row["r_full_name"],
                username=row["r_username"],
                joined_at=row["r_joined_at"],
                wishlist=row["r_wishlist"],
            ),
        )

    async def get_user_active_games(self, user_id: int) -> list[UserGameSummary]:
        cursor = await self.conn.execute(
            """
            SELECT
                gm.*,
                p.wishlist AS my_wishlist,
                r.game_id AS r_game_id, r.user_id AS r_user_id,
                r.full_name AS r_full_name, r.username AS r_username,
                r.joined_at AS r_joined_at, r.wishlist AS r_wishlist
            FROM participants p
            JOIN games gm ON gm.id = p.game_id
            LEFT JOIN assignments a ON a.game_id = p.game_id AND a.giver_id = p.user_id
            LEFT JOIN participants r ON r.game_id = a.game_id AND r.user_id = a.receiver_id
            WHERE p.user_id = ? AND gm.status IN ('open', 'drawn')
            ORDER BY gm.id DESC
            """,
            (user_id,),
        )
        rows = await cursor.fetchall()
        summaries: list[UserGameSummary] = []
        for row in rows:
            game = self._row_to_game(row)
            receiver: Participant | None = None
            if row["r_user_id"] is not None:
                receiver = Participant(
                    game_id=row["r_game_id"],
                    user_id=row["r_user_id"],
                    full_name=row["r_full_name"],
                    username=row["r_username"],
                    joined_at=row["r_joined_at"],
                    wishlist=row["r_wishlist"],
                )
            summaries.append(
                UserGameSummary(
                    game=game,
                    receiver=receiver,
                    my_wishlist=row["my_wishlist"],
                )
            )
        return summaries

    async def log_anon_message(
        self,
        game_id: int,
        sender_id: int,
        recipient_id: int,
        direction: MessageDirection,
        content_type: str,
        body: str | None,
    ) -> int:
        cursor = await self.conn.execute(
            """
            INSERT INTO anon_messages (game_id, sender_id, recipient_id, direction, content_type, body)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (game_id, sender_id, recipient_id, direction, content_type, body),
        )
        await self.conn.commit()
        assert cursor.lastrowid is not None
        return cursor.lastrowid

    async def get_prize_winner(self, prize_key: str) -> PrizeWinner | None:
        cursor = await self.conn.execute(
            "SELECT * FROM claimed_prizes WHERE prize_key = ?",
            (prize_key,),
        )
        row = await cursor.fetchone()
        if not row:
            return None
        return PrizeWinner(
            prize_key=row["prize_key"],
            user_id=row["user_id"],
            full_name=row["full_name"],
            username=row["username"],
            chat_id=row["chat_id"],
            claimed_at=row["claimed_at"],
        )

    async def claim_prize(
        self,
        prize_key: str,
        user_id: int,
        full_name: str,
        username: str | None,
        chat_id: int,
    ) -> tuple[bool, PrizeWinner]:
        """Atomically claim a one-time server-wide prize.

        Returns (True, winner) if this caller won, or (False, existing_winner) if already claimed.
        """
        cursor = await self.conn.execute(
            """
            INSERT OR IGNORE INTO claimed_prizes (prize_key, user_id, full_name, username, chat_id)
            VALUES (?, ?, ?, ?, ?)
            """,
            (prize_key, user_id, full_name, username, chat_id),
        )
        await self.conn.commit()
        won = cursor.rowcount > 0

        row_cursor = await self.conn.execute(
            "SELECT * FROM claimed_prizes WHERE prize_key = ?",
            (prize_key,),
        )
        row = await row_cursor.fetchone()
        assert row is not None
        winner = PrizeWinner(
            prize_key=row["prize_key"],
            user_id=row["user_id"],
            full_name=row["full_name"],
            username=row["username"],
            chat_id=row["chat_id"],
            claimed_at=row["claimed_at"],
        )
        return won, winner

    async def record_user_message(
        self,
        chat_id: int,
        user_id: int,
        full_name: str,
        username: str | None,
        swear_delta: int,
        typo_delta: int,
        caps_delta: int,
        words: list[str],
    ) -> None:
        await self.conn.execute(
            """
            INSERT INTO chat_user_stats (
                chat_id, user_id, full_name, username,
                messages_count, swear_count, typo_count, caps_count, updated_at
            )
            VALUES (?, ?, ?, ?, 1, ?, ?, ?, datetime('now'))
            ON CONFLICT(chat_id, user_id) DO UPDATE SET
                full_name = excluded.full_name,
                username = excluded.username,
                messages_count = chat_user_stats.messages_count + 1,
                swear_count = chat_user_stats.swear_count + excluded.swear_count,
                typo_count = chat_user_stats.typo_count + excluded.typo_count,
                caps_count = chat_user_stats.caps_count + excluded.caps_count,
                updated_at = datetime('now')
            """,
            (chat_id, user_id, full_name, username, swear_delta, typo_delta, caps_delta),
        )

        if words:
            word_counts = Counter(words)
            await self.conn.executemany(
                """
                INSERT INTO chat_user_words (chat_id, user_id, word, count)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(chat_id, user_id, word) DO UPDATE SET
                    count = chat_user_words.count + excluded.count
                """,
                [(chat_id, user_id, w, cnt) for w, cnt in word_counts.items()],
            )

        await self.conn.commit()

    async def get_user_chat_stats(
        self, chat_id: int, user_id: int
    ) -> UserChatStats | None:
        cursor = await self.conn.execute(
            "SELECT * FROM chat_user_stats WHERE chat_id = ? AND user_id = ?",
            (chat_id, user_id),
        )
        row = await cursor.fetchone()
        if not row:
            return None
        return UserChatStats(
            chat_id=row["chat_id"],
            user_id=row["user_id"],
            full_name=row["full_name"],
            username=row["username"],
            messages_count=row["messages_count"],
            swear_count=row["swear_count"],
            typo_count=row["typo_count"],
            caps_count=row["caps_count"],
        )

    async def find_user_in_chat(
        self, chat_id: int, query: str
    ) -> UserChatStats | None:
        cleaned = query.strip().lstrip("@").lower()
        if not cleaned:
            return None
        cursor = await self.conn.execute(
            "SELECT * FROM chat_user_stats WHERE chat_id = ?",
            (chat_id,),
        )
        rows = await cursor.fetchall()
        # Exact username or full_name match first, then substring match
        partial_match: UserChatStats | None = None
        for row in rows:
            stats = UserChatStats(
                chat_id=row["chat_id"],
                user_id=row["user_id"],
                full_name=row["full_name"],
                username=row["username"],
                messages_count=row["messages_count"],
                swear_count=row["swear_count"],
                typo_count=row["typo_count"],
                caps_count=row["caps_count"],
            )
            uname = (stats.username or "").lower()
            fname = stats.full_name.lower()
            if cleaned == uname or cleaned == fname:
                return stats
            if partial_match is None and (cleaned in fname or (uname and cleaned in uname)):
                partial_match = stats
        return partial_match

    async def get_user_top_words(
        self, chat_id: int, user_id: int, limit: int = 5
    ) -> list[tuple[str, int]]:
        cursor = await self.conn.execute(
            """
            SELECT word, count FROM chat_user_words
            WHERE chat_id = ? AND user_id = ?
            ORDER BY count DESC, word ASC
            LIMIT ?
            """,
            (chat_id, user_id, limit),
        )
        rows = await cursor.fetchall()
        return [(row["word"], row["count"]) for row in rows]

    async def is_roast_enabled(self, chat_id: int) -> bool:
        cursor = await self.conn.execute(
            "SELECT roast_enabled FROM chat_settings WHERE chat_id = ?",
            (chat_id,),
        )
        row = await cursor.fetchone()
        return True if row is None else bool(row["roast_enabled"])

    async def set_roast_enabled(self, chat_id: int, enabled: bool) -> None:
        await self.conn.execute(
            """
            INSERT INTO chat_settings (chat_id, roast_enabled)
            VALUES (?, ?)
            ON CONFLICT(chat_id) DO UPDATE SET roast_enabled = excluded.roast_enabled
            """,
            (chat_id, 1 if enabled else 0),
        )
        await self.conn.commit()

    async def get_active_theme(self, chat_id: int) -> GroupThemeBackup | None:
        cursor = await self.conn.execute(
            "SELECT * FROM group_theme_state WHERE chat_id = ?",
            (chat_id,),
        )
        row = await cursor.fetchone()
        if not row:
            return None
        return GroupThemeBackup(
            chat_id=row["chat_id"],
            theme_name=row["theme_name"],
            original_title=row["original_title"],
            original_photo=row["original_photo"],
        )

    async def save_active_theme(
        self,
        chat_id: int,
        theme_name: str,
        original_title: str | None,
        original_photo: bytes | None,
    ) -> None:
        await self.conn.execute(
            """
            INSERT INTO group_theme_state (chat_id, theme_name, original_title, original_photo, activated_at)
            VALUES (?, ?, ?, ?, datetime('now'))
            ON CONFLICT(chat_id) DO NOTHING
            """,
            (chat_id, theme_name, original_title, original_photo),
        )
        await self.conn.commit()

    async def pop_active_theme(self, chat_id: int) -> GroupThemeBackup | None:
        backup = await self.get_active_theme(chat_id)
        if backup is None:
            return None
        await self.conn.execute(
            "DELETE FROM group_theme_state WHERE chat_id = ?",
            (chat_id,),
        )
        await self.conn.commit()
        return backup

    async def list_chat_users(self, chat_id: int) -> list[UserChatStats]:
        cursor = await self.conn.execute(
            "SELECT * FROM chat_user_stats WHERE chat_id = ? ORDER BY messages_count DESC",
            (chat_id,),
        )
        rows = await cursor.fetchall()
        return [
            UserChatStats(
                chat_id=row["chat_id"],
                user_id=row["user_id"],
                full_name=row["full_name"],
                username=row["username"],
                messages_count=row["messages_count"],
                swear_count=row["swear_count"],
                typo_count=row["typo_count"],
                caps_count=row["caps_count"],
            )
            for row in rows
        ]

    async def get_state(self, key: str, default: str | None = None) -> str | None:
        cursor = await self.conn.execute(
            "SELECT value FROM bot_state WHERE key = ?",
            (key,),
        )
        row = await cursor.fetchone()
        return row["value"] if row else default

    async def set_state(self, key: str, value: str) -> None:
        await self.conn.execute(
            """
            INSERT INTO bot_state (key, value)
            VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (key, value),
        )
        await self.conn.commit()

    async def get_bot_mode(self) -> BotMode:
        value = await self.get_state("active_mode", "santa")
        return "everyday" if value == "everyday" else "santa"

    async def set_bot_mode(self, mode: BotMode) -> None:
        await self.set_state("active_mode", mode)

    async def get_chat_mode(self, chat_id: int) -> BotMode:
        cursor = await self.conn.execute(
            "SELECT mode FROM chat_modes WHERE chat_id = ?",
            (chat_id,),
        )
        row = await cursor.fetchone()
        if row:
            return "everyday" if row["mode"] == "everyday" else "santa"
        return await self.get_bot_mode()

    async def set_chat_mode(self, chat_id: int, mode: BotMode) -> None:
        await self.conn.execute(
            """
            INSERT INTO chat_modes (chat_id, mode)
            VALUES (?, ?)
            ON CONFLICT(chat_id) DO UPDATE SET mode = excluded.mode
            """,
            (chat_id, mode),
        )
        await self.conn.commit()

    async def list_chat_modes(self) -> list[tuple[int, BotMode]]:
        cursor = await self.conn.execute("SELECT chat_id, mode FROM chat_modes")
        rows = await cursor.fetchall()
        return [
            (int(row["chat_id"]), "everyday" if row["mode"] == "everyday" else "santa")
            for row in rows
        ]

    @staticmethod
    def _row_to_reminder(row: aiosqlite.Row) -> Reminder:
        return Reminder(
            id=row["id"],
            chat_id=row["chat_id"],
            user_id=row["user_id"],
            full_name=row["full_name"],
            username=row["username"],
            text=row["text"],
            due_at=row["due_at"],
            created_at=row["created_at"],
        )

    async def add_reminder(
        self,
        chat_id: int,
        user_id: int,
        full_name: str,
        username: str | None,
        text: str,
        due_at: int,
    ) -> Reminder:
        cursor = await self.conn.execute(
            """
            INSERT INTO reminders (chat_id, user_id, full_name, username, text, due_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (chat_id, user_id, full_name, username, text, due_at),
        )
        await self.conn.commit()
        rem_id = cursor.lastrowid
        assert rem_id is not None
        row_cursor = await self.conn.execute(
            "SELECT * FROM reminders WHERE id = ?", (rem_id,)
        )
        row = await row_cursor.fetchone()
        assert row is not None
        return self._row_to_reminder(row)

    async def list_user_reminders(
        self, chat_id: int, user_id: int
    ) -> list[Reminder]:
        cursor = await self.conn.execute(
            """
            SELECT * FROM reminders
            WHERE chat_id = ? AND user_id = ? AND delivered = 0
            ORDER BY due_at ASC
            """,
            (chat_id, user_id),
        )
        rows = await cursor.fetchall()
        return [self._row_to_reminder(r) for r in rows]

    async def cancel_reminder(self, reminder_id: int, user_id: int) -> bool:
        cursor = await self.conn.execute(
            """
            UPDATE reminders
            SET delivered = 1
            WHERE id = ? AND user_id = ? AND delivered = 0
            """,
            (reminder_id, user_id),
        )
        await self.conn.commit()
        return cursor.rowcount > 0
    async def pop_due_reminders(self, now_ts: int) -> list[Reminder]:
        cursor = await self.conn.execute(
            """
            SELECT * FROM reminders
            WHERE delivered = 0 AND due_at <= ?
            ORDER BY due_at ASC
            """,
            (now_ts,),
        )
        rows = await cursor.fetchall()
        if not rows:
            return []
        ids = [(r["id"],) for r in rows]
        await self.conn.executemany(
            "UPDATE reminders SET delivered = 1 WHERE id = ?",
            ids,
        )
        await self.conn.commit()
        return [self._row_to_reminder(r) for r in rows]

    @staticmethod
    def _row_to_quote(row: aiosqlite.Row) -> ChatQuote:
        return ChatQuote(
            id=row["id"],
            chat_id=row["chat_id"],
            author_id=row["author_id"],
            author_name=row["author_name"],
            author_username=row["author_username"],
            text=row["text"],
            saved_by_id=row["saved_by_id"],
            created_at=row["created_at"],
        )

    async def add_quote(
        self,
        chat_id: int,
        author_id: int | None,
        author_name: str,
        author_username: str | None,
        text: str,
        saved_by_id: int,
    ) -> ChatQuote:
        cursor = await self.conn.execute(
            """
            INSERT INTO chat_quotes (chat_id, author_id, author_name, author_username, text, saved_by_id)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (chat_id, author_id, author_name, author_username, text, saved_by_id),
        )
        await self.conn.commit()
        quote_id = cursor.lastrowid
        assert quote_id is not None
        row_cursor = await self.conn.execute(
            "SELECT * FROM chat_quotes WHERE id = ?", (quote_id,)
        )
        row = await row_cursor.fetchone()
        assert row is not None
        return self._row_to_quote(row)

    async def get_random_quote(
        self, chat_id: int, author_query: str | None = None
    ) -> ChatQuote | None:
        if author_query:
            cleaned = author_query.strip().lstrip("@").lower()
            cursor = await self.conn.execute(
                "SELECT * FROM chat_quotes WHERE chat_id = ? ORDER BY RANDOM()",
                (chat_id,),
            )
            rows = await cursor.fetchall()
            for row in rows:
                q = self._row_to_quote(row)
                uname = (q.author_username or "").lower()
                if cleaned in q.author_name.lower() or (uname and cleaned in uname):
                    return q
            return None

        cursor = await self.conn.execute(
            "SELECT * FROM chat_quotes WHERE chat_id = ? ORDER BY RANDOM() LIMIT 1",
            (chat_id,),
        )
        row = await cursor.fetchone()
        return self._row_to_quote(row) if row else None

    async def list_recent_quotes(
        self, chat_id: int, limit: int = 10
    ) -> list[ChatQuote]:
        cursor = await self.conn.execute(
            """
            SELECT * FROM chat_quotes
            WHERE chat_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (chat_id, limit),
        )
        rows = await cursor.fetchall()
        return [self._row_to_quote(r) for r in rows]

    async def delete_quote(
        self, chat_id: int, quote_id: int, requester_id: int, is_admin: bool = False
    ) -> bool:
        if is_admin:
            cursor = await self.conn.execute(
                "DELETE FROM chat_quotes WHERE chat_id = ? AND id = ?",
                (chat_id, quote_id),
            )
        else:
            cursor = await self.conn.execute(
                "DELETE FROM chat_quotes WHERE chat_id = ? AND id = ? AND saved_by_id = ?",
                (chat_id, quote_id, requester_id),
            )
        await self.conn.commit()
        return cursor.rowcount > 0

    async def add_note(
        self, chat_id: int, author_id: int, author_name: str, text: str
    ) -> ChatNote:
        cursor = await self.conn.execute(
            """
            INSERT INTO chat_notes (chat_id, author_id, author_name, text)
            VALUES (?, ?, ?, ?)
            """,
            (chat_id, author_id, author_name, text),
        )
        await self.conn.commit()
        note_id = cursor.lastrowid
        assert note_id is not None
        row_cursor = await self.conn.execute(
            "SELECT * FROM chat_notes WHERE id = ?", (note_id,)
        )
        row = await row_cursor.fetchone()
        assert row is not None
        return ChatNote(
            id=row["id"],
            chat_id=row["chat_id"],
            author_id=row["author_id"],
            author_name=row["author_name"],
            text=row["text"],
            created_at=row["created_at"],
        )

    async def list_notes(self, chat_id: int, limit: int = 20) -> list[ChatNote]:
        cursor = await self.conn.execute(
            """
            SELECT * FROM chat_notes
            WHERE chat_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (chat_id, limit),
        )
        rows = await cursor.fetchall()
        return [
            ChatNote(
                id=r["id"],
                chat_id=r["chat_id"],
                author_id=r["author_id"],
                author_name=r["author_name"],
                text=r["text"],
                created_at=r["created_at"],
            )
            for r in rows
        ]

    async def delete_note(
        self, chat_id: int, note_id: int, requester_id: int, is_admin: bool = False
    ) -> bool:
        if is_admin:
            cursor = await self.conn.execute(
                "DELETE FROM chat_notes WHERE chat_id = ? AND id = ?",
                (chat_id, note_id),
            )
        else:
            cursor = await self.conn.execute(
                "DELETE FROM chat_notes WHERE chat_id = ? AND id = ? AND author_id = ?",
                (chat_id, note_id, requester_id),
            )
        await self.conn.commit()
        return cursor.rowcount > 0

    async def set_birthday(
        self,
        chat_id: int,
        user_id: int,
        full_name: str,
        username: str | None,
        day: int,
        month: int,
    ) -> None:
        await self.conn.execute(
            """
            INSERT INTO chat_birthdays (chat_id, user_id, full_name, username, day, month)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(chat_id, user_id) DO UPDATE SET
                full_name = excluded.full_name,
                username = excluded.username,
                day = excluded.day,
                month = excluded.month
            """,
            (chat_id, user_id, full_name, username, day, month),
        )
        await self.conn.commit()

    async def list_birthdays(self, chat_id: int) -> list[ChatBirthday]:
        cursor = await self.conn.execute(
            """
            SELECT * FROM chat_birthdays
            WHERE chat_id = ?
            ORDER BY month ASC, day ASC
            """,
            (chat_id,),
        )
        rows = await cursor.fetchall()
        return [
            ChatBirthday(
                chat_id=r["chat_id"],
                user_id=r["user_id"],
                full_name=r["full_name"],
                username=r["username"],
                day=r["day"],
                month=r["month"],
                last_congratulated_year=r["last_congratulated_year"],
            )
            for r in rows
        ]

    async def pop_due_birthdays(
        self, day: int, month: int, year: int
    ) -> list[ChatBirthday]:
        cursor = await self.conn.execute(
            """
            SELECT * FROM chat_birthdays
            WHERE day = ? AND month = ?
              AND (last_congratulated_year IS NULL OR last_congratulated_year < ?)
            """,
            (day, month, year),
        )
        rows = await cursor.fetchall()
        if not rows:
            return []
        await self.conn.executemany(
            """
            UPDATE chat_birthdays
            SET last_congratulated_year = ?
            WHERE chat_id = ? AND user_id = ?
            """,
            [(year, r["chat_id"], r["user_id"]) for r in rows],
        )
        await self.conn.commit()
        return [
            ChatBirthday(
                chat_id=r["chat_id"],
                user_id=r["user_id"],
                full_name=r["full_name"],
                username=r["username"],
                day=r["day"],
                month=r["month"],
                last_congratulated_year=year,
            )
            for r in rows
        ]

    # --- Meetups ---

    async def create_meetup(self, chat_id: int, title: str, creator_id: int) -> Meetup:
        cursor = await self.conn.execute(
            "INSERT INTO meetups (chat_id, title, creator_id) VALUES (?, ?, ?)",
            (chat_id, title, creator_id),
        )
        await self.conn.commit()
        mid = cursor.lastrowid
        assert mid is not None
        row = await (
            await self.conn.execute("SELECT * FROM meetups WHERE id = ?", (mid,))
        ).fetchone()
        assert row is not None
        return Meetup(
            id=row["id"],
            chat_id=row["chat_id"],
            title=row["title"],
            creator_id=row["creator_id"],
            created_at=row["created_at"],
        )

    async def get_meetup(self, meetup_id: int) -> Meetup | None:
        row = await (
            await self.conn.execute("SELECT * FROM meetups WHERE id = ?", (meetup_id,))
        ).fetchone()
        if not row:
            return None
        return Meetup(
            id=row["id"],
            chat_id=row["chat_id"],
            title=row["title"],
            creator_id=row["creator_id"],
            created_at=row["created_at"],
        )

    async def set_meetup_rsvp(
        self,
        meetup_id: int,
        user_id: int,
        full_name: str,
        username: str | None,
        status: Literal["yes", "maybe", "no"],
    ) -> None:
        await self.conn.execute(
            """
            INSERT INTO meetup_rsvps (meetup_id, user_id, full_name, username, status)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(meetup_id, user_id) DO UPDATE SET
                full_name = excluded.full_name,
                username = excluded.username,
                status = excluded.status
            """,
            (meetup_id, user_id, full_name, username, status),
        )
        await self.conn.commit()

    async def list_meetup_rsvps(self, meetup_id: int) -> list[MeetupRsvp]:
        rows = await (
            await self.conn.execute(
                "SELECT * FROM meetup_rsvps WHERE meetup_id = ? ORDER BY user_id ASC",
                (meetup_id,),
            )
        ).fetchall()
        return [
            MeetupRsvp(
                meetup_id=r["meetup_id"],
                user_id=r["user_id"],
                full_name=r["full_name"],
                username=r["username"],
                status=r["status"],
            )
            for r in rows
        ]

    # --- Debts ---

    async def add_debt(
        self,
        chat_id: int,
        creditor_id: int,
        creditor_name: str,
        debtor_id: int | None,
        debtor_name: str,
        amount: float,
        currency: str,
        reason: str,
    ) -> ChatDebt:
        cursor = await self.conn.execute(
            """
            INSERT INTO chat_debts (
                chat_id, creditor_id, creditor_name, debtor_id, debtor_name, amount, currency, reason
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (chat_id, creditor_id, creditor_name, debtor_id, debtor_name, amount, currency, reason),
        )
        await self.conn.commit()
        did = cursor.lastrowid
        assert did is not None
        row = await (
            await self.conn.execute("SELECT * FROM chat_debts WHERE id = ?", (did,))
        ).fetchone()
        assert row is not None
        return ChatDebt(
            id=row["id"],
            chat_id=row["chat_id"],
            creditor_id=row["creditor_id"],
            creditor_name=row["creditor_name"],
            debtor_id=row["debtor_id"],
            debtor_name=row["debtor_name"],
            amount=row["amount"],
            currency=row["currency"],
            reason=row["reason"],
            created_at=row["created_at"],
        )

    async def list_open_debts(self, chat_id: int, limit: int = 20) -> list[ChatDebt]:
        rows = await (
            await self.conn.execute(
                """
                SELECT * FROM chat_debts
                WHERE chat_id = ? AND paid = 0
                ORDER BY id DESC
                LIMIT ?
                """,
                (chat_id, limit),
            )
        ).fetchall()
        return [
            ChatDebt(
                id=r["id"],
                chat_id=r["chat_id"],
                creditor_id=r["creditor_id"],
                creditor_name=r["creditor_name"],
                debtor_id=r["debtor_id"],
                debtor_name=r["debtor_name"],
                amount=r["amount"],
                currency=r["currency"],
                reason=r["reason"],
                created_at=r["created_at"],
            )
            for r in rows
        ]

    async def mark_debt_paid(
        self, chat_id: int, debt_id: int, requester_id: int, is_admin: bool = False
    ) -> bool:
        if is_admin:
            cursor = await self.conn.execute(
                "UPDATE chat_debts SET paid = 1 WHERE chat_id = ? AND id = ? AND paid = 0",
                (chat_id, debt_id),
            )
        else:
            cursor = await self.conn.execute(
                """
                UPDATE chat_debts SET paid = 1
                WHERE chat_id = ? AND id = ? AND creditor_id = ? AND paid = 0
                """,
                (chat_id, debt_id, requester_id),
            )
        await self.conn.commit()
        return cursor.rowcount > 0

    # --- Duels ---

    async def record_duel_result(
        self,
        chat_id: int,
        winner_id: int,
        winner_name: str,
        winner_username: str | None,
        loser_id: int,
        loser_name: str,
        loser_username: str | None,
        reaction_ms: int,
    ) -> None:
        await self.conn.execute(
            """
            INSERT INTO duel_stats (chat_id, user_id, full_name, username, wins, losses, best_ms)
            VALUES (?, ?, ?, ?, 1, 0, ?)
            ON CONFLICT(chat_id, user_id) DO UPDATE SET
                full_name = excluded.full_name,
                username = excluded.username,
                wins = duel_stats.wins + 1,
                best_ms = CASE
                    WHEN duel_stats.best_ms IS NULL OR excluded.best_ms < duel_stats.best_ms
                    THEN excluded.best_ms
                    ELSE duel_stats.best_ms
                END
            """,
            (chat_id, winner_id, winner_name, winner_username, reaction_ms),
        )
        await self.conn.execute(
            """
            INSERT INTO duel_stats (chat_id, user_id, full_name, username, wins, losses, best_ms)
            VALUES (?, ?, ?, ?, 0, 1, NULL)
            ON CONFLICT(chat_id, user_id) DO UPDATE SET
                full_name = excluded.full_name,
                username = excluded.username,
                losses = duel_stats.losses + 1
            """,
            (chat_id, loser_id, loser_name, loser_username),
        )
        await self.conn.commit()

    async def list_duel_leaderboard(self, chat_id: int, limit: int = 10) -> list[DuelStat]:
        rows = await (
            await self.conn.execute(
                """
                SELECT * FROM duel_stats
                WHERE chat_id = ?
                ORDER BY wins DESC, COALESCE(best_ms, 999999) ASC
                LIMIT ?
                """,
                (chat_id, limit),
            )
        ).fetchall()
        return [
            DuelStat(
                chat_id=r["chat_id"],
                user_id=r["user_id"],
                full_name=r["full_name"],
                username=r["username"],
                wins=r["wins"],
                losses=r["losses"],
                best_ms=r["best_ms"],
            )
            for r in rows
        ]

    # --- Daily titles ---

    async def get_daily_title(self, chat_id: int, day_key: str) -> DailyTitleRecord | None:
        row = await (
            await self.conn.execute(
                "SELECT * FROM daily_titles WHERE chat_id = ? AND day_key = ?",
                (chat_id, day_key),
            )
        ).fetchone()
        if not row:
            return None
        return DailyTitleRecord(
            chat_id=row["chat_id"],
            day_key=row["day_key"],
            user_id=row["user_id"],
            full_name=row["full_name"],
            username=row["username"],
            title=row["title"],
        )

    async def save_daily_title(
        self,
        chat_id: int,
        day_key: str,
        user_id: int,
        full_name: str,
        username: str | None,
        title: str,
    ) -> tuple[bool, DailyTitleRecord]:
        cursor = await self.conn.execute(
            """
            INSERT OR IGNORE INTO daily_titles (chat_id, day_key, user_id, full_name, username, title)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (chat_id, day_key, user_id, full_name, username, title),
        )
        await self.conn.commit()
        created = cursor.rowcount > 0
        rec = await self.get_daily_title(chat_id, day_key)
        assert rec is not None
        return created, rec

    async def list_daily_leaders(self, chat_id: int, limit: int = 5) -> list[tuple[str, int]]:
        rows = await (
            await self.conn.execute(
                """
                SELECT full_name, COUNT(*) AS cnt
                FROM daily_titles
                WHERE chat_id = ?
                GROUP BY user_id
                ORDER BY cnt DESC, full_name ASC
                LIMIT ?
                """,
                (chat_id, limit),
            )
        ).fetchall()
        return [(r["full_name"], r["cnt"]) for r in rows]
