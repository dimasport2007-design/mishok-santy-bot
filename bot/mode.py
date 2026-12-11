from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path

from aiogram import Bot
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import BaseFilter
from aiogram.types import (
    BotCommand,
    BotCommandScopeAllGroupChats,
    BotCommandScopeAllPrivateChats,
    BotCommandScopeChat,
    CallbackQuery,
    FSInputFile,
    InputProfilePhotoStatic,
    Message,
    User,
)

from bot.database import BotMode, Database

logger = logging.getLogger(__name__)

ASSETS_DIR = Path(__file__).resolve().parent / "assets"
SANTA_AVATAR_PATH = ASSETS_DIR / "santa_avatar.jpg"
EVERYDAY_AVATAR_PATH = ASSETS_DIR / "everyday_avatar.jpg"

SWITCH_PIN = "5149"
DEFAULT_OWNER_USERNAMES = {"kurafubu"}


class ModeFilter(BaseFilter):
    """Filter updates so a router only handles events when the current chat is in `required_mode`."""

    def __init__(self, required_mode: BotMode, allow_private: bool = False) -> None:
        self.required_mode = required_mode
        self.allow_private = allow_private

    async def __call__(
        self, event: Message | CallbackQuery, db: Database
    ) -> bool:
        chat = event.chat if isinstance(event, Message) else (
            event.message.chat if event.message is not None else None
        )
        if chat is None:
            return (await db.get_bot_mode()) == self.required_mode
        if self.allow_private and chat.type == ChatType.PRIVATE:
            return True
        return (await db.get_chat_mode(chat.id)) == self.required_mode


async def is_bot_owner(db: Database, user: User | None) -> bool:
    """Verify whether the caller is the authorized owner for /switchbot."""
    if user is None:
        return False

    env_owner = os.getenv("OWNER_ID", "").strip()
    if env_owner.isdigit() and user.id == int(env_owner):
        return True

    saved_owner_id = await db.get_state("owner_user_id")
    if saved_owner_id and saved_owner_id.isdigit():
        if user.id == int(saved_owner_id):
            return True
        return False

    # First-time bootstrap by verified username (@Kurafubu) -> persist numeric ID permanently
    if user.username and user.username.lower() in DEFAULT_OWNER_USERNAMES:
        await db.set_state("owner_user_id", str(user.id))
        return True

    return False


def _commands_for_mode(mode: BotMode) -> tuple[list[BotCommand], list[BotCommand]]:
    if mode == "everyday":
        group_cmds = [
            BotCommand(command="battleship", description="Морський бій 10×10 з другом"),
            BotCommand(command="duel", description="Дуель на реакцію (мс)"),
            BotCommand(command="dueltop", description="Рейтинг дуелянтів чату"),
            BotCommand(command="top", description="Рейтинг чату (повідомлення, мати, помилки)"),
            BotCommand(command="daily", description="Титул дня для випадкового учасника"),
            BotCommand(command="8ball", description="Магічна куля передбачень"),
            BotCommand(command="ship", description="Сумісність двох учасників чату"),
            BotCommand(command="meetup", description="Збір на зустріч / катку (Йду/Може/Пас)"),
            BotCommand(command="rate", description="Живий курс валют (CZK/EUR/USD/UAH)"),
            BotCommand(command="debt", description="Записати борг друга"),
            BotCommand(command="debts", description="Список відкритих боргів чату"),
            BotCommand(command="split", description="Розділити чек (сума, люди, чайові)"),
            BotCommand(command="teams", description="Поділити гравців на 2 команди"),
            BotCommand(command="choose", description="Вибрати один варіант зі списку"),
            BotCommand(command="who", description="Випадково обрати учасника чату"),
            BotCommand(command="coin", description="Підкинути монетку"),
            BotCommand(command="roll", description="Кинути кубик (1-100 або 2d6)"),
            BotCommand(command="remind", description="Поставити нагадування (напр. 30m текст)"),
            BotCommand(command="reminders", description="Мої активні нагадування"),
            BotCommand(command="quote", description="Зберегти цитату (реплаєм)"),
            BotCommand(command="quotes", description="Випадкова цитата з архіву"),
            BotCommand(command="note", description="Додати нотатку в блокнот чату"),
            BotCommand(command="notes", description="Показати нотатки чату"),
            BotCommand(command="bday", description="Записати свій день народження (ДД.ММ)"),
            BotCommand(command="bdays", description="Найближчі дні народження в чаті"),
            BotCommand(command="roast", description="Увімкнути/вимкнути підколи (адмін)"),
            BotCommand(command="help", description="Повний список команд Чат-Бота"),
        ]
        private_cmds = [
            BotCommand(command="start", description="Запустити Чат-Бота"),
            BotCommand(command="rate", description="Живий курс валют (CZK/EUR/USD/UAH)"),
            BotCommand(command="split", description="Розділити чек"),
            BotCommand(command="remind", description="Поставити нагадування"),
            BotCommand(command="reminders", description="Мої активні нагадування"),
            BotCommand(command="choose", description="Вибрати варіант"),
            BotCommand(command="8ball", description="Магічна куля передбачень"),
            BotCommand(command="coin", description="Підкинути монетку"),
            BotCommand(command="roll", description="Кинути кубик"),
            BotCommand(command="note", description="Додати нотатку"),
            BotCommand(command="notes", description="Мої нотатки"),
            BotCommand(command="my", description="Мої ігри Таємного Санти"),
            BotCommand(command="wishlist", description="Мій вішліст для Таємного Санти"),
            BotCommand(command="help", description="Довідка по командах"),
        ]
    else:
        group_cmds = [
            BotCommand(command="newgame", description="Створити нову гру Таємного Санти"),
            BotCommand(command="status", description="Показати статус і список учасників"),
            BotCommand(command="draw", description="Провести жеребкування"),
            BotCommand(command="cancelgame", description="Скасувати поточну гру"),
        ]
        private_cmds = [
            BotCommand(command="start", description="Запустити бота"),
            BotCommand(command="my", description="Мої ігри, підопічний і анонімний чат"),
            BotCommand(command="wishlist", description="Мій вішліст (бачить лише мій Санта)"),
            BotCommand(command="cancel", description="Скасувати введення повідомлення"),
            BotCommand(command="help", description="Довідка по командах"),
        ]
    return group_cmds, private_cmds


