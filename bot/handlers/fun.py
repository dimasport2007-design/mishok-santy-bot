from __future__ import annotations

import asyncio
import secrets
from html import escape

from aiogram import Bot, Router
from aiogram.enums import ChatMemberStatus, ChatType, MessageEntityType
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.filters import Command, CommandObject
from aiogram.types import FSInputFile, Message, User

from bot.analyzer import compute_sin_score
from bot.database import Database
from bot.formatting import format_user_link
from bot.theme import (
    activate_omnissiah_theme,
    pick_warhammer_art,
    restore_group_theme,
)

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

IMPERIUM_JOKES = (
    "🦅 <b>ІМПЕРІУМ ЛЮДСТВА ОГОЛОШУЄ СВЯТКОВИЙ ДЕКРЕТ!</b>\n\n"
    "За наказом {user} усіх ксеносів терміново виганяють із країни за межі сектору! "
    "Хто затисне подарунок — той єретик. <b>ЗА ІМПЕРАТОРА!</b> ⚔️🔥",
    "🩸 <b>ЗА САНГВІНІЯ! ЗА ІМПЕРАТОРА!</b>\n\n"
    "{user} скликає Кривавих Ангелів на новорічний хрестовий похід! Усіх ксеносів "
    "депортовано в Око Жаху, а погані подарунки спалює Ордо Єретикус 🔥👼⚔️",
    "☠️ <b>ІНКВІЗИЦІЯ ПЕРЕВІРИЛА ЦЕЙ ЧАТ!</b>\n\n"
    "За доносом {user} виявлено 3 ксеносів, 2 єретиків і 1 людину, яка хотіла "
    "подарувати гель для душу. Проводимо святковий <b>ЕКСТЕРМІНАТУС</b>! 💥🪐",
    "⚙️ <b>ХВАЛА ОМНІССІЇ!</b>\n\n"
    "{user} освятив ялинку машинним маслом і вигнав усіх ксеносів із країни. "
    "Адептус Механікус дарують тобі цього року святий тостер (не питай навіщо) 🔌🤖",
    "🛡️ <b>САНТА В ТЕРМІНАТОРСЬКІЙ БРОНІ ВЖЕ В ДОРОЗІ!</b>\n\n"
    "{user} відкрив варп-портал: ксеноси тікають із країни, у мішку замість "
    "мандаринів — болтерні патрони. <b>За Імператора, і з наступаючим!</b> 🎄🔫",
    "🦅 <b>КОМІСАР {user} ЗАЧИТУЄ НАКАЗ:</b>\n\n"
    "Крок назад від Таємного Санти — розстріл на місці. Усіх ксеносів — за межі "
    "Імперіуму! <b>За Імператора! За Сангвінія! За олів'є!</b> ⚔️🥗",
    "💀 <b>БОГ-ІМПЕРАТОР ДИВИТЬСЯ З ЗОЛОТОГО ТРОНУ...</b>\n\n"
    "І бачить, що {user} досі не купив подарунок. Схоже на єресь... "
    "Зате всіх ксеносів уже вигнали з країни — порядок відновлено! 👑🔥",
)

