from __future__ import annotations

from aiogram import Bot, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

from bot.database import BotMode, Database
from bot.mode import SWITCH_PIN, apply_bot_persona, is_bot_owner

router = Router(name="switch")


@router.message(Command("switchbot", "swichbot", "switch_bot", ignore_case=True))
async def cmd_switchbot(
    message: Message,
    command: CommandObject,
    bot: Bot,
    db: Database,
) -> None:
    if not await is_bot_owner(db, message.from_user):
        await message.reply("⛔ Доступ заборонено.")
        return

    raw_args = (command.args or "").strip().split()
    if not raw_args or raw_args[0] != SWITCH_PIN:
        await message.reply("⛔ Невірний код доступу.")
        return

    current_mode = await db.get_bot_mode()
    if len(raw_args) >= 2 and raw_args[1].lower() in ("santa", "everyday"):
        target_mode: BotMode = "everyday" if raw_args[1].lower() == "everyday" else "santa"
    else:
        target_mode = "everyday" if current_mode == "santa" else "santa"

    await db.set_bot_mode(target_mode)
    pending_text = (
        "⚡ <b>Перемикаю на Чат-Бот…</b> оновлюю профіль і меню команд."
        if target_mode == "everyday"
        else "🎅 <b>Перемикаю на Мішок Санти…</b> оновлюю профіль і меню команд."
    )
    status_msg = await message.reply(pending_text)

    results = await apply_bot_persona(bot, target_mode)
    updated_parts = [
        label
        for key, label in (
            ("name", "ім'я"),
            ("photo", "аватарка"),
            ("commands", "меню команд"),
            ("description", "опис"),
        )
        if results.get(key)
    ]
    updated_summary = ", ".join(updated_parts) if updated_parts else "режим команд"

    if target_mode == "everyday":
        final_text = (
            "⚡ <b>Режим перемкнено: Чат-Бот (повсякденна версія)</b>\n\n"
            f"Оновлено: <i>{updated_summary}</i>.\n"
            "Усі команди Таємного Санти вимкнено. Список нових команд: /help.\n"
            "<i>Щоб повернутися назад до «Мішка Санти» — знову введи /switchbot 5149.</i>"
        )
    else:
        final_text = (
            "🎅 <b>Режим перемкнено: Мішок Санти (Таємний Санта)</b>\n\n"
            f"Оновлено: <i>{updated_summary}</i>.\n"
            "Усі функції Таємного Санти й святкові команди знову активні!"
        )

    try:
        await status_msg.edit_text(final_text)
    except TelegramBadRequest:
        pass
