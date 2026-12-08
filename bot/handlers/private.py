from __future__ import annotations

import logging
from html import escape

from aiogram import Bot, F, Router
from aiogram.enums import ChatMemberStatus, ChatType
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest, TelegramForbiddenError
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from bot.database import Database
from bot.formatting import (
    format_participant,
    format_santa_question_for_target,
    format_target_reply_for_santa,
)
from bot.keyboards import (
    cancel_input_keyboard,
    my_game_drawn_keyboard,
    reply_to_santa_keyboard,
    santa_target_keyboard,
)
from bot.services import refresh_group_card
from bot.states import AnonChatStates

logger = logging.getLogger(__name__)

CAPTION_LIMIT = 1024

router = Router(name="private")
router.message.filter(F.chat.type == ChatType.PRIVATE)
router.callback_query.filter(F.message.chat.type == ChatType.PRIVATE)


def _parse_game_id(data: str, prefix: str) -> int | None:
    if not data.startswith(prefix):
        return None
    raw = data[len(prefix) :]
    return int(raw) if raw.isdigit() else None


async def _send_my_games(message: Message, db: Database) -> None:
    if message.from_user is None:
        return

    games = await db.get_user_active_games(message.from_user.id)
    if not games:
        await message.answer(
            "У вас поки немає активних ігор Таємного Санти.\n\n"
            "Додайте бота до групового чату та запустіть там команду /newgame!"
        )
        return

    for item in games:
        game = item.game
        if game.status == "open":
            await message.answer(
                f"⏳ <b>{escape(game.title)}</b>\n"
                f"👥 Група: <b>{escape(game.chat_title)}</b>\n"
                "Статус: триває набір учасників. Чекаємо на жеребкування!"
            )
        elif game.status == "drawn" and item.receiver is not None:
            await message.answer(
                f"🎄 <b>{escape(game.title)}</b>\n"
                f"👥 Група: <b>{escape(game.chat_title)}</b>\n\n"
                f"🎁 Ваш підопічний: {format_participant(item.receiver)}\n\n"
                "Скористайтеся кнопками нижче, щоб анонімно написати підопічному "
                "або відповісти своєму Таємному Санті:",
                reply_markup=my_game_drawn_keyboard(game.id),
            )


async def _send_relayed_message(
    bot: Bot,
    chat_id: int,
    formatted_text: str,
    photo_file_id: str | None,
    reply_markup: InlineKeyboardMarkup | None,
) -> None:
    if photo_file_id:
        if len(formatted_text) <= CAPTION_LIMIT:
            await bot.send_photo(
                chat_id=chat_id,
                photo=photo_file_id,
                caption=formatted_text,
                reply_markup=reply_markup,
            )
        else:
            await bot.send_photo(chat_id=chat_id, photo=photo_file_id)
            await bot.send_message(
                chat_id=chat_id,
                text=formatted_text,
                reply_markup=reply_markup,
            )
    else:
        await bot.send_message(
            chat_id=chat_id,
            text=formatted_text,
            reply_markup=reply_markup,
        )


@router.message(CommandStart())
async def cmd_start(
    message: Message,
    command: CommandObject,
    bot: Bot,
    db: Database,
    state: FSMContext,
    bot_username: str,
) -> None:
    await state.clear()
    if message.from_user is None:
        return

    args = (command.args or "").strip()

    if args.startswith("join_"):
        game_id = _parse_game_id(args, "join_")
        if game_id is None:
            await message.answer("Некоректне посилання для приєднання до гри.")
            return

        game = await db.get_game(game_id)
        if not game or game.status != "open":
            await message.answer(
                "Реєстрація в цю гру вже закрита або гру скасовано."
            )
            return

        # Confirm the user actually belongs to the group chat.
        try:
            member = await bot.get_chat_member(game.chat_id, message.from_user.id)
            if member.status in {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}:
                await message.answer(
                    f"Ви не є учасником групи <b>{escape(game.chat_title)}</b>, "
                    "тому не можете приєднатися до цієї гри."
                )
                return
        except TelegramAPIError as exc:
            logger.warning(
                "Could not verify group membership for user %s in chat %s: %s",
                message.from_user.id,
                game.chat_id,
                exc,
            )
            await message.answer(
                f"Не вдалося підтвердити, що ви є учасником групи <b>{escape(game.chat_title)}</b>. "
                "Переконайтеся, що ви знаходитесь у цьому чаті, та спробуйте знову."
            )
            return

        added = await db.add_participant(
            game_id=game.id,
            user_id=message.from_user.id,
            full_name=message.from_user.full_name,
            username=message.from_user.username,
        )
        await refresh_group_card(bot, db, game, bot_username)

        if added:
            await message.answer(
                f"🎅 Ви успішно приєдналися до Таємного Санти!\n\n"
                f"👥 Група: <b>{escape(game.chat_title)}</b>\n"
                f"🏷 Гра: <b>{escape(game.title)}</b>\n\n"
                "Коли організатор проведе жеребкування, я надішлю сюди ім'я вашого підопічного."
            )
        else:
            await message.answer(
                f"Ви вже берете участь у грі <b>{escape(game.title)}</b> "
                f"(група «{escape(game.chat_title)}»)! 🎅"
            )
        return

    if args == "my":
        await _send_my_games(message, db)
        return

    await message.answer(
        "🎅 <b>Привіт! Я бот для Таємного Санти.</b>\n\n"
        "<b>Як почати гру:</b>\n"
        "1. Додайте мене до вашого групового чату.\n"
        "2. Запустіть у групі команду /newgame (можна з назвою, наприклад: "
        "<code>/newgame Новий рік 1000 крон</code>).\n"
        "3. Учасники натискають кнопку приєднання.\n"
        "4. Організатор натискає «Провести жеребкування» — кожен отримає свого підопічного тут, в особистих.\n"
        "5. Після жеребкування Санта може ставити підопічному анонімні запитання через бота!\n\n"
        "Щоб переглянути свої активні ігри, натисніть /my."
    )


