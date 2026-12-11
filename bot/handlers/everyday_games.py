from __future__ import annotations

import asyncio
import logging
import re
import secrets
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from html import escape

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest, TelegramForbiddenError
from aiogram.filters import Command, CommandObject, StateFilter
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from bot.battleship import COORD_RE, BattleshipMatch, Board, format_coord, parse_coord
from bot.database import Database
from bot.formatting import format_user_link
from bot.mode import ModeFilter

logger = logging.getLogger(__name__)
CET_TZ = timezone(timedelta(hours=1))

router = Router(name="everyday_games")
# Callbacks in DM (e.g. manual 10x10 Battleship) stay active even if the user's DM is in Santa mode.
router.callback_query.filter(ModeFilter("everyday", allow_private=True))

# Active in-memory Battleship matches: match_id -> BattleshipMatch
_BS_MATCHES: dict[str, BattleshipMatch] = {}

# Active in-memory reaction duels: duel_id -> DuelMatch
_DUELS: dict[str, DuelMatch] = {}


@dataclass
class DuelMatch:
    duel_id: str
    chat_id: int
    p1_id: int
    p1_name: str
    p1_username: str | None
    p2_id: int | None = None
    p2_name: str | None = None
    p2_username: str | None = None
    target_id: int | None = None  # optional specific challenged opponent
    stage: str = "waiting"  # waiting | armed | fire | done
    fire_at: float = 0.0


EIGHT_BALL_ANSWERS = (
    "🎱 Однозначно так — хоч раз у житті пощастить.",
    "🎱 Без сумнівів, але наслідки мені вже шкода.",
    "🎱 Так, якщо не полінуєшся (а ми ж знаємо, що полінуєшся).",
    "🎱 Шанси високі, приблизно як знайти заначку в зимовій куртці.",
    "🎱 Схоже, що так. Але перестрахуйся.",
    "🎱 50 на 50: або вийде, або буде класна історія для психотерапевта.",
    "🎱 Зараз туманно — запитай після кави.",
    "🎱 Краще навіть не знати відповіді, спи спокійно.",
    "🎱 Навіть не мрій.",
    "🎱 Ні. І ти сам це прекрасно знав ще до питання.",
    "🎱 Куля каже «ні», і здоровий глузд із нею повністю згоден.",
    "🎱 Шансів менше, ніж виспатися перед дедлайном.",
    "🎱 Абсолютно ні — збережи собі нерви й гроші.",
    "🎱 Звісно ні, але спробуй — нам потрібні смішні історії.",
)

DAILY_TITLES = (
    "👑 Бос дня",
    "🧠 Головний філософ дня",
    "🦥 Чемпіон прокрастинації дня",
    "💸 Фінансовий геній дня (на папері)",
    "🔥 Головний провокатор чату",
    "☕ Амбасадор кофеїну дня",
    "🎭 Легенда дня",
    "🤡 Почесний експерт із сумнівних ідей",
    "⚡ Людина з найкращою аурою дня",
    "🗿 Скеля спокою дня",
)


# --- Battleship 10x10 (/battleship) — Quick (Group) & Manual (DM Dual-Board) ---


async def _refresh_dm_setup(
    bot: Bot, match: BattleshipMatch, user_id: int, notice: str = ""
) -> None:
    msg_id = match.get_dm_msg_id(user_id)
    text = match.render_dm_setup_text(user_id, notice=notice)
    kb = match.build_dm_setup_keyboard(user_id)
    if msg_id is not None:
        try:
            await bot.edit_message_text(
                chat_id=user_id, message_id=msg_id, text=text, reply_markup=kb
            )
            return
        except TelegramBadRequest as exc:
            if "message is not modified" in str(exc).lower():
                return
    try:
        sent = await bot.send_message(chat_id=user_id, text=text, reply_markup=kb)
        match.set_dm_msg_id(user_id, sent.message_id)
    except TelegramAPIError as exc:
        logger.warning("Could not refresh DM setup for user %s: %s", user_id, exc)


async def _refresh_dm_battle(bot: Bot, match: BattleshipMatch, user_id: int) -> None:
    msg_id = match.get_dm_msg_id(user_id)
    text = match.render_dm_battle_text(user_id)
    kb = match.build_dm_battle_keyboard(user_id)
    if msg_id is not None:
        try:
            await bot.edit_message_text(
                chat_id=user_id, message_id=msg_id, text=text, reply_markup=kb
            )
            return
        except TelegramBadRequest as exc:
            if "message is not modified" in str(exc).lower():
                return
    try:
        sent = await bot.send_message(chat_id=user_id, text=text, reply_markup=kb)
        match.set_dm_msg_id(user_id, sent.message_id)
    except TelegramAPIError as exc:
        logger.warning("Could not refresh DM battle for user %s: %s", user_id, exc)


async def _sync_dm_both_players(bot: Bot, match: BattleshipMatch) -> None:
    assert match.p2_id is not None
    await _refresh_dm_battle(bot, match, match.p1_id)
    await _refresh_dm_battle(bot, match, match.p2_id)


