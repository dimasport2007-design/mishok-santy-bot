from __future__ import annotations

import re
import secrets
import time
from datetime import date, datetime
from html import escape

from aiogram import Bot, F, Router
from aiogram.enums import ChatMemberStatus, ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from bot.database import Database
from bot.formatting import format_user_link
from bot.mode import ModeFilter

router = Router(name="everyday")
router.message.filter(ModeFilter("everyday"))
router.callback_query.filter(ModeFilter("everyday"))

DURATION_TOKEN_RE = re.compile(
    r"(\d+)\s*(d|дн|д|h|год|г|ч|m|хв|мин|м|s|сек|с)",
    re.IGNORECASE,
)
DICE_RE = re.compile(r"^(\d+)d(\d+)$", re.IGNORECASE)
BDAY_RE = re.compile(r"^(\d{1,2})[.\-/](\d{1,2})(?:[.\-/]\d{2,4})?$")

UNIT_SECONDS: dict[str, int] = {
    "d": 86400,
    "дн": 86400,
    "д": 86400,
    "h": 3600,
    "год": 3600,
    "г": 3600,
    "ч": 3600,
    "m": 60,
    "хв": 60,
    "мин": 60,
    "м": 60,
    "s": 1,
    "сек": 1,
    "с": 1,
}

DISABLED_SANTA_COMMANDS = (
    "newgame",
    "new_game",
    "santa",
    "status",
    "draw",
    "cancelgame",
    "my",
    "my_games",
    "wishlist",
    "wish",
    "sosat",
    "give_me_1mil",
    "imperium",
    "exterminatus",
    "nikita",
    "2027",
    "fate",
    "ilya",
    "prostitutka",
    "roulette",
    "ruletka",
    "scan",
    "skan",
    "words",
    "topwords",
    "slova",
    "omnissiah",
    "mechanicus",
    "reset_theme",
    "unomnissiah",
    "scam",
    "scum",
    "skam",
    "mamont",
    "unscam",
    "unscum",
    "unskam",
    "unmamont",
    "otkazano",
)


def parse_duration_seconds(token: str) -> int | None:
    """Parse durations like '10m', '2h30m', '1d', '45s', '20хв' into seconds."""
    matches = list(DURATION_TOKEN_RE.finditer(token.strip()))
    if not matches:
        return None
    # Ensure the entire token consists only of duration parts
    reconstructed = "".join(m.group(0) for m in matches)
    if reconstructed.replace(" ", "") != token.strip().replace(" ", ""):
        return None

    total = 0
    for m in matches:
        amount = int(m.group(1))
        unit = m.group(2).lower()
        total += amount * UNIT_SECONDS[unit]

    if total < 10 or total > 365 * 86400:
        return None
    return total


def format_duration_human(seconds: int) -> str:
    if seconds < 60:
        return f"{seconds} сек"
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    mins, secs = divmod(rem, 60)
    parts: list[str] = []
    if days:
        parts.append(f"{days} дн")
    if hours:
        parts.append(f"{hours} год")
    if mins:
        parts.append(f"{mins} хв")
    if secs and not days and not hours:
        parts.append(f"{secs} сек")
    return " ".join(parts)