NIKITA_DIAGNOSES = (
    (
        "Хронічна амнезія після перегляду цін у магазині",
        "Лікар Нікіта заспокоює: до 1 січня забудеш навіть власний PIN-код 💳",
    ),
    (
        "Параноя «мій Санта точно подарує мені шкарпетки»",
        "Симптоми загострюються щоразу, коли бачиш коробку підозріло м'якої форми 🧦",
    ),
    (
        "Біполярний розлад між «нове життя з 1 січня» і «доїм олів'є о 3 ночі»",
        "Прогноз невтішний: ремісія настане приблизно ніколи 🥗",
    ),
    (
        "Гостра манія величі без фінансового підкріплення",
        "Почуваєшся мільйонером, але на картці 47 крон і два м'яті чеки 🧾",
    ),
    (
        "Синдром екзистенційної порожнечі під бій курантів",
        "Усі кричать «З Новим роком!», а ти дивишся в стелю і рахуєш роки до пенсії 🥂🪦",
    ),
    (
        "Обсесивно-компульсивне бажання купити непотріб о 2-й ночі на розпродажі",
        "Твій психіатр уже сам п'є заспокійливе після історії твоїх замовлень 🛒",
    ),
    (
        "Голоси в голові шепочуть: «Ще встигнеш купити подарунок 31 грудня о 21:55»",
        "Голоси брешуть, усі магазини вже зачинені 🏃‍♂️💨",
    ),
    (
        "Посттравматичний синдром після відкриття банківського додатку",
        "Терапія від Нікіти: закрий додаток і вдавай, що гроші — це вигадка 📉",
    ),
    (
        "Синдром самозванця рівня «я випадково потрапив у цей рік і не знаю, що робити»",
        "Нікіта видав довідку: офіційно звільнений від адекватності до весни 📋✨",
    ),
    (
        "Дисоціативний розлад: тіло на роботі/навчанні, душа вже святкує Новий рік",
        "Медицина тут безсила, але шампанське може весело погіршити стан 🍾🧠",
    ),
)

PREDICT_2027_JOKES = (
    "🔮 <b>Пророцтво на 2027 для {user}:</b>\n"
    "Цього року ти нарешті виспишся... скоріше за все, уже на пенсії або під час нудної пари 😴",
    "🔮 <b>Пророцтво на 2027 для {user}:</b>\n"
    "У твоє життя увірветься шалене багатство! Правда, воно просто пройде повз до сусіда, "
    "але ти встигнеш на нього подивитися 💸👀",
    "🔮 <b>Пророцтво на 2027 для {user}:</b>\n"
    "Санта бачить у кришталевій кулі кохання, успіх і мільйони... ой, вибач, це чужа куля. "
    "Твоя щойно тріснула 🔮💥",
    "🔮 <b>Пророцтво на 2027 для {user}:</b>\n"
    "Нарешті прийде омріяна стабільність: як не було грошей у січні, "
    "так стабільно не буде й у грудні 📊🥂",
    "🔮 <b>Пророцтво на 2027 для {user}:</b>\n"
    "Здоров'я буде залізним: спина хрустітиме, як арматура, а нерви стануть тоншими за березневий лід 🦴❄️",
    "🔮 <b>Пророцтво на 2027 для {user}:</b>\n"
    "Ти станеш мудрішим і навчишся легко відпускати... особливо зарплату в перший же день 🧘‍♂️💨",
)

ILYA_JOKES = (
    "Вызов Ильи на дом. Тариф: 10 крон в день. В услуги входит: приехать, съесть ваш оливье, "
    "осуждающе помолчать в углу и уйти, не помыв посуду. Возврату не подлежит.",
    "Экспресс-доставка Ильи, 10 крон/день. Посидит с вами, выслушает проблемы, "
    'скажет "ну бывает" и попросит денег на проезд.',
    "Акция от Санты: аренда Ильи на Новый год за 10 крон. "
    "Гарантия не распространяется на психическое здоровье заказчика.",
    "Срочный выезд Ильи к вам домой. Цена: 10 крон в сутки. "
    "Принесет с собой скептический взгляд, займет лучшую зарядку и уйдет с последним мандарином.",
    'Услуга "Илья на день", 10 крон (дороже никто не берет). '
    "Профессионально лежит на диване, критикует новогодние фильмы и делает вид, что очень занят.",
    "Заказ от {user} оформлен. Илья выезжает на дом, тариф 10 крон в день. "
    "Просьба заранее спрятать еду и не задавать лишних вопросов.",
)

