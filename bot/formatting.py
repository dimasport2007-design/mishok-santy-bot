from __future__ import annotations

from html import escape

from bot.database import Game, Participant
from bot.matching import MIN_PARTICIPANTS


def format_user_link(user_id: int, full_name: str, username: str | None) -> str:
    safe_name = escape(full_name or "Учасник")
    link = f'<a href="tg://user?id={user_id}">{safe_name}</a>'
    if username:
        link += f" (@{escape(username)})"
    return link


def format_participant(participant: Participant) -> str:
    return format_user_link(
        participant.user_id,
        participant.full_name,
        participant.username,
    )


def format_group_game_card(game: Game, participants: list[Participant]) -> str:
    title = escape(game.title)

    if game.status == "cancelled":
        return (
            f"❌ <b>Таємний Санта: {title}</b>\n\n"
            "Гру скасовано. Створити нову гру можна командою /newgame."
        )

    if game.status == "drawn":
        return (
            f"🎄 <b>Таємний Санта: {title}</b>\n\n"
            f"✅ Жеребкування проведено! Учасників: <b>{len(participants)}</b>.\n"
            "Кожен учасник отримав ім'я свого підопічного в особистих повідомленнях.\n\n"
            "💬 Щоб переглянути підопічного або написати йому анонімно, відкрийте бота в особистих і натисніть /my."
        )

    if participants:
        lines = [
            f"{idx}. {format_participant(p)}"
            for idx, p in enumerate(participants, start=1)
        ]
        participants_block = "\n".join(lines)
    else:
        participants_block = "<i>Поки що ніхто не приєднався.</i>"

    return (
        f"🎅 <b>Таємний Санта: {title}</b>\n\n"
        "Записуйтеся на гру! Якщо ви ще не запускали бота в особистих, "
        "натисніть <b>«Активувати бота і приєднатись»</b>. Якщо вже запускали — "
        "достатньо натиснути <b>«Взяти участь»</b>.\n\n"
        f"👥 <b>Учасники ({len(participants)}):</b>\n"
        f"{participants_block}\n\n"
        f"<i>Мінімум для жеребкування: {MIN_PARTICIPANTS} учасники.</i>"
    )


def format_target_dm(game: Game, receiver: Participant) -> str:
    if receiver.wishlist:
        wishlist_block = (
            f"\n\n📝 <b>Вішліст вашого підопічного:</b>\n"
            f"<blockquote>{escape(receiver.wishlist)}</blockquote>"
        )
    else:
        wishlist_block = (
            "\n\n<i>📝 Підопічний ще не заповнив вішліст — якщо він додасть його пізніше, "
            "я одразу надішлю його вам сюди!</i>"
        )

    return (
        "🎄 <b>Жеребкування Таємного Санти завершено!</b>\n\n"
        f"👥 Група: <b>{escape(game.chat_title)}</b>\n"
        f"🏷 Гра: <b>{escape(game.title)}</b>\n\n"
        f"🎁 Ви — Таємний Санта для: {format_participant(receiver)}"
        f"{wishlist_block}\n\n"
        "Ви також можете анонімно поставити запитання своєму підопічному — "
        "він не дізнається, хто ви."
    )


def format_wishlist_updated_for_santa(game: Game, receiver: Participant) -> str:
    if receiver.wishlist:
        body = (
            f"📝 <b>Оновлений вішліст:</b>\n"
            f"<blockquote>{escape(receiver.wishlist)}</blockquote>"
        )
    else:
        body = "<i>Підопічний очистив свій вішліст.</i>"

    return (
        f"🔔 <b>Ваш підопічний {format_participant(receiver)} оновив вішліст!</b>\n"
        f"<i>Група «{escape(game.chat_title)}» • {escape(game.title)}</i>\n\n"
        f"{body}"
    )


def format_santa_question_for_target(game: Game, body: str | None) -> str:
    header = (
        "🎅 <b>Анонімне повідомлення від вашого Таємного Санти</b>\n"
        f"<i>Група «{escape(game.chat_title)}» • {escape(game.title)}</i>"
    )
    if body:
        return f"{header}\n\n{escape(body)}"
    return header


def format_target_reply_for_santa(
    game: Game, receiver: Participant, body: str | None
) -> str:
    header = (
        f"💌 <b>Повідомлення від вашого підопічного — {format_participant(receiver)}</b>\n"
        f"<i>Група «{escape(game.chat_title)}» • {escape(game.title)}</i>"
    )
    if body:
        return f"{header}\n\n{escape(body)}"
    return header
