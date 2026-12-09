from __future__ import annotations

import logging
import secrets
import time
from html import escape

from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.types import Message

from bot.analyzer import analyze_message
from bot.database import Database
from bot.formatting import format_user_link

logger = logging.getLogger(__name__)

# Minimum seconds between automatic roasts in the same group so the bot stays funny, not spammy
ROAST_COOLDOWN_SECONDS = 30.0
_last_roast_at: dict[int, float] = {}

TYPO_FIX_ROASTS = (
    "📚 Опа, «<code>{word}</code>»! Ти це ліктем набирав чи олень по клавіатурі пробігся? Правильно — «<b>{fix}</b>» 🦌",
    "✍️ «<code>{word}</code>»... Не вмієш писати — проси буквар у Таємного Санти! Пишеться «<b>{fix}</b>» 📖",
    "👀 Вчителька мови щойно заплакала через «<code>{word}</code>». Запиши в блокнот: «<b>{fix}</b>» 🎅",
    "🚨 Поліція граматики зафіксувала «<code>{word}</code>»! Виправляй на «<b>{fix}</b>», поки Санта не додав вугілля 🪨",
    "🧠 «<code>{word}</code>» — це нове слово чи клавіатура вже святкує Новий рік? Правильно: «<b>{fix}</b>» 🎄",
)

TYPO_RAW_ROASTS = (
    "⌨️ «<code>{word}</code>» — це ти на якій мові зараз написав? Клавіатура в порядку чи пальці вже на святі?",
    "👀 «<code>{word}</code>»... Не вмієш писати — Санта вже запакував тобі новий словник під ялинку 📚",
    "🦌 Олень Рудольф намагався прочитати «<code>{word}</code>» і зламав роги. Пиши рівніше!",
)

SWEAR_ROASTS = (
    "🧼 {user}, рот із милом мити будемо чи одразу два мішки вугілля? Санта все записує в /scan 📝",
    "🚨 Зафіксовано мат у чаті! Рейтинг гріхів {user} щойно підскочив — перевір /scan 🔥",
    "🎅 {user}, такими словами ти собі на Новий рік максимум на шкарпетки напрацюєш 🧦",
    "📝 Ельфи акуратно записали цей мат у досьє {user}. У кінці року буде цікаво подивитись /scan 😈",
)

SWEAR_BYPASS_ROASTS = (
    "🚨 {user}, ти реально думав, що обманеш систему крапками, слешами чи латиницею? "
    "Не пробуй обійти правила — ти не хакер, ти просто клоун із +1 до матів у /scan 🤡📝",
    "🕵️‍♂️ Спроба обійти фільтр матів від {user} провалилася з тріском! "
    "Хитрий який знайшовся... Мат зараховано в досьє + окрема відмітка в чорному списку Санти 🔥",
    "⚠️ {user}, оці твої жалюгідні трюки з крапками, хештегами та транслітом — це дитячий садок. "
    "Не пробуй обійти правила: бот усе бачить, а вугілля вже гріється 🪨😈",
    "💀 {user} спробував надурити алгоритм і пробив дно. "
    "Система розумніша за тебе — мат усе одно полетів у базу, а ти спалився на весь чат 📉",
    "👀 Опа, {user}, вирішив обійти підрахунок матів як геній криптографії? "
    "Не вийде — спалився за секунду. Матюк записано, ганьба теж 🚨",
    "🔥 {user}, ховати мати за слешами, крапками й латиницею — це вже клініка. "
    "Не пробуй обійти правила, Санта все бачить і вже дістає ремінь 🎅🔪",
)

CAPS_ROASTS = (
    "📢 {user}, вимкни Caps Lock — олені на Північному полюсі аж підстрибнули!",
    "🔇 {user}, не кричи на весь чат, Санта ще не оглух 🎅",
)

router = Router(name="observer")
router.message.filter(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
    F.text | F.caption,
)


@router.message()
async def observe_group_message(message: Message, db: Database) -> None:
    if message.from_user is None or message.from_user.is_bot:
        return

    text = message.text or message.caption or ""
    if not text.strip():
        return

    is_slash_msg = text.lstrip().startswith("/")
    analysis = analyze_message(text)

    # Unmatched slash commands (like /nihuya or /aipidor) are recorded only when they contain swears
    if is_slash_msg and not analysis.swears:
        return

    await db.record_user_message(
        chat_id=message.chat.id,
        user_id=message.from_user.id,
        full_name=message.from_user.full_name,
        username=message.from_user.username,
        swear_delta=len(analysis.swears),
        typo_delta=0 if is_slash_msg else len(analysis.typos),
        caps_delta=0 if is_slash_msg else (1 if analysis.is_caps else 0),
        words=[] if is_slash_msg else analysis.favorite_candidates,
    )

    if not await db.is_roast_enabled(message.chat.id):
        return

    user_link = format_user_link(
        message.from_user.id,
        message.from_user.full_name,
        message.from_user.username,
    )

    # 100% immediate hard roast whenever someone tries to bypass swear counting (ignores cooldown!)
    if analysis.bypassed_swears:
        try:
            await message.reply(
                secrets.choice(SWEAR_BYPASS_ROASTS).format(user=user_link)
            )
        except TelegramAPIError as exc:
            logger.debug("Could not send bypass roast in chat %s: %s", message.chat.id, exc)
        return

    now = time.monotonic()
    last = _last_roast_at.get(message.chat.id, 0.0)
    if (now - last) < ROAST_COOLDOWN_SECONDS:
        return

    reply_text: str | None = None
    if analysis.typos and secrets.randbelow(100) < 70:
        typo = analysis.typos[0]
        if typo.suggestion:
            reply_text = secrets.choice(TYPO_FIX_ROASTS).format(
                word=escape(typo.word),
                fix=escape(typo.suggestion),
            )
        else:
            reply_text = secrets.choice(TYPO_RAW_ROASTS).format(
                word=escape(typo.word),
            )
    elif analysis.swears and secrets.randbelow(100) < 40:
        reply_text = secrets.choice(SWEAR_ROASTS).format(user=user_link)
    elif analysis.is_caps and secrets.randbelow(100) < 45:
        reply_text = secrets.choice(CAPS_ROASTS).format(user=user_link)

    if reply_text is None:
        return

    _last_roast_at[message.chat.id] = now
    try:
        await message.reply(reply_text)
    except TelegramAPIError as exc:
        logger.debug("Could not send real-time roast in chat %s: %s", message.chat.id, exc)