async def _finish_match(
    bot: Bot, match: BattleshipMatch, winner_name: str, reason: str
) -> None:
    match.finished = True
    match.stage = "finished"
    _BS_MATCHES.pop(match.match_id, None)
    final_text = match.render_gameover_text(winner_name, reason)

    if match.mode == "dm" and match.p2_id is not None:
        for uid in (match.p1_id, match.p2_id):
            msg_id = match.get_dm_msg_id(uid)
            edited = False
            if msg_id is not None:
                try:
                    await bot.edit_message_text(
                        chat_id=uid, message_id=msg_id, text=final_text, reply_markup=None
                    )
                    edited = True
                except TelegramAPIError:
                    pass
            if not edited:
                try:
                    await bot.send_message(chat_id=uid, text=final_text)
                except TelegramAPIError:
                    pass
        try:
            await bot.send_message(chat_id=match.chat_id, text=final_text)
        except TelegramAPIError:
            pass
    else:
        if match.board_message_id is not None:
            try:
                await bot.edit_message_text(
                    chat_id=match.chat_id,
                    message_id=match.board_message_id,
                    text=final_text,
                    reply_markup=None,
                )
                return
            except TelegramAPIError:
                pass
        try:
            await bot.send_message(chat_id=match.chat_id, text=final_text)
        except TelegramAPIError:
            pass


async def _apply_shot(
    bot: Bot, match: BattleshipMatch, r: int, c: int
) -> tuple[str, bool]:
    """Execute a shot by the active player. Returns (toast_message, is_gameover)."""
    coord = format_coord(r, c)
    shooter_name = escape(match.active_player_name())
    defender_name = escape(match.defender_player_name())
    defender_board = match.defender_board()
    outcome = defender_board.shoot(r, c)

    if outcome == "repeat":
        return f"Сюди ({coord}) вже стріляли!", False

    match.selected_row = None
    match.p1_shot_row = None
    match.p2_shot_row = None

    if outcome == "miss":
        match.last_log = f"⚪ <b>{shooter_name}</b> промахнувся ({coord}). Хід переходить!"
        match.switch_turn()
        toast = f"⚪ Промах ({coord})!"
    elif outcome == "hit":
        match.last_log = f"🔥 <b>{shooter_name}</b> влучив у <b>{coord}</b>! Стріляє ще раз!"
        toast = f"🔥 Влучив у {coord}! Стріляй ще!"
    else:
        match.last_log = f"💥 <b>{shooter_name}</b> ПОТОПИВ корабель ({coord})! Стріляє ще раз!"
        toast = f"💥 Корабель потоплено ({coord})!"

    if defender_board.remaining_hp() == 0:
        winner_name = match.active_player_name()
        await _finish_match(
            bot, match, winner_name, f"весь флот знищено пострілом {coord} 💥"
        )
        return "🏆 ПЕРЕМОГА!", True

    if match.mode == "dm":
        await _sync_dm_both_players(bot, match)
        if outcome == "sunk":
            try:
                await bot.send_message(
                    chat_id=match.chat_id,
                    text=(
                        f"💥 <b>Морський бій:</b> <b>{shooter_name}</b> потопив корабель "
                        f"<b>{defender_name}</b> ({coord})! "
                        f"Залишилось кораблів: <b>{defender_board.remaining_ships()}</b>."
                    ),
                )
            except TelegramAPIError:
                pass
    else:
        if match.board_message_id is not None:
            try:
                await bot.edit_message_text(
                    chat_id=match.chat_id,
                    message_id=match.board_message_id,
                    text=match.render_status_text(),
                    reply_markup=match.build_board_keyboard(),
                )
            except TelegramBadRequest:
                pass

    return toast, False


@router.message(
    ModeFilter("everyday"),
    Command("battleship", "sea", "morskoy", "morskyi", ignore_case=True),
)
async def cmd_battleship(message: Message, bot_username: str) -> None:
    if message.from_user is None:
        return
    if message.chat.type not in {ChatType.GROUP, ChatType.SUPERGROUP}:
        await message.reply("⚓ Запусти /battleship у груповому чаті, щоб викликати друга на бій!")
        return

    match_id = secrets.token_hex(3)
    match = BattleshipMatch(
        match_id=match_id,
        chat_id=message.chat.id,
        p1_id=message.from_user.id,
        p1_name=message.from_user.full_name,
    )
    _BS_MATCHES[match_id] = match

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="⚡ Швидкий бій (авто в групі)",
                    callback_data=f"bs_join_q:{match_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="🎯 Своя розстановка (гра в ЛС із ботом)",
                    callback_data=f"bs_join_dm:{match_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="✉️ Відкрити бота в ЛС",
                    url=f"https://t.me/{bot_username}?start=battleship",
                ),
                InlineKeyboardButton(
                    text="❌ Скасувати",
                    callback_data=f"bs_cancel:{match_id}",
                ),
            ],
        ]
    )
    await message.answer(
        f"⚓ <b>Морський бій (10×10)</b>\n\n"
        f"🚢 <b>{escape(match.p1_name)}</b> викликає на бій! Класичний флот: 10 кораблів (20 ❤️).\n\n"
        "<b>Оберіть режим, щоб прийняти бій:</b>\n"
        "• <b>⚡ Швидкий бій</b> — авторозстановка, гра прямо тут у групі.\n"
        "• <b>🎯 Своя розстановка</b> — самі розставляєте кораблі в особистих із ботом, "
        "перемикаєтесь між <i>Моїм полем</i> і <i>Полем суперника</i> та стріляєте кнопками чи координатами (<code>B4</code>)!",
        reply_markup=kb,
    )


