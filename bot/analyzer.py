from __future__ import annotations

import re
from dataclasses import dataclass

WORD_RE = re.compile(r"[A-Za-zА-Яа-яЁёІіЇїЄєҐґ']+")
CYRILLIC_RE = re.compile(r"[А-Яа-яЁёІіЇїЄєҐґ]")
LATIN_RE = re.compile(r"[A-Za-z]")
# 3+ identical consonants in a row (avoids flagging elongated laughs/vowels like "ааааа", "хахаха")
REPEATED_CONSONANT_RE = re.compile(
    r"([бвгґджзклмнпрстфхцчшщbcdfghjklmnpqrstvwxz])\1{2,}",
    re.IGNORECASE,
)

# Common unmistakable typos/mistakes across Ukrainian, Russian, and English -> correction
COMMON_TYPOS: dict[str, str] = {
    # Ukrainian
    "нажаль": "на жаль",
    "будьласка": "будь ласка",
    "впринципі": "в принципі",
    "прийдеться": "доведеться",
    "ізвиняюсь": "вибач",
    "вибачаюсь": "вибачте",
    "спасіба": "дякую / спасибо",
    "пажалуста": "будь ласка / пожалуйста",
    "пожалуста": "пожалуйста",
    "канєшно": "звісно / конечно",
    "канешно": "конечно",
    "вабще": "вообще",
    "вобще": "вообще",
    "вообщем": "в общем",
    "вобщем": "в общем",
    "впринципе": "в принципе",
    "извени": "извини",
    "извените": "извините",
    "извеняюсь": "извиняюсь",
    "зделать": "сделать",
    "зделал": "сделал",
    "зделала": "сделала",
    "зделаю": "сделаю",
    "сдесь": "здесь",
    "лутше": "лучше",
    "лудше": "лучше",
    "придти": "прийти",
    "девченки": "девчонки",
    "симпотичный": "симпатичный",
    "симпотичная": "симпатичная",
    "учавствовать": "участвовать",
    "учавствую": "участвую",
    "будующее": "будущее",
    "пробывать": "пробовать",
    "пробывал": "пробовал",
    "координально": "кардинально",
    "черезчур": "чересчур",
    "ничево": "ничего",
    "сичас": "сейчас",
    "ихний": "их",
    "ихняя": "их",
    "ихнее": "их",
    "евоный": "его",
    "ложить": "класть",
    "ложит": "кладёт",
    "поехалии": "поехали",
    "превет": "привет",
    "превіт": "привіт",
    "пака": "пока",
    "харашо": "хорошо",
    "харошо": "хорошо",
    "нормална": "нормально",
    "правельно": "правильно",
    "правилно": "правильно",
    "человекк": "человек",
    "памагите": "помогите",
    "помагите": "помогите",
    "завтро": "завтра",
    "севодня": "сегодня",
    "сигодня": "сегодня",
    "потомушто": "потому что",
    "патамушта": "потому что",
    "кстате": "кстати",
    "вообше": "вообще",
    "кароче": "короче",
    "кароч": "короче",
    # English
    "definately": "definitely",
    "definetly": "definitely",
    "definitly": "definitely",
    "recieve": "receive",
    "seperate": "separate",
    "untill": "until",
    "tommorow": "tomorrow",
    "tomorow": "tomorrow",
    "becuase": "because",
    "becouse": "because",
    "wich": "which",
    "thier": "their",
    "wierd": "weird",
    "freind": "friend",
    "goverment": "government",
    "occured": "occurred",
    "adress": "address",
    "beleive": "believe",
    "alot": "a lot",
    "truely": "truly",
    "bussiness": "business",
    "langauge": "language",
    "grammer": "grammar",
    "teh": "the",
    "realy": "really",
    "helllo": "hello",
}

# Profanity patterns across Ukrainian, Russian, and English
SWEAR_PATTERNS = (
    re.compile(
        r"\b("
        r"бля\w*|сук[аиуеой]\w*|сучк\w*|ху[йяеёюи]\w*|наху\w*|поху\w*|оху[еє]\w*|аху[еє]\w*|"
        r"пизд\w*|пізд\w*|пздц|еб[ауоёия]\w*|ёб\w*|єб\w*|ебл\w*|заеб\w*|заєб\w*|наеб\w*|наєб\w*|"
        r"уеб\w*|уєб\w*|долбоеб\w*|долбоєб\w*|довбойоб\w*|мудак\w*|мудил\w*|пидор\w*|підор\w*|"
        r"гандон\w*|гондон\w*|шлюх\w*|чмо\w*|курв\w*|сран\w*|срать|срати|заср\w*|"
        r"fuck\w*|shit\w*|bitch\w*|asshole\w*|bastard\w*|motherfuck\w*|bullshit\w*|cunt\w*"
        r")\b",
        re.IGNORECASE,
    ),
)

