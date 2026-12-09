from __future__ import annotations

import logging
import secrets
from io import BytesIO
from pathlib import Path
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware, Bot
from aiogram.enums import ChatMemberStatus, ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.types import BufferedInputFile, FSInputFile, Message, TelegramObject

from bot.database import Database

logger = logging.getLogger(__name__)

ASSETS_DIR = Path(__file__).resolve().parent / "assets"
WARHAMMER_ART_PAIRS: tuple[tuple[Path, Path], ...] = (
    (ASSETS_DIR / "omnissiah.jpg", ASSETS_DIR / "omnissiah_avatar.jpg"),
    (ASSETS_DIR / "omnissiah_emblem.jpg", ASSETS_DIR / "omnissiah_emblem.jpg"),
    (ASSETS_DIR / "imperium.jpg", ASSETS_DIR / "imperium_avatar.jpg"),
)
OMNISSIAH_TITLE = "⚙️ Храм Омніссії"
OMNISSIAH_KEEP_COMMANDS = {"omnissiah", "mechanicus", "reset_theme", "unomnissiah"}
MAMONT_ART_PATH = ASSETS_DIR / "mamont.jpg"
# Telegram Bot API forbids emoji in member tags & admin custom titles (0-16 chars)
MAMONT_TITLE = "Мамонт"


def pick_warhammer_art() -> tuple[Path | None, Path | None]:
    """Randomly pick one of the bundled Warhammer (full_art, square_avatar) pairs."""
    available = [
        (art, avatar if avatar.exists() else art)
        for art, avatar in WARHAMMER_ART_PAIRS
        if art.exists()
    ]
    if not available:
        return None, None
    return secrets.choice(available)


async def activate_omnissiah_theme(
    bot: Bot,
    db: Database,
    chat_id: int,
    avatar_path: Path | None = None,
) -> tuple[bool, bool]:
    """Apply Omnissiah title & photo to a group chat while backing up originals.

    Returns (title_changed, photo_changed).
    """
    existing = await db.get_active_theme(chat_id)
    if avatar_path is None:
        _, avatar_path = pick_warhammer_art()

    if existing is not None:
        photo_changed = False
        if avatar_path is not None and avatar_path.exists():
            try:
                await bot.set_chat_photo(chat_id, FSInputFile(avatar_path))
                photo_changed = True
            except TelegramAPIError as exc:
                logger.debug("Could not update theme photo in chat %s: %s", chat_id, exc)
        return True, photo_changed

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

    if avatar_path is not None and avatar_path.exists():
        try:
            await bot.set_chat_photo(chat_id, FSInputFile(avatar_path))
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


async def set_mamont_badge(bot: Bot, chat_id: int, user_id: int) -> tuple[bool, str]:
    """Try to set a group badge 'Мамонт' next to the user's name.

    Uses Telegram's setChatMemberTag (can_manage_tags) for regular members first,
    with fallback to admin custom title (no emoji allowed by Telegram API).
    Returns (success, reason): 'ok', 'owner', 'other_admin', or 'no_rights'.
    """
    try:
        member = await bot.get_chat_member(chat_id, user_id)
    except TelegramAPIError as exc:
        logger.warning("Could not inspect chat member %s in %s: %s", user_id, chat_id, exc)
        return False, "no_rights"

    if member.status == ChatMemberStatus.CREATOR:
        return False, "owner"

    if member.status == ChatMemberStatus.ADMINISTRATOR:
        try:
            await bot.set_chat_administrator_custom_title(chat_id, user_id, MAMONT_TITLE)
            return True, "ok"
        except TelegramAPIError as exc:
            logger.warning("Could not rename existing admin %s in %s: %s", user_id, chat_id, exc)
            return False, "other_admin"

    # 1) Preferred: native Telegram Member Tag (requires Edit Member Tags right)
    try:
        await bot.set_chat_member_tag(chat_id=chat_id, user_id=user_id, tag=MAMONT_TITLE)
        return True, "ok"
    except TelegramAPIError as exc:
        logger.info("set_chat_member_tag failed for %s in %s: %s", user_id, chat_id, exc)

    # 2) Fallback: minimal admin promotion + custom title
    try:
        await bot.promote_chat_member(
            chat_id=chat_id,
            user_id=user_id,
            can_manage_chat=True,
        )
        await bot.set_chat_administrator_custom_title(chat_id, user_id, MAMONT_TITLE)
        return True, "ok"
    except TelegramAPIError as exc:
        logger.warning("Could not set Mamont badge for %s in %s: %s", user_id, chat_id, exc)
        return False, "no_rights"


async def clear_mamont_badge(bot: Bot, chat_id: int, user_id: int) -> bool:
    """Clear the 'Мамонт' tag or demote a bot-promoted user back to regular member."""
    try:
        member = await bot.get_chat_member(chat_id, user_id)
    except TelegramAPIError as exc:
        logger.warning("Could not inspect chat member %s in %s: %s", user_id, chat_id, exc)
        return False

    if member.status == ChatMemberStatus.ADMINISTRATOR:
        try:
            await bot.promote_chat_member(
                chat_id=chat_id,
                user_id=user_id,
                can_manage_chat=False,
            )
            return True
        except TelegramAPIError as exc:
            logger.warning("Could not demote admin %s in %s: %s", user_id, chat_id, exc)
            return False

    try:
        await bot.set_chat_member_tag(chat_id=chat_id, user_id=user_id, tag="")
        return True
    except TelegramAPIError as exc:
        logger.warning("Could not clear member tag for %s in %s: %s", user_id, chat_id, exc)
        return False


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
