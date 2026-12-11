from __future__ import annotations

from aiogram import Bot, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

from bot.database import BotMode, Database
from bot.mode import (
    SWITCH_PIN,
    apply_bot_persona,
    is_bot_owner,
    register_chat_commands,
)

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

    extra = [token.lower() for token in raw_args[1:]]
    is_global = "global" in extra
    explicit_mode: BotMode | None = None
    if "everyday" in extra:
        explicit_mode = "everyday"
    elif "santa" in extra:
        explicit_mode = "santa"

    is_private = message.chat.type == ChatType.PRIVATE

    if is_global:
        current_mode = await db.get_bot_mode()
        target_mode: BotMode = (
            explicit_mode
            if explicit_mode is not None
            else ("everyday" if current_mode == "santa" else "santa")
        )
        await db.set_bot_mode(target_mode)
        await db.set_chat_mode(message.chat.id, target_mode)

        pending_text = (
            "⚡ <b>Перемикаю глобальний профіль на Чат-Бот…</b> оновлюю аватарку, опис і меню."
            if target_mode == "everyday"
            else "🎅 <b>Перемикаю глобальний профіль на Мішок Санти…</b> оновлюю аватарку, опис і меню."
        )
        status_msg = await message.reply(pending_text)

        results = await apply_bot_persona(bot, target_mode)
        await register_chat_commands(bot, message.chat.id, is_private, target_mode)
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
                "⚡ <b>Глобальний режим і профіль: Чат-Бот</b>\n\n"
                f"Оновлено: <i>{updated_summary}</i>.\n"
                "Цей чат та всі нові чати за замовчуванням працюють як <b>Чат-Бот</b> (список команд: /help).\n"
                "<i>Чати з окремо вибраним режимом зберегли свої налаштування.</i>"
            )
        else:
            final_text = (
                "🎅 <b>Глобальний режим і профіль: Мішок Санти</b>\n\n"
                f"Оновлено: <i>{updated_summary}</i>.\n"
                "Цей чат та всі нові чати за замовчуванням працюють як <b>Таємний Санта</b>.\n"
                "<i>Чати з окремо вибраним режимом зберегли свої налаштування.</i>"
            )

        try:
            await status_msg.edit_text(final_text)
        except TelegramBadRequest:
            pass
        return

    # Per-chat switch (default): switches ONLY this chat without touching other chats.
    current_chat_mode = await db.get_chat_mode(message.chat.id)
    target_mode = (
        explicit_mode
        if explicit_mode is not None
        else ("everyday" if current_chat_mode == "santa" else "santa")
    )

    await db.set_chat_mode(message.chat.id, target_mode)
    menu_updated = await register_chat_commands(
        bot, message.chat.id, is_private, target_mode
    )
    menu_note = (
        "Меню команд цього чату оновлено."
        if menu_updated
        else "Режим команд цього чату оновлено."
    )

    if target_mode == "everyday":
        reply_text = (
            "⚡ <b>Режим цього чату: Чат-Бот (повсякденна версія)</b>\n\n"
            f"{menu_note} Список команд: /help.\n"
            "Інші чати не змінено — у кожній групі можна тримати свій режим.\n\n"
            "<i>Щоб повернути Таємного Санту в цьому чаті — введи /switchbot 5149 ще раз.\n"
            "Аватарка й ім'я бота спільні в Telegram для всіх чатів; щоб оновити глобальний профіль, використай "
            "<code>/switchbot 5149 global</code>.</i>"
        )
    else:
        reply_text = (
            "🎅 <b>Режим цього чату: Мішок Санти (Таємний Санта)</b>\n\n"
            f"{menu_note} Усі функції Таємного Санти та фанові команди активні в цьому чаті!\n"
            "Інші чати не змінено — у кожній групі можна тримати свій режим.\n\n"
            "<i>Щоб увімкнути Чат-Бот у цьому чаті — введи /switchbot 5149 ще раз.</i>"
        )

    await message.reply(reply_text)
