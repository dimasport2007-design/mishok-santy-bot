from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from bot.database import UserGameSummary


def group_open_keyboard(game_id: int, bot_username: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🎅 Взяти участь",
                    callback_data=f"join:{game_id}",
                ),
                InlineKeyboardButton(
                    text="🚪 Вийти",
                    callback_data=f"leave:{game_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="✉️ Активувати бота і приєднатись",
                    url=f"https://t.me/{bot_username}?start=join_{game_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="🎲 Провести жеребкування",
                    callback_data=f"draw:{game_id}",
                ),
                InlineKeyboardButton(
                    text="❌ Скасувати",
                    callback_data=f"cancel:{game_id}",
                ),
            ],
        ]
    )


def group_drawn_keyboard(bot_username: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="📩 Відкрити бота (мій підопічний і чат)",
                    url=f"https://t.me/{bot_username}?start=my",
                ),
            ]
        ]
    )


def open_game_dm_keyboard(game_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🎁 Додати / змінити мій вішліст",
                    callback_data=f"wishlist:{game_id}",
                ),
            ]
        ]
    )


def santa_target_keyboard(game_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="❓ Написати підопічному анонімно",
                    callback_data=f"ask:{game_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="🎁 Мій вішліст (бачить лише мій Санта)",
                    callback_data=f"wishlist:{game_id}",
                ),
            ],
        ]
    )


def reply_to_santa_keyboard(game_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="💬 Відповісти Санті",
                    callback_data=f"reply_santa:{game_id}",
                ),
            ]
        ]
    )


def my_game_drawn_keyboard(game_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="❓ Написати підопічному анонімно",
                    callback_data=f"ask:{game_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="💬 Написати своєму Санті",
                    callback_data=f"reply_santa:{game_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="🎁 Мій вішліст",
                    callback_data=f"wishlist:{game_id}",
                ),
            ],
        ]
    )


def wishlist_input_keyboard(game_id: int, has_existing: bool) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if has_existing:
        rows.append(
            [
                InlineKeyboardButton(
                    text="🗑️ Очистити вішліст",
                    callback_data=f"clear_wishlist:{game_id}",
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(
                text="❌ Скасувати",
                callback_data="cancel_anon",
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def wishlist_game_picker_keyboard(
    games: list[UserGameSummary],
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for item in games:
        label = f"🎁 {item.game.title} ({item.game.chat_title})"
        rows.append(
            [
                InlineKeyboardButton(
                    text=label[:60],
                    callback_data=f"wishlist:{item.game.id}",
                )
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def cancel_input_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="❌ Скасувати",
                    callback_data="cancel_anon",
                ),
            ]
        ]
    )
