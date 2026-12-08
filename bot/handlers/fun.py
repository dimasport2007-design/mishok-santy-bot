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