@router.callback_query(F.data.startswith("bs_cancel:"))
async def cb_bs_cancel(callback: CallbackQuery) -> None:
    if not callback.data or callback.message is None:
        return
    match_id = callback.data.split(":", maxsplit=1)[1]
    match = _BS_MATCHES.get(match_id)
    if match is None or match.p2_id is not None:
        await callback.answer("Цю гру вже не можна скасувати.", show_alert=True)
        return
    if callback.from_user.id != match.p1_id:
        await callback.answer("Скасувати може лише автор виклику.", show_alert=True)
        return
    _BS_MATCHES.pop(match_id, None)
    try:
        await callback.message.edit_text("⚓ Виклик на Морський бій скасовано.", reply_markup=None)
    except TelegramBadRequest:
        pass
    await callback.answer("Скасовано.")


@router.callback_query(F.data.startswith("bs_join_q:"))
async def cb_bs_join_quick(callback: CallbackQuery) -> None:
    if not callback.data or callback.message is None:
        return
    match_id = callback.data.split(":", maxsplit=1)[1]
    match = _BS_MATCHES.get(match_id)
    if match is None or match.finished or match.stage != "lobby":
        await callback.answer("Ця партія вже почалася або завершена.", show_alert=True)
        return
    if callback.from_user.id == match.p1_id:
        await callback.answer("Не можна грати самому проти себе — чекай друга!", show_alert=True)
        return

    match.mode = "quick"
    match.stage = "playing"
    match.p2_id = callback.from_user.id
    match.p2_name = callback.from_user.full_name
    match.board1 = Board.generate_random()
    match.board2 = Board.generate_random()
    match.turn_user_id = secrets.choice((match.p1_id, match.p2_id))
    match.board_message_id = callback.message.message_id
    match.last_log = f"Флоти розставлено! Першим стріляє <b>{escape(match.active_player_name())}</b>."

    try:
        await callback.message.edit_text(
            match.render_status_text(),
            reply_markup=match.build_board_keyboard(),
        )
    except TelegramBadRequest:
        pass
    await callback.answer("Швидкий бій почався! ⚓")


@router.callback_query(F.data.startswith("bs_join_dm:"))
async def cb_bs_join_dm(callback: CallbackQuery, bot: Bot, bot_username: str) -> None:
    if not callback.data or callback.message is None:
        return
    match_id = callback.data.split(":", maxsplit=1)[1]
    match = _BS_MATCHES.get(match_id)
    if match is None or match.finished or match.stage != "lobby":
        await callback.answer("Ця партія вже почалася або завершена.", show_alert=True)
        return
    if callback.from_user.id == match.p1_id:
        await callback.answer("Не можна грати самому проти себе — чекай друга!", show_alert=True)
        return

    p2_id = callback.from_user.id
    p2_name = callback.from_user.full_name

    # Prepare empty boards for manual placement
    match.mode = "dm"
    match.stage = "setup"
    match.p2_id = p2_id
    match.p2_name = p2_name
    match.board1 = Board.empty()
    match.board2 = Board.empty()

    # Verify BOTH players can receive DMs from the bot
    try:
        m1 = await bot.send_message(
            chat_id=match.p1_id,
            text=match.render_dm_setup_text(match.p1_id),
            reply_markup=match.build_dm_setup_keyboard(match.p1_id),
        )
        match.set_dm_msg_id(match.p1_id, m1.message_id)
    except (TelegramForbiddenError, TelegramBadRequest):
        match.stage = "lobby"
        match.p2_id = None
        match.p2_name = None
        await callback.answer(
            f"{match.p1_name} ще не запустив бота в особистих! Нехай натисне «Відкрити бота в ЛС» → Start.",
            show_alert=True,
        )
        return

    try:
        m2 = await bot.send_message(
            chat_id=p2_id,
            text=match.render_dm_setup_text(p2_id),
            reply_markup=match.build_dm_setup_keyboard(p2_id),
        )
        match.set_dm_msg_id(p2_id, m2.message_id)
    except (TelegramForbiddenError, TelegramBadRequest):
        # Clean up p1's setup message & revert to lobby
        try:
            await bot.delete_message(chat_id=match.p1_id, message_id=m1.message_id)
        except TelegramAPIError:
            pass
        match.stage = "lobby"
        match.p2_id = None
        match.p2_name = None
        match.p1_dm_msg_id = None
        await callback.answer(
            "Спочатку відкрий бота в особистих (кнопка «Відкрити бота в ЛС» → Start), а потім натисни ще раз!",
            show_alert=True,
        )
        return

    match.board_message_id = callback.message.message_id
    dm_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="📩 Перейти в особисті з ботом",
                    url=f"https://t.me/{bot_username}",
                )
            ]
        ]
    )
    try:
        await callback.message.edit_text(
            f"⚓ <b>Морський бій (10×10) — Ручна розстановка!</b>\n\n"
            f"🚢 <b>{escape(match.p1_name)}</b> vs <b>{escape(p2_name)}</b>\n\n"
            "Обом гравцям надіслано власні поля в особисті повідомлення. "
            "Розставляйте кораблі — як тільки обидва натиснуть «✅ Готовий», бій почнеться!",
            reply_markup=dm_kb,
        )
    except TelegramBadRequest:
        pass
    await callback.answer("Переходь в особисті з ботом — розставляй кораблі! 🚢")