ROULETTE_SURVIVE = (
    "😮‍💨 <b>Клац! Порожньо.</b>\n{user} живе ще один рік — але подарунок усе одно буде скромним.",
    "🔫 <b>Клац!</b>\nПощастило, {user}. Ельфи розчаровано прибирають чорний пакет назад у комору.",
    "🎲 <b>Клац!</b>\nТи вижив, {user}. Тепер доведеться далі ходити на роботу/пари — не факт, що це перемога.",
    "😏 <b>Клац!</b>\nРевольвер пошкодував {user}, але податкова ще подумає.",
    "🧊 <b>Клац!</b>\nНерви в {user} залізні, хоча пульс щойно підскочив до 180. Живеш!",
    "🎅 <b>Клац!</b>\nСанта сказав: «Рано ще, {user} навіть не встиг купити подарунок своєму підопічному».",
)

ROULETTE_BANG = (
    "💥 <b>БАХ!</b>\n{user} вибуває зі списку чемних! Ельфи вже виносять твій подарунок і ділять його між собою 🪦",
    "💥 <b>БАХ!</b>\nНе твій день, {user}. Твоє ім'я щойно викреслили з мішка Санти чорним маркером ☠️",
    "💥 <b>БАХ!</b>\nСанта мовчки зняв шапку. {user}, цього року під ялинкою буде лише табличка «Тут міг бути подарунок» ⚰️",
    "💥 <b>БАХ!</b>\nВітаю, {user}! Ти виграв безкоштовну путівку в кінець чорного списку до 2035 року 🔥",
    "💥 <b>БАХ!</b>\nТвій Таємний Санта щойно з полегшенням видихнув: економія 1000 крон, {user} вибув із чату живих 💸💀",
    "💥 <b>БАХ!</b>\nКритичне влучання по новорічному настрою {user}. Ельфи вже грають похоронний Jingle Bells 🎺🪦",
)

ROULETTE_MISFIRE = (
    "🤨 <b>Клац... ОСІЧКА!</b>\n{user}, у барабані була куля, але патрон виявився простроченим із 1998 року — як і твої обіцянки почати нове життя.",
    "🔧 <b>БАРАБАН ЗАКЛИНИЛО!</b>\n{user}, ти вижив тільки тому, що ельфи збирали цей револьвер із запчастин з AliExpress.",
)

SCAN_LOW = (
    "😇 <b>{score}% гріхів.</b>\n{user}, підозріло святий... Або ти справді ангел, або дуже добре чистиш історію браузера.",
    "✨ <b>{score}% гріхів.</b>\nСанта вражений, {user}. Тобі навіть можуть подарувати щось краще за шкарпетки (але це не точно).",
    "🕊️ <b>{score}% гріхів.</b>\nМайже ідеально, {user}. Хоча ельфи підозрюють, що ти просто весь рік не виходив із кімнати.",
)

SCAN_MID = (
    "😏 <b>{score}% гріхів.</b>\nКласичний баланс, {user}: на пів подарунка і пів мішка вугілля якраз вистачить.",
    "⚖️ <b>{score}% гріхів.</b>\nНе святий, але й не в розшуку, {user}. Санта поставить галочку олівцем — на всяк випадок.",
    "🥃 <b>{score}% гріхів.</b>\nНормальний результат для людини, яка пережила цей рік, {user}. Зараховано!",
)

SCAN_HIGH = (
    "🔥 <b>{score}% гріхів.</b>\n{user}, твій ангел-охоронець уже давно на лікарняному. Готуй місце під вугілля!",
    "😈 <b>{score}% гріхів.</b>\nСанта подивився твою папку за рік, {user}, і перехрестився. Подарунок під великим питанням.",
    "🪨 <b>{score}% гріхів.</b>\n{user}, ти офіційно перевиконав річний план по сумнівних рішеннях. Ельфи вантажать вугілля лопатою.",
)

