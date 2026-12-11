from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    BotCommand,
    BotCommandScopeAllGroupChats,
    BotCommandScopeAllPrivateChats,
)

from bot.config import load_config
from bot.database import Database
from bot.handlers import fun_router, group_router, observer_router, private_router
from bot.theme import ThemeAutoRestoreMiddleware


async def _register_commands(bot: Bot) -> None:
    await bot.set_my_commands(
        commands=[
            BotCommand(command="newgame", description="Створити нову гру Таємного Санти"),
            BotCommand(command="status", description="Показати статус і список учасників"),
            BotCommand(command="draw", description="Провести жеребкування"),
            BotCommand(command="cancelgame", description="Скасувати поточну гру"),
        ],
        scope=BotCommandScopeAllGroupChats(),
    )
    await bot.set_my_commands(
        commands=[
            BotCommand(command="start", description="Запустити бота"),
            BotCommand(command="my", description="Мої ігри, підопічний і анонімний чат"),
            BotCommand(command="wishlist", description="Мій вішліст (бачить лише мій Санта)"),
            BotCommand(command="cancel", description="Скасувати введення повідомлення"),
            BotCommand(command="help", description="Довідка по командах"),
        ],
        scope=BotCommandScopeAllPrivateChats(),
    )


async def run_bot() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    config = load_config()
    db = Database(config.db_path)
    await db.connect()

    bot = Bot(
        token=config.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())
    dp.message.outer_middleware(ThemeAutoRestoreMiddleware())
    dp.include_router(fun_router)
    dp.include_router(group_router)
    dp.include_router(private_router)
    dp.include_router(observer_router)

    try:
        me = await bot.get_me()
        if not me.username:
            raise RuntimeError("Bot must have a username configured in BotFather.")

        dp["db"] = db
        dp["bot_username"] = me.username

        await _register_commands(bot)
        logging.getLogger(__name__).info(
            "Secret Santa bot @%s started (DB: %s)", me.username, config.db_path
        )
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await db.close()
        await bot.session.close()


def main() -> None:
    asyncio.run(run_bot())


if __name__ == "__main__":
    main()