@router.message(Command("my", "my_games"))
async def cmd_my_games(message: Message, db: Database, state: FSMContext) -> None:
    await state.clear()
    await _send_my_games(message, db)


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(
        "📖 <b>Довідка</b>\n\n"
        "<b>Команди в груповому чаті:</b>\n"
        "• /newgame [назва] — створити нову гру\n"
        "• /status — показати картку поточної гри\n"
        "• /draw — провести жеребкування (організатор або адмін)\n"
        "• /cancelgame — скасувати поточну гру\n\n"
        "<b>Команди в особистих повідомленнях:</b>\n"
        "• /my — мої активні ігри, підопічні та анонімний чат\n"
        "• /cancel — скасувати введення анонімного повідомлення"
    )


@router.message(Command("newgame", "new_game", "santa", "status", "draw", "cancelgame"))
async def cmd_group_only_hint(message: Message) -> None:
    await message.answer(
        "Ця команда працює у груповому чаті.\n"
        "Додайте мене до групи та викличте її там, а в особистих використовуйте /my."
    )


@router.message(Command("cancel"))
async def cmd_cancel_input(message: Message, state: FSMContext) -> None:
    current = await state.get_state()
    if current is None:
        await message.answer("Немає активної дії для скасування.")
        return
    await state.clear()
    await message.answer("Надсилання повідомлення скасовано.")