@router.callback_query(F.data.startswith("bs_peek:"))
async def cb_bs_peek_own_board(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.data:
        return
    match_id = callback.data.split(":", maxsplit=1)[1]
    match = _BS_MATCHES.get(match_id)
    if match is None or match.finished or match.p2_id is None:
        await callback.answer("Партія вже завершена.", show_alert=True)
        return
    uid = callback.from_user.id
    if not match.is_player(uid):
        await callback.answer("Ти не гравець цієї партії!", show_alert=True)
        return

    my_board = match.player_board(uid)
    opp_name = escape(match.enemy_name(uid))
    try:
        await bot.send_message(
            chat_id=uid,
            text=(
                f"🚢 <b>Твоє поле у грі проти {opp_name}</b> "
                f"({my_board.remaining_hp()}/20 ❤️, кор.: {my_board.remaining_ships()}):\n\n"
                f"{my_board.render_labeled_grid(reveal=True)}\n"
                "<i>🌊 вода • 🟩 корабель • ⬜ мимо • 🔥 поранено • 💥 потоплено</i>"
            ),
        )
        await callback.answer("Надіслав твоє поле в особисті! 📩")
    except (TelegramForbiddenError, TelegramBadRequest):
        await callback.answer(
            "Спочатку запусти бота в особистих (/start), щоб я міг надіслати твоє поле!",
            show_alert=True,
        )


# --- DM Manual Fleet Setup Callbacks ---


@router.callback_query(F.data.startswith(("bs_srow:", "bs_sback:", "bs_place:", "bs_orient:", "bs_undo:", "bs_clear:", "bs_auto:", "bs_ready:")))
async def cb_bs_setup(callback: CallbackQuery, bot: Bot, bot_username: str) -> None:
    if not callback.data:
        return
    parts = callback.data.split(":")
    action = parts[0]
    match_id = parts[1]
    match = _BS_MATCHES.get(match_id)
    if match is None or match.finished or match.stage != "setup":
        await callback.answer("Етап розстановки вже завершено.", show_alert=True)
        return

    uid = callback.from_user.id
    if not match.is_player(uid):
        await callback.answer("Ти не гравець цієї партії!", show_alert=True)
        return
    if match.is_ready(uid):
        await callback.answer("Ти вже підтвердив готовність!", show_alert=False)
        return

    board = match.player_board(uid)
    notice = ""

    if action == "bs_srow" and len(parts) == 3 and parts[2].isdigit():
        match.set_setup_row(uid, int(parts[2]))
    elif action == "bs_sback":
        match.set_setup_row(uid, None)
    elif action == "bs_orient":
        match.toggle_horizontal(uid)
    elif action == "bs_undo":
        board.undo_last_ship()
        match.set_setup_row(uid, None)
    elif action == "bs_clear":
        board.clear_ships()
        match.set_setup_row(uid, None)
    elif action == "bs_auto":
        if not board.autofill_remaining():
            notice = "Не вдалося вмістити решту кораблів у вільні клітинки — натисни «Очистити» або «Назад»."
        match.set_setup_row(uid, None)
    elif action == "bs_place" and len(parts) == 4:
        r, c = int(parts[2]), int(parts[3])
        next_len = board.next_ship_length()
        if next_len is not None:
            if board.place_ship(r, c, next_len, match.get_horizontal(uid)):
                match.set_setup_row(uid, None)
            else:
                notice = (
                    f"Сюди ({format_coord(r, c)}) не можна поставити {next_len}-палубний "
                    "корабель (виходить за край або торкається іншого корабля)."
                )
    elif action == "bs_ready":
        if not board.is_fleet_complete():
            await callback.answer("Спочатку розстав усі 10 кораблів!", show_alert=True)
            return
        match.set_ready(uid, True)
        if match.p1_ready and match.p2_ready and match.p2_id is not None:
            match.stage = "playing"
            match.turn_user_id = secrets.choice((match.p1_id, match.p2_id))
            match.last_log = f"Обидва флоти готові! Першим стріляє <b>{escape(match.active_player_name())}</b>."
            await _sync_dm_both_players(bot, match)
            dm_kb = InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="📩 Перейти до бою в ЛС",
                            url=f"https://t.me/{bot_username}",
                        )
                    ]
                ]
            )
            if match.board_message_id is not None:
                try:
                    await bot.edit_message_text(
                        chat_id=match.chat_id,
                        message_id=match.board_message_id,
                        text=(
                            f"⚔️ <b>Морський бій (10×10) триває в особистих!</b>\n\n"
                            f"🚢 <b>{escape(match.p1_name)}</b> vs <b>{escape(match.p2_name or '')}</b>\n"
                            f"Першим стріляє <b>{escape(match.active_player_name())}</b>!"
                        ),
                        reply_markup=dm_kb,
                    )
                except TelegramAPIError:
                    pass
            await callback.answer("Бій почався! ⚓")
            return

    await _refresh_dm_setup(bot, match, uid, notice=notice)
    await callback.answer(notice or "Оновлено", show_alert=bool(notice))


# --- DM View Toggle (Own Board <-> Enemy Board) ---