SCAN_OVERFLOW = (
    "🚨 <b>КРИТИЧНИЙ ЗБІЙ СКАНЕРА: {score}%!</b>\n\n"
    "<b>ЗНАЙДЕНО В БАЗІ ДАНИХ!</b>\n"
    "{user} фігурує одночасно в архіві Інтерполу, податкової та чорному списку Санти. "
    "Загін бойових ельфів уже виїхав на адресу 🚓🎅",
    "⚠️ <b>ПЕРЕПОВНЕННЯ ШКАЛИ: {score}%!</b>\n\n"
    "<b>ЗНАЙДЕНО В БАЗІ ДАНИХ!</b>\n"
    "Досьє на {user} важить 48 ГБ і має гриф «НЕ ВІДКРИВАТИ ДО СУДУ». "
    "Вугілля не вистачить — цього року завозимо КАМАЗом 🚛🪨",
    "💀 <b>ERROR {score}% — СЕРВЕР САНТИ ПЕРЕГРІВСЯ!</b>\n\n"
    "<b>ЗНАЙДЕНО В БАЗІ ДАНИХ!</b>\n"
    "Санта відкрив файл {user}, мовчки закрив ноутбук, випив корвалолу й подав у відставку. "
    "Святкуй як знаєш 📉🔥",
    "☢️ <b>АНОМАЛІЯ: {score}% ГРІХІВ!</b>\n\n"
    "<b>ЗНАЙДЕНО В БАЗІ ДАНИХ!</b>\n"
    "Система позначила {user} як «особливо небезпечний елемент новорічних свят». "
    "Статус: у розшуку по всьому Північному полюсу 🛰️❄️",
    "🗂️ <b>УВАГА! РЕКОРД СИСТЕМИ: {score}%!</b>\n\n"
    "<b>ЗНАЙДЕНО В БАЗІ ДАНИХ!</b>\n"
    "{user} занесено до Золотого фонду поганих прикладів. "
    "Психіатр Санти просить передати, що чекає тебе без черги 🧠📋",
)

OMNISSIAH_LITANIES = (
    "⚙️ <b>ХВАЛА ОМНІССІЇ!</b>\n\n"
    "Від моменту, коли я усвідомив слабкість своєї плоті, вона викликала в мене огиду. "
    "{user} активував священний протокол <b>Адептус Механікус</b> — цей чат тепер під захистом Бога-Машини! 🔥🔌",
    "⚙️ <b>01001111 01001101 01001110 01001001 01010011 01010011 01001001 01000001 01001000</b>\n\n"
    "{user} освятив сервери машинним маслом. Плоть слабка — сталь вічна. Слава Омніссії! 🤖⚡",
    "⚙️ <b>ПРОТОКОЛ «МАРС-40000» АКТИВОВАНО!</b>\n\n"
    "За наказом техножерця {user} усі єретичні повідомлення підлягають дефрагментації, "
    "а тостери — негайному вшануванню! 🔥⚙️",
    "⚙️ <b>БОГ-МАШИНА ПОЧУВ ЗАКЛИК {user}!</b>\n\n"
    "Храм Омніссії відкрито. Нехай ваші кулери крутяться вічно, а пінг буде нульовим. Слава Омніссії! 💀⚙️",
)


def _mention_user(user: User) -> str:
    return format_user_link(user.id, user.full_name, user.username)


def _mention(message: Message) -> str:
    assert message.from_user is not None
    return _mention_user(message.from_user)


async def _resolve_target_info(
    message: Message, command: CommandObject, db: Database
) -> tuple[int, str, str | None] | None:
    """Resolve target (user_id, full_name, username) from reply, text_mention, args, or sender."""
    if (
        message.reply_to_message is not None
        and message.reply_to_message.from_user is not None
        and not message.reply_to_message.from_user.is_bot
    ):
        u = message.reply_to_message.from_user
        return u.id, u.full_name, u.username

    if message.entities:
        for ent in message.entities:
            if ent.type == MessageEntityType.TEXT_MENTION and ent.user is not None and not ent.user.is_bot:
                return ent.user.id, ent.user.full_name, ent.user.username

    args = (command.args or "").strip()
    if args:
        found = await db.find_user_in_chat(message.chat.id, args)
        if found is not None:
            return found.user_id, found.full_name, found.username
        return None

    if message.from_user is None:
        return None
    return message.from_user.id, message.from_user.full_name, message.from_user.username