@router.callback_query(F.data == "cancel_anon")
async def cb_cancel_anon(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.answer("Скасовано.")
    if callback.message:
        await callback.message.answer("Надсилання повідомлення скасовано.")


@router.callback_query(F.data.startswith("ask:"))
async def cb_ask_target(
    callback: CallbackQuery, db: Database, state: FSMContext
) -> None:
    if not callback.data or callback.message is None:
        return

    game_id = _parse_game_id(callback.data, "ask:")
    if game_id is None:
        await callback.answer("Некоректні дані кнопки.", show_alert=True)
        return

    assignment = await db.get_assignment_for_santa(game_id, callback.from_user.id)
    if not assignment:
        await callback.answer(
            "Ця гра вже не активна або ви не є учасником.", show_alert=True
        )
        return

    await state.set_state(AnonChatStates.waiting_santa_question)
    await state.update_data(game_id=game_id)
    await callback.answer()
    await callback.message.answer(
        f"✍️ Напишіть анонімне запитання для вашого підопічного "
        f"({format_participant(assignment.receiver)}).\n"
        f"<i>Гра «{escape(assignment.game.title)}» • {escape(assignment.game.chat_title)}</i>\n\n"
        "Можна надіслати текст або фото з підписом. Ваше ім'я залишиться в таємниці.",
        reply_markup=cancel_input_keyboard(),
    )


@router.callback_query(F.data.startswith("reply_santa:"))
async def cb_reply_to_santa(
    callback: CallbackQuery, db: Database, state: FSMContext
) -> None:
    if not callback.data or callback.message is None:
        return

    game_id = _parse_game_id(callback.data, "reply_santa:")
    if game_id is None:
        await callback.answer("Некоректні дані кнопки.", show_alert=True)
        return

    assignment = await db.get_santa_for_receiver(game_id, callback.from_user.id)
    if not assignment:
        await callback.answer(
            "Ця гра вже не активна або ви не є учасником.", show_alert=True
        )
        return

    await state.set_state(AnonChatStates.waiting_target_reply)
    await state.update_data(game_id=game_id)
    await callback.answer()
    await callback.message.answer(
        f"✍️ Напишіть повідомлення для вашого Таємного Санти.\n"
        f"<i>Гра «{escape(assignment.game.title)}» • {escape(assignment.game.chat_title)}</i>\n\n"
        "Можна надіслати текст або фото з підписом.",
        reply_markup=cancel_input_keyboard(),
    )


@router.message(AnonChatStates.waiting_santa_question)
async def handle_santa_question(
    message: Message, bot: Bot, db: Database, state: FSMContext
) -> None:
    if message.from_user is None:
        return

    data = await state.get_data()
    game_id = data.get("game_id")
    if not isinstance(game_id, int):
        await state.clear()
        await message.answer("Сесія застаріла. Скористайтеся /my і спробуйте знову.")
        return

    photo_file_id = message.photo[-1].file_id if message.photo else None
    body = message.caption if photo_file_id else message.text
    if not photo_file_id and not body:
        await message.answer(
            "Підтримуються лише текстові повідомлення та фото. "
            "Надішліть текст/фото або натисніть «Скасувати».",
            reply_markup=cancel_input_keyboard(),
        )
        return

    if body and len(body) > 3500:
        await message.answer(
            "Повідомлення занадто довге (максимум 3500 символів). Скоротіть його та надішліть знову.",
            reply_markup=cancel_input_keyboard(),
        )
        return

    assignment = await db.get_assignment_for_santa(game_id, message.from_user.id)
    if not assignment:
        await state.clear()
        await message.answer("Гра вже завершена або скасована.")
        return

    formatted = format_santa_question_for_target(assignment.game, body)
    try:
        await _send_relayed_message(
            bot=bot,
            chat_id=assignment.receiver.user_id,
            formatted_text=formatted,
            photo_file_id=photo_file_id,
            reply_markup=reply_to_santa_keyboard(game_id),
        )
    except (TelegramForbiddenError, TelegramBadRequest) as exc:
        logger.warning(
            "Failed to deliver anon question in game %s: %s", game_id, exc
        )
        await state.clear()
        await message.answer(
            "⚠️ Не вдалося доставити повідомлення — схоже, ваш підопічний "
            "заблокував бота або ще не активував його."
        )
        return

    await db.log_anon_message(
        game_id=game_id,
        sender_id=message.from_user.id,
        recipient_id=assignment.receiver.user_id,
        direction="santa_to_target",
        content_type="photo" if photo_file_id else "text",
        body=body,
    )
    await state.clear()
    await message.answer(
        "✅ Ваше анонімне повідомлення надіслано підопічному!",
        reply_markup=santa_target_keyboard(game_id),
    )


@router.message(AnonChatStates.waiting_target_reply)
async def handle_target_reply(
    message: Message, bot: Bot, db: Database, state: FSMContext
) -> None:
    if message.from_user is None:
        return

    data = await state.get_data()
    game_id = data.get("game_id")
    if not isinstance(game_id, int):
        await state.clear()
        await message.answer("Сесія застаріла. Скористайтеся /my і спробуйте знову.")
        return

    photo_file_id = message.photo[-1].file_id if message.photo else None
    body = message.caption if photo_file_id else message.text
    if not photo_file_id and not body:
        await message.answer(
            "Підтримуються лише текстові повідомлення та фото. "
            "Надішліть текст/фото або натисніть «Скасувати».",
            reply_markup=cancel_input_keyboard(),
        )
        return

    if body and len(body) > 3500:
        await message.answer(
            "Повідомлення занадто довге (максимум 3500 символів). Скоротіть його та надішліть знову.",
            reply_markup=cancel_input_keyboard(),
        )
        return

    assignment = await db.get_santa_for_receiver(game_id, message.from_user.id)
    if not assignment:
        await state.clear()
        await message.answer("Гра вже завершена або скасована.")
        return

    formatted = format_target_reply_for_santa(
        assignment.game, assignment.receiver, body
    )
    try:
        await _send_relayed_message(
            bot=bot,
            chat_id=assignment.giver.user_id,
            formatted_text=formatted,
            photo_file_id=photo_file_id,
            reply_markup=santa_target_keyboard(game_id),
        )
    except (TelegramForbiddenError, TelegramBadRequest) as exc:
        logger.warning(
            "Failed to deliver target reply in game %s: %s", game_id, exc
        )
        await state.clear()
        await message.answer(
            "⚠️ Не вдалося доставити відповідь — схоже, ваш Санта заблокував бота."
        )
        return

    await db.log_anon_message(
        game_id=game_id,
        sender_id=message.from_user.id,
        recipient_id=assignment.giver.user_id,
        direction="target_to_santa",
        content_type="photo" if photo_file_id else "text",
        body=body,
    )
    await state.clear()
    await message.answer(
        "✅ Ваше повідомлення надіслано вашому Таємному Санті!",
        reply_markup=reply_to_santa_keyboard(game_id),
    )