@router.callback_query(F.data.startswith("bs_view:"))
async def cb_bs_view(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.data:
        return
    parts = callback.data.split(":")
    if len(parts) != 3 or parts[2] not in ("own", "enemy"):
        await callback.answer("Некоректний режим перегляду.", show_alert=True)
        return
    match = _BS_MATCHES.get(parts[1])
    if match is None or match.finished or match.stage != "playing":
        await callback.answer("Партія вже завершена.", show_alert=True)
        return
    uid = callback.from_user.id
    if not match.is_player(uid):
        await callback.answer("Ти не гравець цієї партії!", show_alert=True)
        return

    match.set_view(uid, parts[2])  # type: ignore[arg-type]
    await _refresh_dm_battle(bot, match, uid)
    await callback.answer("🚢 Твоє поле" if parts[2] == "own" else "🎯 Поле суперника")


# --- Shared Battle Callbacks (Row, Back, Shot, Forfeit) ---


@router.callback_query(F.data.startswith("bs_row:"))
async def cb_bs_row(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.data or callback.message is None:
        return
    parts = callback.data.split(":")
    if len(parts) != 3 or not parts[2].isdigit():
        await callback.answer("Некоректний рядок.", show_alert=True)
        return
    match = _BS_MATCHES.get(parts[1])
    if match is None or match.finished or match.stage != "playing":
        await callback.answer("Ця партія вже завершена.", show_alert=True)
        return
    uid = callback.from_user.id
    if uid != match.turn_user_id:
        await callback.answer(f"Зараз хід {match.active_player_name()}!", show_alert=False)
        return

    row_idx = int(parts[2])
    if match.mode == "dm":
        match.set_shot_row(uid, row_idx)
        await _refresh_dm_battle(bot, match, uid)
    else:
        match.selected_row = row_idx
        try:
            await callback.message.edit_text(
                match.render_status_text(),
                reply_markup=match.build_board_keyboard(),
            )
        except TelegramBadRequest:
            pass
    await callback.answer(f"Обрано ряд {row_idx + 1}")


@router.callback_query(F.data.startswith("bs_back:"))
async def cb_bs_back(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.data or callback.message is None:
        return
    match_id = callback.data.split(":", maxsplit=1)[1]
    match = _BS_MATCHES.get(match_id)
    if match is None or match.finished or match.stage != "playing":
        await callback.answer("Ця партія вже завершена.", show_alert=True)
        return
    uid = callback.from_user.id
    if uid != match.turn_user_id:
        await callback.answer(f"Зараз хід {match.active_player_name()}!", show_alert=False)
        return

    if match.mode == "dm":
        match.set_shot_row(uid, None)
        await _refresh_dm_battle(bot, match, uid)
    else:
        match.selected_row = None
        try:
            await callback.message.edit_text(
                match.render_status_text(),
                reply_markup=match.build_board_keyboard(),
            )
        except TelegramBadRequest:
            pass
    await callback.answer()


@router.callback_query(F.data.startswith("bs_forfeit:"))
async def cb_bs_forfeit(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.data:
        return
    match_id = callback.data.split(":", maxsplit=1)[1]
    match = _BS_MATCHES.get(match_id)
    if match is None or match.finished or match.p2_id is None:
        await callback.answer("Партія вже завершена.", show_alert=True)
        return
    if not match.is_player(callback.from_user.id):
        await callback.answer("Ти не береш участі в цій партії!", show_alert=True)
        return

    winner_name = match.enemy_name(callback.from_user.id)
    await _finish_match(bot, match, winner_name, "суперник здався 🏳️")
    await callback.answer("Гру завершено.")


@router.callback_query(F.data.startswith("bs_shot:"))
async def cb_bs_shot(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.data:
        return
    parts = callback.data.split(":")
    if len(parts) != 4:
        await callback.answer("Некоректні координати.", show_alert=True)
        return

    _, match_id, raw_r, raw_c = parts
    match = _BS_MATCHES.get(match_id)
    if match is None or match.finished or match.stage != "playing":
        await callback.answer("Ця партія вже завершена.", show_alert=True)
        return

    uid = callback.from_user.id
    if not match.is_player(uid):
        await callback.answer("Це не твоя партія! Запусти свою: /battleship", show_alert=True)
        return
    if uid != match.turn_user_id:
        await callback.answer(f"Зараз хід {match.active_player_name()}!", show_alert=False)
        return

    toast, is_over = await _apply_shot(bot, match, int(raw_r), int(raw_c))
    await callback.answer(toast, show_alert=is_over)


@router.message(
    StateFilter(None),
    ModeFilter("everyday", allow_private=True),
    F.text.regexp(COORD_RE),
)
async def msg_bs_coord_input(message: Message, bot: Bot) -> None:
    """Handle typed coordinates (e.g. 'B4', 'J10') in both Group (quick) and DM (setup/battle)."""
    if message.from_user is None or not message.text:
        return

    parsed = parse_coord(message.text)
    if parsed is None:
        return
    r, c = parsed
    uid = message.from_user.id

    # 1) Private chat: manual ship placement OR firing in DM battle
    if message.chat.type == ChatType.PRIVATE:
        for m in list(_BS_MATCHES.values()):
            if m.finished or m.mode != "dm" or not m.is_player(uid):
                continue
            if m.stage == "setup" and not m.is_ready(uid):
                board = m.player_board(uid)
                next_len = board.next_ship_length()
                if next_len is None:
                    return
                notice = ""
                if board.place_ship(r, c, next_len, m.get_horizontal(uid)):
                    m.set_setup_row(uid, None)
                else:
                    notice = (
                        f"Сюди ({format_coord(r, c)}) не можна поставити {next_len}-палубний "
                        "корабель (виходить за край або торкається іншого)."
                    )
                await _refresh_dm_setup(bot, m, uid, notice=notice)
                return
            if m.stage == "playing" and m.turn_user_id == uid:
                toast, _ = await _apply_shot(bot, m, r, c)
                if "вже стріляли" in toast:
                    await message.reply(toast)
                return
        return

    # 2) Group chat: firing in quick mode
    if message.chat.type in {ChatType.GROUP, ChatType.SUPERGROUP}:
        for m in list(_BS_MATCHES.values()):
            if (
                not m.finished
                and m.mode == "quick"
                and m.stage == "playing"
                and m.chat_id == message.chat.id
                and m.turn_user_id == uid
            ):
                toast, _ = await _apply_shot(bot, m, r, c)
                if "вже стріляли" in toast:
                    await message.reply(toast)
                return


# --- Reaction Duel (/duel, /dueltop) ---


@router.message(ModeFilter("everyday"), Command("duel", ignore_case=True))
async def cmd_duel(message: Message) -> None:
    if message.from_user is None:
        return
    if message.chat.type not in {ChatType.GROUP, ChatType.SUPERGROUP}:
        await message.reply("🔫 Дуель працює у груповому чаті!")
        return

    duel_id = secrets.token_hex(3)
    target_id: int | None = None
    target_line = "Будь-хто може прийняти виклик!"
    if (
        message.reply_to_message is not None
        and message.reply_to_message.from_user is not None
        and not message.reply_to_message.from_user.is_bot
        and message.reply_to_message.from_user.id != message.from_user.id
    ):
        tu = message.reply_to_message.from_user
        target_id = tu.id
        target_line = f"Викликано: {format_user_link(tu.id, tu.full_name, tu.username)}!"

    duel = DuelMatch(
        duel_id=duel_id,
        chat_id=message.chat.id,
        p1_id=message.from_user.id,
        p1_name=message.from_user.full_name,
        p1_username=message.from_user.username,
        target_id=target_id,
    )
    _DUELS[duel_id] = duel

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="⚔️ Прийняти дуель",
                    callback_data=f"duel_acc:{duel_id}",
                )
            ]
        ]
    )
    challenger = format_user_link(duel.p1_id, duel.p1_name, duel.p1_username)
    await message.answer(
        f"🔫 <b>Дуель на реакцію!</b>\n\n"
        f"{challenger} кидає рукавичку! {target_line}\n"
        "<i>Після старту чекайте сигнал «🔥 ВОГОНЬ!». Натиснеш раніше — фальстарт і поразка!</i>",
        reply_markup=kb,
    )


async def _run_duel_countdown(msg: Message, duel: DuelMatch) -> None:
    delay = 2.0 + (secrets.randbelow(2800) / 1000.0)
    await asyncio.sleep(delay)
    if duel.stage != "armed":
        return

    duel.stage = "fire"
    duel.fire_at = time.monotonic()
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="💥 ВОГОНЬ! ВИСТРІЛИТИ!",
                    callback_data=f"duel_fire:{duel.duel_id}",
                )
            ]
        ]
    )
    try:
        await msg.edit_text(
            f"🔥 <b>ВОГОНЬ!! ТИСНИ!!</b>\n\n"
            f"🔫 <b>{escape(duel.p1_name)}</b> vs <b>{escape(duel.p2_name or '')}</b>",
            reply_markup=kb,
        )
    except TelegramBadRequest:
        duel.stage = "done"
        _DUELS.pop(duel.duel_id, None)