STOP_WORDS: set[str] = {
    # Ukrainian
    "що", "це", "так", "але", "він", "вона", "воно", "вони", "для", "про", "при",
    "від", "під", "над", "якщо", "коли", "тому", "мене", "тебе", "його", "її",
    "їх", "там", "тут", "вже", "уже", "ще", "або", "щоб", "тільки", "просто",
    "дуже", "буде", "було", "була", "були", "бути", "може", "можна", "треба",
    "нема", "немає", "таке", "такий", "така", "такі", "цього", "цьому", "який",
    "яка", "яке", "які", "тобі", "мені", "нам", "вам", "них", "нас", "вас",
    "свій", "своє", "себе", "собі", "ось", "от", "ну", "ти", "ви", "ми",
    # Russian
    "что", "это", "как", "для", "или", "под", "над", "при", "про", "меня", "тебя",
    "его", "её", "она", "они", "оно", "там", "тут", "еще", "ещё", "уже", "чтобы",
    "если", "когда", "потом", "потому", "очень", "просто", "только", "будет",
    "было", "была", "были", "быть", "может", "можно", "надо", "нужно", "нет",
    "даже", "тебе", "мне", "нам", "вам", "них", "нас", "вас", "этот", "эта",
    "эти", "этого", "тому", "такой", "такая", "такое", "такие", "свой", "себя",
    "себе", "вот", "где", "кто", "все", "всё", "всех", "всем", "тоже", "тогда",
    # English
    "the", "and", "for", "that", "with", "this", "you", "are", "not", "but",
    "have", "from", "they", "was", "were", "what", "just", "your", "can", "will",
    "all", "one", "out", "about", "there", "their", "when", "who", "how", "why",
    "been", "has", "had", "its", "it's", "don't", "dont", "cant", "can't", "yes",
}


@dataclass(frozen=True)
class TypoMatch:
    word: str
    suggestion: str | None


@dataclass(frozen=True)
class MessageAnalysis:
    words: list[str]
    favorite_candidates: list[str]
    swears: list[str]
    typos: list[TypoMatch]
    is_caps: bool


def _is_mixed_script(word: str) -> bool:
    return bool(CYRILLIC_RE.search(word) and LATIN_RE.search(word))


def _is_caps_shouting(text: str) -> bool:
    letters = [ch for ch in text if ch.isalpha()]
    if len(letters) < 10:
        return False
    upper_count = sum(1 for ch in letters if ch.isupper())
    return (upper_count / len(letters)) >= 0.8


def analyze_message(text: str) -> MessageAnalysis:
    raw_words = WORD_RE.findall(text)
    lower_words = [w.lower() for w in raw_words]

    swears: list[str] = []
    for pattern in SWEAR_PATTERNS:
        for match in pattern.finditer(text):
            swears.append(match.group(0).lower())

    typos: list[TypoMatch] = []
    seen_typo_words: set[str] = set()
    for raw in raw_words:
        low = raw.lower()
        if low in seen_typo_words or len(low) < 3:
            continue
        if low in COMMON_TYPOS:
            typos.append(TypoMatch(word=raw, suggestion=COMMON_TYPOS[low]))
            seen_typo_words.add(low)
        elif _is_mixed_script(raw):
            typos.append(TypoMatch(word=raw, suggestion=None))
            seen_typo_words.add(low)
        elif REPEATED_CONSONANT_RE.search(low):
            typos.append(TypoMatch(word=raw, suggestion=None))
            seen_typo_words.add(low)

    favorite_candidates = [
        w
        for w in lower_words
        if len(w) >= 3 and w not in STOP_WORDS and not w.isdigit()
    ]

    return MessageAnalysis(
        words=lower_words,
        favorite_candidates=favorite_candidates,
        swears=swears,
        typos=typos,
        is_caps=_is_caps_shouting(text),
    )


def compute_sin_score(
    messages_count: int,
    swear_count: int,
    typo_count: int,
    caps_count: int,
) -> int:
    """Compute a 0..100 sin/chaos score based on real chat behavior."""
    if messages_count <= 0:
        return 0

    swear_rate = swear_count / messages_count
    typo_rate = typo_count / messages_count
    caps_rate = caps_count / messages_count

    # Weighted formula: swearing weighs heaviest, then typos, then caps shouting
    raw_score = (
        min(65.0, swear_rate * 120.0 + min(swear_count, 20) * 1.2)
        + min(25.0, typo_rate * 75.0 + min(typo_count, 15) * 0.8)
        + min(15.0, caps_rate * 45.0)
    )
    return max(1, min(100, int(round(raw_score))))
