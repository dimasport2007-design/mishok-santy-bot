from __future__ import annotations

import logging
from html import escape

from aiogram import Bot, F, Router
from aiogram.enums import ChatMemberStatus, ChatType
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest, TelegramForbiddenError
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from bot.database import Database, Game, Participant
from bot.formatting import format_group_game_card, format_participant, format_target_dm
from bot.keyboards import (
    group_drawn_keyboard,
    group_open_keyboard,
    open_game_dm_keyboard,
    santa_target_keyboard,
)
from bot.matching import DrawError, create_assignments
from bot.mode import ModeFilter
from bot.services import refresh_group_card

logger = logging.getLogger(__name__)

router = Router(name="group")
router.message.filter(ModeFilter("santa"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
router.callback_query.filter(
    ModeFilter("santa"),
    F.message.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)


async def _is_game_manager(
    bot: Bot, chat_id: int, user_id: int, game: Game
) -> bool:
    if user_id == game.creator_id:
        return True
    try:
        member = await bot.get_chat_member(chat_id, user_id)
        return member.status in {ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}
    except TelegramAPIError as exc:
        logger.warning("Failed to check admin status in chat %s: %s", chat_id, exc)
        return False


def _parse_game_id(data: str, prefix: str) -> int | None:
    if not data.startswith(prefix):
        return None
    raw = data[len(prefix) :]
    return int(raw) if raw.isdigit() else None


async def _execute_draw(
    bot: Bot,
    db: Database,
    game: Game,
    bot_username: str,
) -> tuple[bool, str]:
    """Run the draw, persist assignments, refresh group card, and DM all participants."""
    participants = await db.list_participants(game.id)
    participants_by_id = {p.user_id: p for p in participants}

    try:
        assignments = create_assignments([p.user_id for p in participants])
    except DrawError as exc:
        return False, str(exc)

    saved = await db.save_draw(game.id, assignments)
    if not saved:
        return False, "Жеребкування для цієї гри вже проведено або гру скасовано."

    updated_game = await db.get_game(game.id)
    assert updated_game is not None
    await refresh_group_card(bot, db, updated_game, bot_username)

    failed: list[Participant] = []
    for giver_id, receiver_id in assignments.items():
        giver = participants_by_id[giver_id]
        receiver = participants_by_id[receiver_id]
        try:
            await bot.send_message(
                chat_id=giver_id,
                text=format_target_dm(updated_game, receiver),
                reply_markup=santa_target_keyboard(updated_game.id),
            )
        except (TelegramForbiddenError, TelegramBadRequest) as exc:
            logger.warning(
                "Could not send DM to user %s for game %s: %s",
                giver_id,
                game.id,
                exc,
            )
            failed.append(giver)

    if not failed:
        summary = (
            f"🎉 <b>Жеребкування завершено!</b>\n\n"
            f"Усі <b>{len(participants)}</b> учасників отримали імена своїх підопічних "
            f"в особистих повідомленнях від бота.\n"
            f"Анонімні запитання підопічному можна поставити прямо в особистому чаті з ботом! 🎁"
        )
    else:
        failed_list = "\n".join(f"• {format_participant(p)}" for p in failed)
        summary = (
            f"🎉 <b>Жеребкування завершено!</b>\n\n"
            f"⚠️ Але мені не вдалося написати в особисті таким учасникам "
            f"(можливо, бота заблоковано або ще не активовано):\n"
            f"{failed_list}\n\n"
            f"Перейдіть у бота за кнопкою нижче та натисніть /my, щоб дізнатися свого підопічного."
        )

    await bot.send_message(
        chat_id=game.chat_id,
        text=summary,
        reply_markup=group_drawn_keyboard(bot_username),
    )
    return True, "Жеребкування успішно проведено!"


@router.message(F.migrate_to_chat_id)
async def on_group_migrated(message: Message, db: Database) -> None:
    if message.migrate_to_chat_id is not None:
        await db.migrate_chat_id(message.chat.id, message.migrate_to_chat_id)


@router.message(Command("newgame", "new_game", "santa"))
async def cmd_newgame(
    message: Message,
    command: CommandObject,
    db: Database,
    bot_username: str,
) -> None:
    if message.from_user is None:
        return

    existing = await db.get_active_game_by_chat(message.chat.id)
    if existing:
        if existing.status == "open":
            await message.reply(
                "У цій групі вже триває набір учасників!\n"
                "Натисніть /status, щоб побачити картку гри, або /cancelgame, щоб скасувати її."
            )
        else:
            await message.reply(
                "У цій групі вже є активна гра після жеребкування (працює анонімний чат).\n"
                "Щоб розпочати нову гру, спочатку завершіть поточну командою /cancelgame."
            )
        return

    raw_title = (command.args or "").strip()
    title = raw_title[:120] if raw_title else "Таємний Санта"
    chat_title = message.chat.title or "Груповий чат"

    game = await db.create_game(
        chat_id=message.chat.id,
        chat_title=chat_title,
        title=title,
        creator_id=message.from_user.id,
    )

    sent = await message.answer(
        text=format_group_game_card(game, []),
        reply_markup=group_open_keyboard(game.id, bot_username),
    )
    await db.set_control_message_id(game.id, sent.message_id)


@router.message(Command("status"))
async def cmd_status(
    message: Message,
    db: Database,
    bot_username: str,
) -> None:
    game = await db.get_active_game_by_chat(message.chat.id)
    if not game:
        await message.reply(
            "У цій групі зараз немає активної гри.\n"
            "Запустіть набір учасників командою /newgame."
        )
        return

    participants = await db.list_participants(game.id)
    reply_markup = (
        group_open_keyboard(game.id, bot_username)
        if game.status == "open"
        else group_drawn_keyboard(bot_username)
    )
    sent = await message.answer(
        text=format_group_game_card(game, participants),
        reply_markup=reply_markup,
    )
    if game.status == "open":
        await db.set_control_message_id(game.id, sent.message_id)


@router.message(Command("draw"))
async def cmd_draw(
    message: Message,
    bot: Bot,
    db: Database,
    bot_username: str,
) -> None:
    if message.from_user is None:
        return

    game = await db.get_active_game_by_chat(message.chat.id)
    if not game or game.status != "open":
        await message.reply(
            "Немає відкритої гри для жеребкування. Створіть нову командою /newgame."
        )
        return

    if not await _is_game_manager(bot, message.chat.id, message.from_user.id, game):
        await message.reply(
            "Провести жеребкування може лише організатор гри або адміністратор групи."
        )
        return

    ok, detail = await _execute_draw(bot, db, game, bot_username)
    if not ok:
        await message.reply(f"⚠️ {escape(detail)}")


@router.message(Command("cancelgame"))
async def cmd_cancelgame(
    message: Message,
    bot: Bot,
    db: Database,
    bot_username: str,
) -> None:
    if message.from_user is None:
        return

    game = await db.get_active_game_by_chat(message.chat.id)
    if not game:
        await message.reply("У цій групі немає активної гри.")
        return

    if not await _is_game_manager(bot, message.chat.id, message.from_user.id, game):
        await message.reply(
            "Скасувати гру може лише її організатор або адміністратор групи."
        )
        return

    await db.cancel_game(game.id)
    updated_game = await db.get_game(game.id)
    if updated_game:
        await refresh_group_card(bot, db, updated_game, bot_username)
    await message.reply("❌ Гру Таємного Санти скасовано. Можна почати нову командою /newgame.")


@router.message(Command("wishlist", "wish", ignore_case=True))
async def cmd_wishlist_in_group(message: Message, bot_username: str) -> None:
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🎁 Заповнити вішліст в особистих",
                    url=f"https://t.me/{bot_username}?start=wishlist",
                )
            ]
        ]
    )
    await message.reply(
        "🤫 Вішліст заповнюється <b>лише в особистих повідомленнях із ботом</b>, "
        "щоб його бачив тільки твій Таємний Санта!",
        reply_markup=kb,
    )