@router.callback_query(F.data.startswith("duel_acc:"))
async def cb_duel_accept(callback: CallbackQuery) -> None:
    if not callback.data or callback.message is None:
        return
    duel_id = callback.data.split(":", maxsplit=1)[1]
    duel = _DUELS.get(duel_id)
    if duel is None or duel.stage != "waiting":
        await callback.answer("Ця дуель вже почалася або завершена.", show_alert=True)
        return
    if callback.from_user.id == duel.p1_id:
        await callback.answer("Не можна викликати на дуель самого себе!", show_alert=True)
        return
    if duel.target_id is not None and callback.from_user.id != duel.target_id:
        await callback.answer("Виклик кинули іншій людині!", show_alert=True)
        return

    duel.p2_id = callback.from_user.id
    duel.p2_name = callback.from_user.full_name
    duel.p2_username = callback.from_user.username
    duel.stage = "armed"

    bait_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="⏳ ЧЕКАЙ СИГНАЛУ...",
                    callback_data=f"duel_early:{duel_id}",
                )
            ]
        ]
    )
    try:
        await callback.message.edit_text(
            f"🔫 <b>Дуель: {escape(duel.p1_name)} vs {escape(duel.p2_name)}</b>\n\n"
            "⏳ <b>Приготуйтесь… не тисніть раніше сигналу!</b>",
            reply_markup=bait_kb,
        )
    except TelegramBadRequest:
        pass
    await callback.answer("Готуйся!")
    asyncio.create_task(_run_duel_countdown(callback.message, duel))  # type: ignore[arg-type]