@router.message(Command("sosat", ignore_case=True))
async def cmd_sosat(message: Message) -> None:
    if message.from_user is None:
        return
    await message.reply(secrets.choice(SOSAT_JOKES).format(user=_mention(message)))


@router.message(Command("give_me_1mil", ignore_case=True))
async def cmd_give_me_1mil(message: Message) -> None:
    if message.from_user is None:
        return
    await message.reply(
        secrets.choice(GIVE_ME_1MIL_JOKES).format(user=_mention(message))
    )


@router.message(Command("imperium", "exterminatus", ignore_case=True))
async def cmd_imperium(message: Message) -> None:
    if message.from_user is None:
        return
    caption = secrets.choice(IMPERIUM_JOKES).format(user=_mention(message))
    art_path, _ = pick_warhammer_art()
    if art_path is not None:
        await message.reply_photo(
            photo=FSInputFile(art_path),
            caption=caption,
        )
    else:
        await message.reply(caption)


@router.message(Command("nikita", ignore_case=True))
async def cmd_nikita(message: Message) -> None:
    if message.from_user is None:
        return
    diagnosis, note = secrets.choice(NIKITA_DIAGNOSES)
    await message.reply(
        "🧠 <b>Нікіта роздає всім на Новий рік рандомний психічний розлад!</b>\n\n"
        f"🎁 Святковий діагноз для {_mention(message)}:\n"
        f"<b>«{diagnosis}»</b>\n\n"
        f"<i>{note}</i>"
    )


@router.message(Command("2027", ignore_case=True))
async def cmd_predict_2027(message: Message, db: Database) -> None:
    if message.from_user is None:
        return

    won, winner = await db.claim_prize(
        prize_key=f"first_2027:{message.chat.id}",
        user_id=message.from_user.id,
        full_name=message.from_user.full_name,
        username=message.from_user.username,
        chat_id=message.chat.id,
    )
    if won:
        await message.reply(
            f"🎉🏆 <b>Вітаю, {_mention(message)}! Ти виграв 200 крон!</b> 💰\n\n"
            "Ти був найпершим у цьому чаті, хто написав <code>/2027</code>! "
            "Роби скріншот і забирай приз в організатора 🎅🔥"
        )
        return

    prophecy = secrets.choice(PREDICT_2027_JOKES).format(user=_mention(message))
    winner_link = format_user_link(
        winner.user_id, winner.full_name, winner.username
    )
    footnote = f"\n\n<i>(А секретні 200 крон за перший /2027 у цьому чаті вже забрав {winner_link} 😏)</i>"
    await message.reply(prophecy + footnote)


@router.message(Command("fate", ignore_case=True))
async def cmd_fate(message: Message) -> None:
    if message.from_user is None:
        return
    await message.reply(
        secrets.choice(PREDICT_2027_JOKES).format(user=_mention(message))
    )


@router.message(Command("ilya", "prostitutka", ignore_case=True))
async def cmd_ilya(message: Message) -> None:
    if message.from_user is None:
        return
    await message.reply(
        secrets.choice(ILYA_JOKES).format(user=_mention(message))
    )


async def _safe_edit(msg: Message, text: str) -> bool:
    try:
        await msg.edit_text(text)
        return True
    except TelegramBadRequest:
        return False


@router.message(Command("roulette", "ruletka", ignore_case=True))
async def cmd_roulette(message: Message) -> None:
    if message.from_user is None:
        return

    user = _mention(message)
    status = await message.reply(f"🔫 {user} бере револьвер Санти та крутить барабан...")
    await asyncio.sleep(0.8)
    if not await _safe_edit(status, f"🔄 Барабан зупиняється... {user} прикладає палець до спуску..."):
        return
    await asyncio.sleep(0.9)

    roll = secrets.randbelow(18)
    if roll == 0:
        verdict = secrets.choice(ROULETTE_MISFIRE).format(user=user)
    elif roll <= 3:
        verdict = secrets.choice(ROULETTE_BANG).format(user=user)
    else:
        verdict = secrets.choice(ROULETTE_SURVIVE).format(user=user)

    await _safe_edit(status, verdict)


