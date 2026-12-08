from __future__ import annotations

import secrets

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from bot.formatting import format_user_link

router = Router(name="fun")

SOSAT_JOKES = (
    "🍬 {user}, тримай святковий льодяник! Сьогодні ти точно в списку нечемних, "
    "тож замість подарунка мрії — карамелька зі смаком м'яти 🎅",
    "🎅 Санта перевірив твою поведінку, {user}... У мішку залишився тільки "
    "чупа-чупс і шматочок вугілля. Смачного! 🍭",
    "🚨 УВАГА! {user} щойно активував секретний режим ельфів! Офіційний подарунок "
    "на цей рік: пів кіло смоктальних цукерок «Барбарис» 🍬",
    "🦌 Олень Рудольф у шоці від таких команд, {user}. Ось тобі новорічна "
    "тростинка — смокчи на здоров'я! 🍭✨",
    "📜 Санта записав {user} у список особливих побажань... Тепер твій Таємний "
    "Санта точно знає, що дарувати — коробку льодяників 😏🍬",
    "🎁 Відкриваємо мішок Санти для {user}... А там великий святковий льодяник "
    "на паличці! Що замовляв — те й отримав 🍭🎅",
    "❄️ Ельфи провели екстрену нараду й присудили {user} звання "
    "«Головний дегустатор карамельок» 🏆🍬",
)

GIVE_ME_1MIL_JOKES = (
    "💸 Переказ 1 000 000 для {user} схвалено! Валюта: зімбабвійські долари "
    "2008 року. Вітаю, тепер вистачить рівно на пів сірника 🔥",
    "🏥 Санта вже домовився з приватною клінікою, {user}. Мільйон буде вже "
    "завтра — залишилося тільки обрати, яку саме нирку ти менше любиш 🔪💼",
    "📉 {user}, на твій рахунок зараховано 1 000 000! Після податків, комісії "
    "ельфів та інфляції — до виплати 0.00, і ти ще винен Санті 140 крон за обслуговування 🧾",
    "🪦 Гарна новина, {user}: Санта знайшов для тебе мільйон! Погана новина: "
    "він у спадку родича, який планує тебе пережити 👴💰",
    "🏦 Запит на 1 000 000 для {user} у черзі. Гроші доставлять оленями "
    "приблизно у 2097 році — якраз вистачить на дуже стильний пам'ятник 🦌⚰️",
    "🎰 Санта глянув на твою кредитну історію, {user}. Останній, хто позичив "
    "тобі гроші, досі лікує нерви на Північному полюсі. Тримай купюру з «Монополії» 🎲💸",
    "🚨 Податкова вже виїхала до {user} з'ясувати, звідки раптом узявся мільйон. "
    "Санта тут ні до чого — він тебе вперше бачить 🕶️🚓",
)


@router.message(Command("sosat"))
async def cmd_sosat(message: Message) -> None:
    if message.from_user is None:
        return

    user_mention = format_user_link(
        message.from_user.id,
        message.from_user.full_name,
        message.from_user.username,
    )
    joke = secrets.choice(SOSAT_JOKES).format(user=user_mention)
    await message.reply(joke)


@router.message(Command("give_me_1mil"))
async def cmd_give_me_1mil(message: Message) -> None:
    if message.from_user is None:
        return

    user_mention = format_user_link(
        message.from_user.id,
        message.from_user.full_name,
        message.from_user.username,
    )
    joke = secrets.choice(GIVE_ME_1MIL_JOKES).format(user=user_mention)
    await message.reply(joke)