@router.callback_query(F.data.startswith("duel_early:"))
async def cb_duel_early(callback: CallbackQuery, db: Database) -> None:
    if not callback.data or callback.message is None:
        return
    duel_id = callback.data.split(":", maxsplit=1)[1]
    duel = _DUELS.get(duel_id)
    if duel is None or duel.stage != "armed" or duel.p2_id is None:
        await callback.answer()
        return

    uid = callback.from_user.id
    if uid not in (duel.p1_id, duel.p2_id):
        await callback.answer("Ти не береш участі в цій дуелі!", show_alert=True)
        return

    duel.stage = "done"
    _DUELS.pop(duel_id, None)

    if uid == duel.p1_id:
        w_id, w_name, w_un = duel.p2_id, duel.p2_name or "Гравець 2", duel.p2_username
        l_id, l_name, l_un = duel.p1_id, duel.p1_name, duel.p1_username
    else:
        w_id, w_name, w_un = duel.p1_id, duel.p1_name, duel.p1_username
        l_id, l_name, l_un = duel.p2_id, duel.p2_name or "Гравець 2", duel.p2_username

    await db.record_duel_result(
        duel.chat_id, w_id, w_name, w_un, l_id, l_name, l_un, reaction_ms=9999
    )
    try:
        await callback.message.edit_text(
            f"🤦 <b>ФАЛЬСТАРТ!</b>\n\n"
            f"<b>{escape(l_name)}</b> смикнув курок раніше сигналу і сам себе підстрелив!\n"
            f"🏆 Переможець: <b>{escape(w_name)}</b>!",
            reply_markup=None,
        )
    except TelegramBadRequest:
        pass
    await callback.answer("Фальстарт! Ти програв 🤦", show_alert=True)


@router.callback_query(F.data.startswith("duel_fire:"))
async def cb_duel_fire(callback: CallbackQuery, db: Database) -> None:
    if not callback.data or callback.message is None:
        return
    duel_id = callback.data.split(":", maxsplit=1)[1]
    duel = _DUELS.get(duel_id)
    if duel is None or duel.stage != "fire" or duel.p2_id is None:
        await callback.answer("Пізно — постріл уже пролунав!", show_alert=False)
        return

    uid = callback.from_user.id
    if uid not in (duel.p1_id, duel.p2_id):
        await callback.answer("Ти не дуелянт!", show_alert=True)
        return

    duel.stage = "done"
    _DUELS.pop(duel_id, None)
    reaction_ms = max(1, int((time.monotonic() - duel.fire_at) * 1000))

    if uid == duel.p1_id:
        w_id, w_name, w_un = duel.p1_id, duel.p1_name, duel.p1_username
        l_id, l_name, l_un = duel.p2_id, duel.p2_name or "Гравець 2", duel.p2_username
    else:
        w_id, w_name, w_un = duel.p2_id, duel.p2_name or "Гравець 2", duel.p2_username
        l_id, l_name, l_un = duel.p1_id, duel.p1_name, duel.p1_username

    await db.record_duel_result(
        duel.chat_id, w_id, w_name, w_un, l_id, l_name, l_un, reaction_ms=reaction_ms
    )
    try:
        await callback.message.edit_text(
            f"💥 <b>БАХ! ДУЕЛЬ ЗАВЕРШЕНО!</b>\n\n"
            f"🏆 Переможець: <b>{escape(w_name)}</b>\n"
            f"⚡ Реакція: <b>{reaction_ms} мс</b>\n"
            f"💀 Переможений: <b>{escape(l_name)}</b>\n\n"
            "<i>Рейтинг дуелянтів: /dueltop</i>",
            reply_markup=None,
        )
    except TelegramBadRequest:
        pass
    await callback.answer(f"🏆 Ти переміг за {reaction_ms} мс!", show_alert=True)


@router.message(ModeFilter("everyday"), Command("dueltop", ignore_case=True))
async def cmd_dueltop(message: Message, db: Database) -> None:
    stats = await db.list_duel_leaderboard(message.chat.id, limit=10)
    if not stats:
        await message.reply("🔫 У цьому чаті ще не було дуелей. Виклич когось командою /duel!")
        return

    lines = []
    for i, s in enumerate(stats, start=1):
        best = f" • рекорд {s.best_ms} мс" if s.best_ms and s.best_ms < 9999 else ""
        lines.append(
            f"{i}. <b>{escape(s.full_name)}</b> — {s.wins}🏆 / {s.losses}💀{best}"
        )
    await message.reply("🔫 <b>Топ дуелянтів чату:</b>\n\n" + "\n".join(lines))


# --- Chat Leaderboard (/top) ---


@router.message(ModeFilter("everyday"), Command("top", "stats", ignore_case=True))
async def cmd_top(message: Message, db: Database) -> None:
    if message.chat.type not in {ChatType.GROUP, ChatType.SUPERGROUP}:
        await message.reply("Команда /top працює у груповому чаті.")
        return

    users = await db.list_chat_users(message.chat.id)
    if not users:
        await message.reply("📊 Поки що замало повідомлень для рейтингу — поспілкуйтеся трохи в чаті!")
        return

    def _fmt_top(items, attr: str, suffix: str) -> str:
        filtered = [u for u in items if getattr(u, attr) > 0][:5]
        if not filtered:
            return "<i>поки чисто</i>"
        return "\n".join(
            f"  {i}. {escape(u.full_name)} — <b>{getattr(u, attr)}</b> {suffix}"
            for i, u in enumerate(filtered, start=1)
        )

    by_msgs = sorted(users, key=lambda u: u.messages_count, reverse=True)
    by_swears = sorted(users, key=lambda u: u.swear_count, reverse=True)
    by_typos = sorted(users, key=lambda u: u.typo_count, reverse=True)
    by_caps = sorted(users, key=lambda u: u.caps_count, reverse=True)

    await message.reply(
        "📊 <b>Рейтинг чату</b>\n\n"
        f"💬 <b>Топ балакунів:</b>\n{_fmt_top(by_msgs, 'messages_count', 'повід.')}\n\n"
        f"🤬 <b>Топ по матах:</b>\n{_fmt_top(by_swears, 'swear_count', 'мат.')}\n\n"
        f"📚 <b>Топ по помилках:</b>\n{_fmt_top(by_typos, 'typo_count', 'пом.')}\n\n"
        f"📢 <b>Крикуни CAPS LOCK:</b>\n{_fmt_top(by_caps, 'caps_count', 'раз.')}"
    )