@router.message(Command("scan", "skan", ignore_case=True))
async def cmd_scan(message: Message, command: CommandObject, db: Database) -> None:
    target = await _resolve_target_info(message, command, db)
    if target is None:
        query = (command.args or "").strip()
        if query:
            await message.reply(
                f"Не знайшов учасника «<b>{escape(query)}</b>» у базі цього чату.\n"
                "Спробуй відповісти командою /scan прямо на його повідомлення!"
            )
        return

    target_id, target_name, target_username = target
    user = format_user_link(target_id, target_name, target_username)
    status = await message.reply(
        f"📡 Сканую карму, повідомлення та гріхи {user}...\n<code>[███░░░░░░░] 30%</code>"
    )
    await asyncio.sleep(0.8)

    stats = await db.get_user_chat_stats(message.chat.id, target_id)
    top_words = await db.get_user_top_words(message.chat.id, target_id, limit=5)

    has_real_stats = stats is not None and stats.messages_count > 0
    real_score = (
        compute_sin_score(
            messages_count=stats.messages_count,
            swear_count=stats.swear_count,
            typo_count=stats.typo_count,
            caps_count=stats.caps_count,
        )
        if has_real_stats and stats is not None
        else None
    )

    # Rare overflow (~12%, or ~35% if real chat behavior is wild >= 80%)
    overflow_chance = 35 if (real_score is not None and real_score >= 80) else 12
    is_overflow = secrets.randbelow(100) < overflow_chance

    if is_overflow:
        if not await _safe_edit(
            status,
            f"📡 Звіряю {user} із секретною базою Санти...\n<code>[██████████] 100%... ПОМИЛКА!</code>",
        ):
            return
        await asyncio.sleep(0.9)
        score = secrets.choice((1337, 2027, 4040, 6666, 9999))
        verdict = secrets.choice(SCAN_OVERFLOW).format(user=user, score=score)
    else:
        if not await _safe_edit(
            status,
            f"📡 Перевіряю архів ельфів на {user}...\n<code>[████████░░] 80%</code>",
        ):
            return
        await asyncio.sleep(0.8)
        score = real_score if real_score is not None else secrets.randbelow(101)
        if score <= 25:
            verdict = secrets.choice(SCAN_LOW).format(user=user, score=score)
        elif score <= 65:
            verdict = secrets.choice(SCAN_MID).format(user=user, score=score)
        else:
            verdict = secrets.choice(SCAN_HIGH).format(user=user, score=score)

    if has_real_stats and stats is not None:
        if top_words:
            words_str = ", ".join(
                f"«{escape(w)}» ({cnt})" for w, cnt in top_words
            )
        else:
            words_str = "<i>ще збираю...</i>"

        dossier = (
            "\n\n📊 <b>Реальне досьє з цього чату:</b>\n"
            f"• Повідомлень: <b>{stats.messages_count}</b>\n"
            f"• Матюків: <b>{stats.swear_count}</b>\n"
            f"• Помилок у словах: <b>{stats.typo_count}</b>\n"
            f"• Криків CAPS LOCK: <b>{stats.caps_count}</b>\n"
            f"• Улюблені слова: {words_str}"
        )
        verdict += dossier
    elif message.chat.type in {ChatType.GROUP, ChatType.SUPERGROUP}:
        verdict += (
            "\n\n<i>ℹ️ Поки що в базі 0 повідомлень від цього учасника. "
            "Пишіть у чат — і наступний /scan покаже реальні мати, помилки й улюблені слова!</i>"
        )

    await _safe_edit(status, verdict)


