from __future__ import annotations

import logging

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError

from bot.database import Database, Game
from bot.formatting import format_group_game_card
from bot.keyboards import group_drawn_keyboard, group_open_keyboard

logger = logging.getLogger(__name__)


async def refresh_group_card(
    bot: Bot,
    db: Database,
    game: Game,
    bot_username: str,
) -> None:
    """Update the registration/status card in the group chat if it still exists."""
    if not game.control_message_id:
        return

    participants = await db.list_participants(game.id)
    text = format_group_game_card(game, participants)

    if game.status == "open":
        reply_markup = group_open_keyboard(game.id, bot_username)
    elif game.status == "drawn":
        reply_markup = group_drawn_keyboard(bot_username)
    else:
        reply_markup = None

    try:
        await bot.edit_message_text(
            chat_id=game.chat_id,
            message_id=game.control_message_id,
            text=text,
            reply_markup=reply_markup,
        )
    except TelegramBadRequest as exc:
        if "message is not modified" not in str(exc).lower():
            logger.debug("Could not refresh group card for game %s: %s", game.id, exc)
    except TelegramForbiddenError as exc:
        logger.warning("Lost access to chat %s while refreshing card: %s", game.chat_id, exc)
