from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from datetime import datetime, timedelta, timezone
from html import escape

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.storage.memory import MemoryStorage

from bot.config import load_config
from bot.database import Database
from bot.formatting import format_user_link
from bot.handlers import (
    everyday_games_router,
    everyday_router,
    fun_router,
    group_router,
    observer_router,
    private_router,
    switch_router,
)
from bot.mode import register_chat_commands, register_mode_commands
from bot.theme import ThemeAutoRestoreMiddleware

logger = logging.getLogger(__name__)
CET_TZ = timezone(timedelta(hours=1))


async def _scheduler_loop(bot: Bot, db: Database) -> None:
    """Deliver due reminders and birthday congratulations in the background."""
    while True:
        try:
            now_ts = int(time.time())
            due_reminders = await db.pop_due_reminders(now_ts)
            for rem in due_reminders:
                mention = format_user_link(rem.user_id, rem.full_name, rem.username)
                try:
                    await bot.send_message(
                        chat_id=rem.chat_id,
                        text=(
                            f"⏰ <b>Нагадування для {mention}:</b>\n\n"
                            f"<blockquote>{escape(rem.text)}</blockquote>"
                        ),
                    )
                except TelegramAPIError as exc:
                    logger.warning(
                        "Failed to deliver reminder %s to chat %s: %s",
                        rem.id,
                        rem.chat_id,
                        exc,
                    )

            # Check birthdays after 09:00 CET
            now_local = datetime.now(CET_TZ)
            if now_local.hour >= 9:
                due_bdays = await db.pop_due_birthdays(
                    now_local.day, now_local.month, now_local.year
                )
                for bday in due_bdays:
                    mention = format_user_link(
                        bday.user_id, bday.full_name, bday.username
                    )
                    try:
                        await bot.send_message(
                            chat_id=bday.chat_id,
                            text=(
                                f"🎂🎉 <b>З Днем народження, {mention}!</b>\n\n"
                                "Бажаємо міцних нервів, повного гаманця і поменше приводів для підколів у цьому чаті! 🥳🔥"
                            ),
                        )
                    except TelegramAPIError as exc:
                        logger.warning(
                            "Failed to send birthday greeting in chat %s: %s",
                            bday.chat_id,
                            exc,
                        )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("Scheduler loop error: %s", exc)

        await asyncio.sleep(5)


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

    # switch_router is always active; everyday vs santa routers are gated by ModeFilter;
    # observer_router stays last so it never intercepts real commands.
    dp.include_router(switch_router)
    dp.include_router(everyday_router)
    dp.include_router(everyday_games_router)
    dp.include_router(fun_router)
    dp.include_router(group_router)
    dp.include_router(private_router)
    dp.include_router(observer_router)

    scheduler_task: asyncio.Task[None] | None = None
    try:
        me = await bot.get_me()
        if not me.username:
            raise RuntimeError("Bot must have a username configured in BotFather.")

        dp["db"] = db
        dp["bot_username"] = me.username

        current_mode = await db.get_bot_mode()
        await register_mode_commands(bot, current_mode)
        for override_chat_id, override_mode in await db.list_chat_modes():
            await register_chat_commands(
                bot,
                override_chat_id,
                is_private=(override_chat_id > 0),
                mode=override_mode,
            )
        scheduler_task = asyncio.create_task(_scheduler_loop(bot, db))

        logger.info(
            "Bot @%s started in mode=%s (DB: %s)",
            me.username,
            current_mode,
            config.db_path,
        )
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        if scheduler_task is not None:
            scheduler_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await scheduler_task
        await db.close()
        await bot.session.close()


def main() -> None:
    asyncio.run(run_bot())


if __name__ == "__main__":
    main()