async def _is_group_admin(bot: Bot, chat_id: int, user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(chat_id, user_id)
        return member.status in {ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}
    except TelegramAPIError:
        return False


@router.message(CommandStart())
async def cmd_everyday_start(message: Message) -> None:
    await message.answer(
        "⚡ <b>Привіт! Я Чат-Бот — помічник для твоєї компанії.</b>\n\n"
        "Додай мене в груповий чат або користуйся тут. Список усіх можливостей — /help."
    )


@router.message(Command("help"))
async def cmd_everyday_help(message: Message) -> None:
    await message.answer(
        "⚡ <b>Команди Чат-Бота</b>\n\n"
        "<b>🎲 Вирішувач суперечок:</b>\n"
        "• <code>/choose піца, суші, бургери</code> — обирає випадковий варіант\n"
        "• <code>/who [питання]</code> — випадково обирає учасника чату\n"
        "• <code>/coin</code> — підкинути монетку\n"
        "• <code>/roll [20 або 2d6]</code> — кинути кубик (за замовч. 1–100)\n\n"
        "<b>💸 Поділ чеку:</b>\n"
        "• <code>/split 1250 4</code> або <code>/split 1250 4 10%</code> — рахує суму на кожного\n\n"
        "<b>⏰ Нагадування:</b>\n"
        "• <code>/remind 30m зайти в дискорд</code> — нагадає вчасно (<code>s/m/h/d</code>)\n"
        "• <code>/reminders</code> — твої активні нагадування\n\n"
        "<b>💬 Цитатник чату:</b>\n"
        "• <code>/quote</code> <i>(у відповідь на повідомлення)</i> — зберегти цитату\n"
        "• <code>/quotes [ім'я | list]</code> — випадкова цитата або список\n"
        "• <code>/delquote ID</code> — видалити цитату\n\n"
        "<b>📝 Спільний блокнот:</b>\n"
        "• <code>/note текст</code> — зберегти нотатку чату\n"
        "• <code>/notes</code> — показати всі нотатки\n"
        "• <code>/delnote ID</code> — видалити нотатку\n\n"
        "<b>🎂 Дні народження:</b>\n"
        "• <code>/bday 14.05</code> — записати свій день народження\n"
        "• <code>/bdays</code> — найближчі дні народження в групі\n\n"
        "<b>🔥 Інше:</b>\n"
        "• <code>/roast</code> — увімкнути/вимкнути підколи в чаті (адмін)"
    )


@router.message(Command("choose", "choice", "vybir", ignore_case=True))
async def cmd_choose(message: Message, command: CommandObject) -> None:
    raw = (command.args or "").strip()
    if not raw:
        await message.reply(
            "Напиши варіанти через кому, наприклад:\n<code>/choose піца, суші, бургери</code>"
        )
        return

    parts = [
        p.strip()
        for p in re.split(r"[,;|\n]+|\s+(?:або|или|or)\s+", raw, flags=re.IGNORECASE)
        if p.strip()
    ]
    if len(parts) < 2:
        await message.reply("Потрібно щонайменше 2 варіанти (розділяй комою або словом «або»).")
        return

    picked = secrets.choice(parts)
    await message.reply(f"🎯 Я обираю: <b>{escape(picked)}</b>")


@router.message(Command("who", "khto", ignore_case=True))
async def cmd_who(message: Message, command: CommandObject, db: Database) -> None:
    if message.chat.type not in {ChatType.GROUP, ChatType.SUPERGROUP}:
        await message.reply("Команда /who працює у груповому чаті.")
        return

    users = await db.list_chat_users(message.chat.id)
    if not users:
        await message.reply(
            "Поки що в базі цього чату замало активних учасників — напишіть пару повідомлень і спробуйте знову!"
        )
        return

    chosen = secrets.choice(users)
    mention = format_user_link(chosen.user_id, chosen.full_name, chosen.username)
    question = (command.args or "").strip()
    if question:
        await message.reply(f"🎯 <b>{escape(question)}</b>\n👉 Вибір випав на {mention}!")
    else:
        await message.reply(f"🎯 Випадковий вибір чату: {mention}!")


@router.message(Command("coin", "flip", ignore_case=True))
async def cmd_coin(message: Message) -> None:
    roll = secrets.randbelow(101)
    if roll == 0:
        await message.reply("🪙 Монета стала <b>на ребро</b>! Ну це реально 1% удачі — вирішуйте самі.")
    elif roll <= 50:
        await message.reply("🪙 Випав <b>Орел</b>!")
    else:
        await message.reply("🪙 Випала <b>Решка</b>!")


@router.message(Command("roll", "dice", ignore_case=True))
async def cmd_roll(message: Message, command: CommandObject) -> None:
    arg = (command.args or "").strip()
    if not arg:
        val = secrets.randbelow(100) + 1
        await message.reply(f"🎲 Випало: <b>{val}</b> <i>(1–100)</i>")
        return

    m = DICE_RE.match(arg)
    if m:
        count = int(m.group(1))
        sides = int(m.group(2))
        if count < 1 or count > 20 or sides < 2 or sides > 1000:
            await message.reply("Дозволено від 1 до 20 кубиків і від 2 до 1000 граней (наприклад, <code>/roll 2d6</code>).")
            return
        rolls = [secrets.randbelow(sides) + 1 for _ in range(count)]
        detail = " + ".join(str(r) for r in rolls)
        await message.reply(f"🎲 <code>{count}d{sides}</code>: {detail} = <b>{sum(rolls)}</b>")
        return

    if arg.isdigit():
        upper = int(arg)
        if upper < 2 or upper > 1_000_000:
            await message.reply("Вкажи число від 2 до 1 000 000.")
            return
        val = secrets.randbelow(upper) + 1
        await message.reply(f"🎲 Випало: <b>{val}</b> <i>(1–{upper})</i>")
        return

    await message.reply("Приклад використання: <code>/roll</code>, <code>/roll 20</code> або <code>/roll 2d6</code>.")


@router.message(Command("split", "bill", ignore_case=True))
async def cmd_split(message: Message, command: CommandObject) -> None:
    parts = (command.args or "").strip().split()
    if len(parts) < 2:
        await message.reply(
            "Формат: <code>/split сума кількість [чайові%]</code>\n"
            "Приклади:\n• <code>/split 1250 4</code>\n• <code>/split 1250 4 10%</code>"
        )
        return

    try:
        amount = float(parts[0].replace(",", "."))
        people = int(parts[1])
        tip_pct = 0.0
        if len(parts) >= 3:
            tip_pct = float(parts[2].rstrip("%").replace(",", "."))
    except ValueError:
        await message.reply("Некоректні числа. Приклад: <code>/split 1250 4 10%</code>")
        return

    if amount <= 0 or people < 1 or people > 1000 or tip_pct < 0 or tip_pct > 200:
        await message.reply("Перевір суму, кількість людей (1–1000) та відсоток чайових (0–200%).")
        return

    tip_amount = amount * (tip_pct / 100.0)
    total = amount + tip_amount
    per_person = total / people

    tip_line = (
        f"• Чайові ({tip_pct:g}%): <b>{tip_amount:.2f}</b>\n"
        f"• Разом: <b>{total:.2f}</b>\n"
        if tip_pct > 0
        else ""
    )
    await message.reply(
        "💸 <b>Поділ рахунку</b>\n\n"
        f"• Сума чеку: <b>{amount:.2f}</b>\n"
        f"{tip_line}"
        f"• Людей: <b>{people}</b>\n\n"
        f"👉 З кожного по: <b>{per_person:.2f}</b>"
    )


@router.message(Command("remind", "reminder", ignore_case=True))
async def cmd_remind(message: Message, command: CommandObject, db: Database) -> None:
    if message.from_user is None:
        return

    raw = (command.args or "").strip()
    parts = raw.split(maxsplit=1)
    if len(parts) < 2:
        await message.reply(
            "Формат: <code>/remind час текст</code>\n"
            "Приклади:\n"
            "• <code>/remind 15m вимкнути духовку</code>\n"
            "• <code>/remind 2h30m збір у дискорді</code>\n"
            "• <code>/remind 1d заплатити за інтернет</code>"
        )
        return

    seconds = parse_duration_seconds(parts[0])
    if seconds is None:
        await message.reply(
            "Не зрозумів час. Використовуй формат на кшталт <code>30s</code>, <code>15m</code>, "
            "<code>2h</code>, <code>1d</code> (від 10 сек до 365 днів)."
        )
        return

    text = parts[1].strip()[:500]
    due_at = int(time.time()) + seconds
    rem = await db.add_reminder(
        chat_id=message.chat.id,
        user_id=message.from_user.id,
        full_name=message.from_user.full_name,
        username=message.from_user.username,
        text=text,
        due_at=due_at,
    )
    await message.reply(
        f"⏰ Нагадування <b>#{rem.id}</b> збережено!\n"
        f"Нагадаю через <b>{format_duration_human(seconds)}</b>:\n"
        f"<blockquote>{escape(text)}</blockquote>"
    )


@router.message(Command("reminders", ignore_case=True))
async def cmd_reminders(message: Message, db: Database) -> None:
    if message.from_user is None:
        return

    reminders = await db.list_user_reminders(message.chat.id, message.from_user.id)
    if not reminders:
        await message.reply("У тебе немає активних нагадувань у цьому чаті. Додати: <code>/remind 15m текст</code>")
        return

    now_ts = int(time.time())
    lines: list[str] = []
    buttons: list[list[InlineKeyboardButton]] = []
    for rem in reminders[:10]:
        left = max(1, rem.due_at - now_ts)
        preview = rem.text[:45] + ("…" if len(rem.text) > 45 else "")
        lines.append(f"• <b>#{rem.id}</b> (через {format_duration_human(left)}): {escape(preview)}")
        buttons.append(
            [
                InlineKeyboardButton(
                    text=f"❌ Скасувати #{rem.id}",
                    callback_data=f"cancel_rem:{rem.id}",
                )
            ]
        )

    await message.reply(
        "⏰ <b>Твої активні нагадування:</b>\n\n" + "\n".join(lines),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
    )


@router.callback_query(F.data.startswith("cancel_rem:"))
async def cb_cancel_reminder(callback: CallbackQuery, db: Database) -> None:
    if not callback.data:
        return
    raw_id = callback.data.split(":", maxsplit=1)[1]
    if not raw_id.isdigit():
        await callback.answer("Некоректний ID.", show_alert=True)
        return
    cancelled = await db.cancel_reminder(int(raw_id), callback.from_user.id)
    if cancelled:
        await callback.answer(f"Нагадування #{raw_id} скасовано.")
        if callback.message:
            await callback.message.answer(f"🗑️ Нагадування <b>#{raw_id}</b> скасовано.")
    else:
        await callback.answer("Це нагадування вже спрацювало або належить не тобі.", show_alert=True)


@router.message(Command("quote", "addquote", ignore_case=True))
async def cmd_quote(message: Message, db: Database) -> None:
    if message.from_user is None:
        return

    reply = message.reply_to_message
    if reply is None:
        await message.reply(
            "Щоб зберегти цитату, відповідай командою <code>/quote</code> прямо на повідомлення, яке хочеш закарбувати!"
        )
        return

    text = (reply.text or reply.caption or "").strip()
    if not text:
        await message.reply("У тому повідомленні немає тексту для цитати.")
        return

    author = reply.from_user
    author_id = author.id if author else None
    author_name = author.full_name if author else "Невідомий"
    author_username = author.username if author else None

    saved = await db.add_quote(
        chat_id=message.chat.id,
        author_id=author_id,
        author_name=author_name,
        author_username=author_username,
        text=text[:600],
        saved_by_id=message.from_user.id,
    )
    await message.reply(
        f"💬 Цитату <b>#{saved.id}</b> збережено у золотий фонд чату!\n\n"
        f"<blockquote>{escape(saved.text)}</blockquote>\n"
        f"— <i>{escape(saved.author_name)}</i>"
    )


@router.message(Command("quotes", ignore_case=True))
async def cmd_quotes(message: Message, command: CommandObject, db: Database) -> None:
    arg = (command.args or "").strip()
    if arg.lower() == "list":
        recent = await db.list_recent_quotes(message.chat.id, limit=10)
        if not recent:
            await message.reply("У цьому чаті ще немає збережених цитат. Додай першу: /quote у відповідь на повідомлення!")
            return
        lines = []
        for q in recent:
            short = q.text.replace("\n", " ")
            if len(short) > 65:
                short = short[:65] + "…"
            lines.append(f"<b>#{q.id}</b> — <i>{escape(q.author_name)}</i>: «{escape(short)}»")
        await message.reply("📚 <b>Останні цитати чату:</b>\n\n" + "\n".join(lines))
        return

    quote = await db.get_random_quote(message.chat.id, author_query=arg or None)
    if quote is None:
        if arg:
            await message.reply(f"Не знайшов цитат автора «<b>{escape(arg)}</b>».")
        else:
            await message.reply("У цьому чаті ще немає цитат. Відповідай /quote на смішне повідомлення!")
        return

    await message.reply(
        f"💬 <b>Цитата #{quote.id}</b>\n\n"
        f"<blockquote>{escape(quote.text)}</blockquote>\n"
        f"— <i>{escape(quote.author_name)}</i>"
    )


@router.message(Command("delquote", ignore_case=True))
async def cmd_delquote(
    message: Message, command: CommandObject, bot: Bot, db: Database
) -> None:
    if message.from_user is None:
        return
    raw_id = (command.args or "").strip().lstrip("#")
    if not raw_id.isdigit():
        await message.reply("Формат: <code>/delquote ID</code> (подивитися ID: <code>/quotes list</code>).")
        return

    is_admin = (
        await _is_group_admin(bot, message.chat.id, message.from_user.id)
        if message.chat.type in {ChatType.GROUP, ChatType.SUPERGROUP}
        else True
    )
    deleted = await db.delete_quote(
        message.chat.id, int(raw_id), message.from_user.id, is_admin=is_admin
    )
    if deleted:
        await message.reply(f"🗑️ Цитату <b>#{raw_id}</b> видалено.")
    else:
        await message.reply("Цитату не знайдено або видаляти її може лише той, хто зберіг, чи адмін.")


@router.message(Command("note", "notep", "notepad", "addnote", ignore_case=True))
async def cmd_note(message: Message, command: CommandObject, db: Database) -> None:
    if message.from_user is None:
        return

    text = (command.args or "").strip()
    if not text and message.reply_to_message:
        text = (message.reply_to_message.text or message.reply_to_message.caption or "").strip()

    if not text:
        await message.reply(
            "Формат: <code>/note текст нотатки</code> (або відповідай /note на повідомлення).\n"
            "Переглянути всі нотатки: /notes"
        )
        return

    note = await db.add_note(
        chat_id=message.chat.id,
        author_id=message.from_user.id,
        author_name=message.from_user.full_name,
        text=text[:600],
    )
    await message.reply(
        f"📝 Нотатку <b>#{note.id}</b> збережено!\n<blockquote>{escape(note.text)}</blockquote>"
    )


@router.message(Command("notes", ignore_case=True))
async def cmd_notes(message: Message, db: Database) -> None:
    notes = await db.list_notes(message.chat.id, limit=20)
    if not notes:
        await message.reply("Блокнот чату поки порожній. Додай першу нотатку: <code>/note текст</code>")
        return

    lines = [
        f"<b>#{n.id}</b> • {escape(n.text)} <i>({escape(n.author_name)})</i>"
        for n in notes
    ]
    await message.reply(
        "📝 <b>Нотатки чату:</b>\n\n"
        + "\n".join(lines)
        + "\n\n<i>Видалити: /delnote ID</i>"
    )


@router.message(Command("delnote", ignore_case=True))
async def cmd_delnote(
    message: Message, command: CommandObject, bot: Bot, db: Database
) -> None:
    if message.from_user is None:
        return
    raw_id = (command.args or "").strip().lstrip("#")
    if not raw_id.isdigit():
        await message.reply("Формат: <code>/delnote ID</code>")
        return

    is_admin = (
        await _is_group_admin(bot, message.chat.id, message.from_user.id)
        if message.chat.type in {ChatType.GROUP, ChatType.SUPERGROUP}
        else True
    )
    deleted = await db.delete_note(
        message.chat.id, int(raw_id), message.from_user.id, is_admin=is_admin
    )
    if deleted:
        await message.reply(f"🗑️ Нотатку <b>#{raw_id}</b> видалено.")
    else:
        await message.reply("Нотатку не знайдено або видаляти її може лише автор чи адмін.")


@router.message(Command("bday", "birthday", ignore_case=True))
async def cmd_bday(message: Message, command: CommandObject, db: Database) -> None:
    if message.from_user is None:
        return

    raw = (command.args or "").strip()
    m = BDAY_RE.match(raw)
    if not m:
        await message.reply(
            "Вкажи свій день народження у форматі <b>ДД.ММ</b>, наприклад:\n"
            "<code>/bday 14.05</code>\n\n"
            "<i>(Telegram не віддає дату народження ботам автоматично, тому записуємо один раз вручну — а далі я сам вітатиму щороку!)</i>"
        )
        return

    day, month = int(m.group(1)), int(m.group(2))
    try:
        # Validate calendar day (use leap year 2024 so 29.02 is valid)
        date(2024, month, day)
    except ValueError:
        await message.reply("Некоректна дата. Приклад: <code>/bday 14.05</code>")
        return

    await db.set_birthday(
        chat_id=message.chat.id,
        user_id=message.from_user.id,
        full_name=message.from_user.full_name,
        username=message.from_user.username,
        day=day,
        month=month,
    )
    await message.reply(
        f"🎂 Записав день народження {format_user_link(message.from_user.id, message.from_user.full_name, message.from_user.username)}: "
        f"<b>{day:02d}.{month:02d}</b>!"
    )


def _days_until_bday(day: int, month: int, today: date) -> int:
    try:
        nxt = date(today.year, month, day)
    except ValueError:
        nxt = date(today.year, 2, 28)
    if nxt < today:
        try:
            nxt = date(today.year + 1, month, day)
        except ValueError:
            nxt = date(today.year + 1, 2, 28)
    return (nxt - today).days


@router.message(Command("bdays", "birthdays", ignore_case=True))
async def cmd_bdays(message: Message, db: Database) -> None:
    bdays = await db.list_birthdays(message.chat.id)
    if not bdays:
        await message.reply(
            "У цьому чаті ще ніхто не записав день народження.\n"
            "Додай свій: <code>/bday ДД.ММ</code>"
        )
        return

    today = datetime.now().date()
    ranked = sorted(bdays, key=lambda b: _days_until_bday(b.day, b.month, today))
    lines: list[str] = []
    for b in ranked:
        days_left = _days_until_bday(b.day, b.month, today)
        when = "🎉 <b>СЬОГОДНІ!</b>" if days_left == 0 else f"через {days_left} дн."
        lines.append(
            f"• <b>{b.day:02d}.{b.month:02d}</b> — {escape(b.full_name)} <i>({when})</i>"
        )
    await message.reply("🎂 <b>Дні народження в цьому чаті:</b>\n\n" + "\n".join(lines))


@router.message(Command("roast", ignore_case=True))
async def cmd_everyday_roast_toggle(
    message: Message, bot: Bot, db: Database
) -> None:
    if message.from_user is None:
        return
    if message.chat.type not in {ChatType.GROUP, ChatType.SUPERGROUP}:
        await message.reply("Команда /roast працює лише у груповому чаті.")
        return

    if not await _is_group_admin(bot, message.chat.id, message.from_user.id):
        await message.reply("Вмикати або вимикати підколи може лише адмін групи.")
        return

    new_state = not (await db.is_roast_enabled(message.chat.id))
    await db.set_roast_enabled(message.chat.id, new_state)
    if new_state:
        await message.reply("🔥 Підколи за помилки, мати та CAPS <b>УВІМКНЕНО</b>!")
    else:
        await message.reply("🤫 Підколи <b>ВИМКНЕНО</b>.")


@router.message(Command(*DISABLED_SANTA_COMMANDS, ignore_case=True))
async def cmd_disabled_in_everyday(message: Message) -> None:
    await message.reply(
        "⚙️ Ця команда недоступна в поточному режимі (<b>Чат-Бот</b>).\n"
        "Подивитися доступні команди: /help"
    )