@router.callback_query(F.data.startswith("join:"))
async def cb_join(
    callback: CallbackQuery,
    bot: Bot,
    db: Database,
    bot_username: str,
) -> None:
    if not callback.data:
        return

    game_id = _parse_game_id(callback.data, "join:")
    if game_id is None:
        await callback.answer("Некоректні дані кнопки.", show_alert=True)
        return

    game = await db.get_game(game_id)
    if not game or game.status != "open":
        await callback.answer("Реєстрація в цю гру вже закрита.", show_alert=True)
        return

    user = callback.from_user
    existing_participants = await db.list_participants(game.id)
    if any(p.user_id == user.id for p in existing_participants):
        await callback.answer("Ви вже у списку учасників! 🎅", show_alert=False)
        return

    # Verify the bot can DM this user right now so the draw will succeed cleanly.
    try:
        await bot.send_message(
            chat_id=user.id,
            text=(
                f"🎅 Ви приєдналися до Таємного Санти!\n\n"
                f"👥 Група: <b>{escape(game.chat_title)}</b>\n"
                f"🏷 Гра: <b>{escape(game.title)}</b>\n\n"
                "Коли організатор проведе жеребкування, я надішлю сюди ім'я вашого підопічного.\n"
                "А поки можете заповнити свій вішліст — його побачить <b>лише ваш Санта</b>!"
            ),
            reply_markup=open_game_dm_keyboard(game.id),
        )
    except (TelegramForbiddenError, TelegramBadRequest):
        await callback.answer(
            "Спочатку активуйте бота в особистих: натисніть кнопку "
            "«Активувати бота і приєднатись» нижче і надішліть Start!",
            show_alert=True,
        )
        return

    await db.add_participant(
        game_id=game.id,
        user_id=user.id,
        full_name=user.full_name,
        username=user.username,
    )
    await refresh_group_card(bot, db, game, bot_username)
    await callback.answer("Ви у грі! Перевірте особисті повідомлення від бота 🎅")


