from __future__ import annotations

import logging
from io import BytesIO
from pathlib import Path
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware, Bot
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.types import BufferedInputFile, FSInputFile, Message, TelegramObject

from bot.database import Database

logger = logging.getLogger(__name__)

OMNISSIAH_ART_PATH = Path(__file__).resolve().parent / "assets" / "omnissiah.jpg"
OMNISSIAH_AVATAR_PATH = Path(__file__).resolve().parent / "assets" / "omnissiah_avatar.jpg"
IMPERIUM_ART_PATH = Path(__file__).resolve().parent / "assets" / "imperium.jpg"
OMNISSIAH_TITLE = "⚙️ Храм Омніссії"
OMNISSIAH_KEEP_COMMANDS = {"omnissiah", "mechanicus", "reset_theme", "unomnissiah"}


async def activate_omnissiah_theme(
    bot: Bot, db: Database, chat_id: int
) -> tuple[bool, bool]:
    """Apply Omnissiah title & photo to a group chat while backing up originals.

    Returns (title_changed, photo_changed).
    """
    existing = await db.get_active_theme(chat_id)
    if existing is not None:
        return True, True

    original_title: str | None = None
    original_photo: bytes | None = None

    try:
        chat = await bot.get_chat(chat_id)
        original_title = chat.title
        if chat.photo is not None:
            buf = BytesIO()
            await bot.download(chat.photo.big_file_id, destination=buf)
            original_photo = buf.getvalue() or None
    except TelegramAPIError as exc:
        logger.warning("Could not back up chat info for %s: %s", chat_id, exc)

    title_changed = False
    photo_changed = False

    try:
        await bot.set_chat_title(chat_id, OMNISSIAH_TITLE)
        title_changed = True
    except TelegramAPIError as exc:
        logger.debug("Could not change title in chat %s: %s", chat_id, exc)

    avatar_file = OMNISSIAH_AVATAR_PATH if OMNISSIAH_AVATAR_PATH.exists() else OMNISSIAH_ART_PATH
    if avatar_file.exists():
        try:
            await bot.set_chat_photo(chat_id, FSInputFile(avatar_file))
            photo_changed = True
        except TelegramAPIError as exc:
            logger.debug("Could not change photo in chat %s: %s", chat_id, exc)

    if title_changed or photo_changed:
        await db.save_active_theme(
            chat_id=chat_id,
            theme_name="omnissiah",
            original_title=original_title,
            original_photo=original_photo,
        )

    return title_changed, photo_changed


async def restore_group_theme(bot: Bot, db: Database, chat_id: int) -> bool:
    """Restore original group title & avatar if a temporary theme is active."""
    backup = await db.pop_active_theme(chat_id)
    if backup is None:
        return False

    if backup.original_title:
        try:
            await bot.set_chat_title(chat_id, backup.original_title)
        except TelegramAPIError as exc:
            logger.warning("Could not restore title in chat %s: %s", chat_id, exc)

    try:
        if backup.original_photo:
            await bot.set_chat_photo(
                chat_id,
                BufferedInputFile(backup.original_photo, filename="original_avatar.jpg"),
            )
        else:
            await bot.delete_chat_photo(chat_id)
    except TelegramAPIError as exc:
        logger.warning("Could not restore photo in chat %s: %s", chat_id, exc)

    return True


class ThemeAutoRestoreMiddleware(BaseMiddleware):
    """Automatically restore group title/avatar whenever any other /command is run."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if (
            isinstance(event, Message)
            and event.chat.type in {ChatType.GROUP, ChatType.SUPERGROUP}
            and event.text
            and event.text.startswith("/")
        ):
            raw_cmd = event.text.split(maxsplit=1)[0][1:].split("@", maxsplit=1)[0].lower()
            if raw_cmd and raw_cmd not in OMNISSIAH_KEEP_COMMANDS:
                db = data.get("db")
                bot = data.get("bot")
                if isinstance(db, Database) and isinstance(bot, Bot):
                    await restore_group_theme(bot, db, event.chat.id)

        return await handler(event, data)