async def register_mode_commands(bot: Bot, mode: BotMode) -> None:
    group_cmds, private_cmds = _commands_for_mode(mode)
    await bot.set_my_commands(commands=group_cmds, scope=BotCommandScopeAllGroupChats())
    await bot.set_my_commands(commands=private_cmds, scope=BotCommandScopeAllPrivateChats())


async def register_chat_commands(
    bot: Bot, chat_id: int, is_private: bool, mode: BotMode
) -> bool:
    group_cmds, private_cmds = _commands_for_mode(mode)
    cmds = private_cmds if is_private else group_cmds
    try:
        await bot.set_my_commands(
            commands=cmds,
            scope=BotCommandScopeChat(chat_id=chat_id),
            request_timeout=8,
        )
        return True
    except TelegramAPIError as exc:
        logger.warning("Failed to set per-chat commands for %s: %s", chat_id, exc)
        return False


async def apply_bot_persona(bot: Bot, mode: BotMode) -> dict[str, bool]:
    """Update bot name, profile photo, descriptions, and command menus for the active mode."""
    results = {
        "commands": False,
        "name": False,
        "photo": False,
        "about": False,
        "description": False,
    }

    if mode == "everyday":
        name = "Чат-Бот"
        short_desc = (
            "⚡ Повсякденний чат-бот для компанії: нагадування, цитатник, "
            "нотатки, поділ чеку, вирішувач суперечок і дні народження."
        )
        desc = (
            "⚡ Чат-Бот — універсальний помічник для твоєї компанії у Telegram!\n\n"
            "• /remind — нагадування в чаті\n"
            "• /choose, /who, /coin, /roll — вирішити суперечку за секунду\n"
            "• /split — чесно розділити рахунок\n"
            "• /quote, /quotes — золотий фонд цитат чату\n"
            "• /note, /notes — спільний блокнот\n"
            "• /bday, /bdays — дні народження друзів\n\n"
            "Додай мене в групу або натисни /help!"
        )
        avatar_path = EVERYDAY_AVATAR_PATH
    else:
        name = "Мішок Санти 🎅"
        short_desc = (
            "🎅 Таємний Санта для групових чатів: чесне жеребкування, "
            "вішліст, результати в особисті та анонімні запитання."
        )
        desc = (
            "🎅 Мішок Санти — бот для гри в «Таємного Санту» у груповому чаті!\n\n"
            "Що я вмію:\n"
            "• Збираю учасників прямо в групі за кнопкою\n"
            "• Проводжу чесне жеребкування (ніхто не випаде сам собі)\n"
            "• Зберігаю приватний вішліст (бачить лише твій Санта)\n"
            "• Дозволяю анонімно питати підопічного про подарунок\n\n"
            "Натисни «Start», щоб активувати бота 🎄"
        )
        avatar_path = SANTA_AVATAR_PATH

    async def _do_commands() -> None:
        try:
            await register_mode_commands(bot, mode)
            results["commands"] = True
        except TelegramAPIError as exc:
            logger.warning("Failed to update bot commands for mode %s: %s", mode, exc)

    async def _do_name() -> None:
        try:
            await bot.set_my_name(name=name, request_timeout=8)
            results["name"] = True
        except TelegramAPIError as exc:
            logger.warning("Failed to update bot name for mode %s: %s", mode, exc)

    async def _do_about() -> None:
        try:
            await bot.set_my_short_description(
                short_description=short_desc, request_timeout=8
            )
            results["about"] = True
        except TelegramAPIError as exc:
            logger.warning("Failed to update bot short description for mode %s: %s", mode, exc)

    async def _do_desc() -> None:
        try:
            await bot.set_my_description(description=desc, request_timeout=8)
            results["description"] = True
        except TelegramAPIError as exc:
            logger.warning("Failed to update bot description for mode %s: %s", mode, exc)

    async def _do_photo() -> None:
        if not avatar_path.exists():
            return
        try:
            await bot.set_my_profile_photo(
                photo=InputProfilePhotoStatic(photo=FSInputFile(avatar_path)),
                request_timeout=12,
            )
            results["photo"] = True
        except TelegramAPIError as exc:
            logger.warning("Failed to update bot profile photo for mode %s: %s", mode, exc)

    await asyncio.gather(
        _do_commands(),
        _do_name(),
        _do_about(),
        _do_desc(),
        _do_photo(),
    )
    return results