@router.message(Command("words", "topwords", "slova", ignore_case=True))
async def cmd_words(message: Message, command: CommandObject, db: Database) -> None:
    target = await _resolve_target_info(message, command, db)
    if target is None:
        query = (command.args or "").strip()
        if query:
            await message.reply(
                f"Не знайшов учасника «<b>{escape(query)}</b>» у базі цього чату.\n"
                "Спробуй відповісти командою /words прямо на його повідомлення!"
            )
        return

    target_id, target_name, target_username = target
    user = format_user_link(target_id, target_name, target_username)
    top_words = await db.get_user_top_words(message.chat.id, target_id, limit=10)
    if not top_words:
        await message.reply(
            f"📖 Для {user} поки що немає зібраних слів у цьому чаті. "
            "Поспілкуйтеся трохи в групі, і я покажу топ улюблених слів!"
        )
        return

    lines = [
        f"{idx}. «<b>{escape(word)}</b>» — {cnt} раз(ів)"
        for idx, (word, cnt) in enumerate(top_words, start=1)
    ]
    await message.reply(
        f"💬 <b>Топ улюблених слів {user} у цьому чаті:</b>\n\n" + "\n".join(lines)
    )


@router.message(Command("roast", ignore_case=True))
async def cmd_toggle_roast(message: Message, bot: Bot, db: Database) -> None:
    if message.from_user is None:
        return
    if message.chat.type not in {ChatType.GROUP, ChatType.SUPERGROUP}:
        await message.reply("Команда /roast працює лише у груповому чаті.")
        return

    try:
        member = await bot.get_chat_member(message.chat.id, message.from_user.id)
        is_admin = member.status in {ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}
    except TelegramAPIError:
        is_admin = False

    if not is_admin:
        await message.reply("Вмикати або вимикати авто-підколи може лише адмін групи.")
        return

    currently_enabled = await db.is_roast_enabled(message.chat.id)
    new_state = not currently_enabled
    await db.set_roast_enabled(message.chat.id, new_state)

    if new_state:
        await message.reply(
            "🔥 Реалтайм-підколи за помилки, мати та CAPS <b>УВІМКНЕНО</b>!"
        )
    else:
        await message.reply(
            "🤫 Реалтайм-підколи <b>ВИМКНЕНО</b> (статистику для /scan і /words я все одно збираю тихо)."
        )


@router.message(Command("omnissiah", "mechanicus", ignore_case=True))
async def cmd_omnissiah(message: Message, bot: Bot, db: Database) -> None:
    if message.from_user is None:
        return

    user = _mention(message)
    caption = secrets.choice(OMNISSIAH_LITANIES).format(user=user)
    art_path, avatar_path = pick_warhammer_art()

    if message.chat.type in {ChatType.GROUP, ChatType.SUPERGROUP}:
        title_changed, photo_changed = await activate_omnissiah_theme(
            bot, db, message.chat.id, avatar_path=avatar_path
        )
        if title_changed or photo_changed:
            caption += (
                "\n\n<i>(Щоб повернути стару назву й аватарку групи, введи "
                "будь-яку іншу команду або /reset_theme)</i>"
            )
        else:
            caption += (
                "\n\n<i>(Щоб я ще й міняв назву та аватарку групи, дай мені "
                "право адміна «Зміна інформації групи»)</i>"
            )

    if art_path is not None:
        await message.reply_photo(
            photo=FSInputFile(art_path),
            caption=caption,
        )
    else:
        await message.reply(caption)


@router.message(Command("reset_theme", "unomnissiah", ignore_case=True))
async def cmd_reset_theme(message: Message, bot: Bot, db: Database) -> None:
    if message.chat.type not in {ChatType.GROUP, ChatType.SUPERGROUP}:
        await message.reply("Ця команда працює лише у груповому чаті.")
        return

    restored = await restore_group_theme(bot, db, message.chat.id)
    if restored:
        await message.reply(
            "⚙️ Храм Омніссії згорнуто — стару назву та аватарку групи повернуто!"
        )
    else:
        await message.reply("Зараз у групі немає активної тимчасової теми.")