@router.callback_query(F.data.startswith("leave:"))
async def cb_leave(
    callback: CallbackQuery,
    bot: Bot,
    db: Database,
    bot_username: str,
) -> None:
    if not callback.data:
        return

    game_id = _parse_game_id(callback.data, "leave:")
    if game_id is None:
        await callback.answer("Некоректні дані кнопки.", show_alert=True)
        return

    game = await db.get_game(game_id)
    if not game or game.status != "open":
        await callback.answer(
            "Жеребкування вже проведено або гру скасовано — вийти неможливо.",
            show_alert=True,
        )
        return

    removed = await db.remove_participant(game.id, callback.from_user.id)
    if not removed:
        await callback.answer("Вас немає у списку учасників.", show_alert=False)
        return

    await refresh_group_card(bot, db, game, bot_username)
    await callback.answer("Ви вийшли з гри.")


@router.callback_query(F.data.startswith("draw:"))
async def cb_draw(
    callback: CallbackQuery,
    bot: Bot,
    db: Database,
    bot_username: str,
) -> None:
    if not callback.data or callback.message is None:
        return

    game_id = _parse_game_id(callback.data, "draw:")
    if game_id is None:
        await callback.answer("Некоректні дані кнопки.", show_alert=True)
        return

    game = await db.get_game(game_id)
    if not game or game.status != "open":
        await callback.answer("Ця гра вже не відкрита для жеребкування.", show_alert=True)
        return

    if not await _is_game_manager(
        bot, callback.message.chat.id, callback.from_user.id, game
    ):
        await callback.answer(
            "Провести жеребкування може лише організатор гри або адмін групи.",
            show_alert=True,
        )
        return

    ok, detail = await _execute_draw(bot, db, game, bot_username)
    await callback.answer(detail, show_alert=not ok)


@router.callback_query(F.data.startswith("cancel:"))
async def cb_cancel(
    callback: CallbackQuery,
    bot: Bot,
    db: Database,
    bot_username: str,
) -> None:
    if not callback.data or callback.message is None:
        return

    game_id = _parse_game_id(callback.data, "cancel:")
    if game_id is None:
        await callback.answer("Некоректні дані кнопки.", show_alert=True)
        return

    game = await db.get_game(game_id)
    if not game or game.status == "cancelled":
        await callback.answer("Гру вже скасовано.", show_alert=True)
        return

    if not await _is_game_manager(
        bot, callback.message.chat.id, callback.from_user.id, game
    ):
        await callback.answer(
            "Скасувати гру може лише організатор або адмін групи.",
            show_alert=True,
        )
        return

    await db.cancel_game(game.id)
    updated_game = await db.get_game(game.id)
    if updated_game:
        await refresh_group_card(bot, db, updated_game, bot_username)
    await callback.answer("Гру скасовано.")