# --- Magic 8-Ball (/8ball) ---


@router.message(ModeFilter("everyday"), Command("8ball", "ball", "shar", ignore_case=True))
async def cmd_8ball(message: Message, command: CommandObject) -> None:
    q = (command.args or "").strip()
    answer = secrets.choice(EIGHT_BALL_ANSWERS)
    if q:
        await message.reply(f"❓ <i>{escape(q)}</i>\n\n{answer}")
    else:
        await message.reply(answer)


# --- Daily Title (/daily) ---


@router.message(ModeFilter("everyday"), Command("daily", ignore_case=True))
async def cmd_daily(message: Message, db: Database) -> None:
    if message.chat.type not in {ChatType.GROUP, ChatType.SUPERGROUP}:
        await message.reply("Команда /daily працює у груповому чаті.")
        return

    day_key = datetime.now(CET_TZ).strftime("%Y-%m-%d")
    existing = await db.get_daily_title(message.chat.id, day_key)
    if existing is not None:
        leaders = await db.list_daily_leaders(message.chat.id, limit=5)
        leaders_str = "\n".join(
            f"{i}. {escape(name)} — <b>{cnt}</b> раз(ів)"
            for i, (name, cnt) in enumerate(leaders, start=1)
        )
        winner_link = format_user_link(
            existing.user_id, existing.full_name, existing.username
        )
        await message.reply(
            f"📅 Сьогодні титул уже розіграно!\n\n"
            f"<b>{escape(existing.title)}</b>: {winner_link}\n\n"
            f"🏆 <b>Топ володарів титулів:</b>\n{leaders_str}"
        )
        return

    users = await db.list_chat_users(message.chat.id)
    if not users:
        await message.reply("Поки що замало активних учасників у базі чату — напишіть кілька повідомлень!")
        return

    chosen = secrets.choice(users)
    title = secrets.choice(DAILY_TITLES)
    _, rec = await db.save_daily_title(
        chat_id=message.chat.id,
        day_key=day_key,
        user_id=chosen.user_id,
        full_name=chosen.full_name,
        username=chosen.username,
        title=title,
    )
    winner_link = format_user_link(rec.user_id, rec.full_name, rec.username)
    await message.reply(
        f"🥁 Барабанний дріб...\n\n"
        f"Сьогоднішній <b>{escape(rec.title)}</b> — це {winner_link}! 🎉"
    )


# --- Ship (/ship) ---


@router.message(ModeFilter("everyday"), Command("ship", "match", ignore_case=True))
async def cmd_ship(message: Message, command: CommandObject, db: Database) -> None:
    raw = (command.args or "").strip()
    name1: str | None = None
    name2: str | None = None

    if raw:
        parts = [p.strip() for p in re.split(r"[,+]|(?:\s+[іи&]\s+)", raw) if p.strip()]
        if len(parts) >= 2:
            name1, name2 = parts[0], parts[1]
    elif (
        message.reply_to_message is not None
        and message.reply_to_message.from_user is not None
        and message.from_user is not None
    ):
        name1 = message.from_user.full_name
        name2 = message.reply_to_message.from_user.full_name
    elif message.chat.type in {ChatType.GROUP, ChatType.SUPERGROUP}:
        users = await db.list_chat_users(message.chat.id)
        if len(users) >= 2:
            rng = secrets.SystemRandom()
            pair = rng.sample(users, 2)
            name1, name2 = pair[0].full_name, pair[1].full_name

    if not name1 or not name2:
        await message.reply(
            "Вкажи два імені: <code>/ship Аня, Богдан</code> (або відповідай /ship на повідомлення друга, "
            "або просто /ship у групі з 2+ активними учасниками)!"
        )
        return

    score = secrets.randbelow(101)
    filled = round(score / 10)
    bar = "❤️" * filled + "🖤" * (10 - filled)

    if score <= 20:
        verdict = "Краще тримати їх на різних континентах 💀"
    elif score <= 45:
        verdict = "Ну хіба що разом постояти в черзі за кавою ☕"
    elif score <= 75:
        verdict = "Непоганий дует — уже можна ділити один чек на двох 💸"
    elif score <= 94:
        verdict = "Іскра летить! Усі в чаті вже пакують попкорн 🔥"
    else:
        verdict = "100% ідеальний метч, весілля оплачує чат 💍🥂"

    await message.reply(
        f"💘 <b>Сумісність: {escape(name1)} + {escape(name2)}</b>\n\n"
        f"{bar} <b>{score}%</b>\n"
        f"<i>{verdict}</i>"
    )
