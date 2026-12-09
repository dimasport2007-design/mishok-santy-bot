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
    "будласка": "будь ласка",
    "впринципі": "в принципі",
    "взагаліто": "взагалі-то",
    "допобачення": "до побачення",
    "надобраніч": "на добраніч",
    "прийдеться": "доведеться",
    "ізвиняюсь": "вибачте",
    "вибачаюсь": "вибачте",
    "вибачяюсь": "вибачте",
    "спасіба": "дякую / спасибо",
    "канєшно": "звісно / конечно",
    "сьгодні": "сьогодні",
    "помілка": "помилка",
    "пійшов": "пішов",
    "пійшла": "пішла",
    "неможу": "не можу",
    # Russian — prefixes з/с, частые орфографические ошибки
    "извени": "извини",
    "извените": "извините",
    "извеняюсь": "извиняюсь",
    "извеняй": "извиняй",
    "извенить": "извинить",
    "зделать": "сделать",
    "зделал": "сделал",
    "зделала": "сделала",
    "зделали": "сделали",
    "зделаю": "сделаю",
    "зделаем": "сделаем",
    "зделаешь": "сделаешь",
    "зделает": "сделает",
    "зделай": "сделай",
    "зделайте": "сделайте",
    "здать": "сдать",
    "здал": "сдал",
    "здала": "сдала",
    "здали": "сдали",
    "здам": "сдам",
    "здает": "сдаёт",
    "здаёт": "сдаёт",
    "збор": "сбор",
    "зборы": "сборы",
    "збросить": "сбросить",
    "збросил": "сбросил",
    "здох": "сдох",
    "здохнуть": "сдохнуть",
    "збежать": "сбежать",
    "збежал": "сбежал",
    "згорел": "сгорел",
    "згореть": "сгореть",
    "сдесь": "здесь",
    "безплатно": "бесплатно",
    "бисплатно": "бесплатно",
    "черезчур": "чересчур",
    # Russian — популярные разговорные/чатовые ошибки
    "вабще": "вообще",
    "вобще": "вообще",
    "вообше": "вообще",
    "вапще": "вообще",
    "вопще": "вообще",
    "вообщем": "в общем",
    "вобщем": "в общем",
    "вопщем": "в общем",
    "вобщето": "вообще-то",
    "вообщето": "вообще-то",
    "впринципе": "в принципе",
    "впринцыпе": "в принципе",
    "всмысле": "в смысле",
    "полюбому": "по-любому",
    "помойму": "по-моему",
    "помоему": "по-моему",
    "потвоему": "по-твоему",
    "какбы": "как бы",
    "какбудто": "как будто",
    "сначало": "сначала",
    "сначяла": "сначала",
    "канечно": "конечно",
    "конешно": "конечно",
    "канешно": "конечно",
    "пожалуста": "пожалуйста",
    "пажалуста": "пожалуйста",
    "пожалуйсто": "пожалуйста",
    "пожалусто": "пожалуйста",
    "спасиба": "спасибо",
    "спосибо": "спасибо",
    "спасібо": "спасибо",
    "превет": "привет",
    "превіт": "привіт",
    "привєт": "привет",
    "превед": "привет",
    "пака": "пока",
    "харашо": "хорошо",
    "харошо": "хорошо",
    "нормална": "нормально",
    "нармально": "нормально",
    "нармална": "нормально",
    "нормалный": "нормальный",
    "правельно": "правильно",
    "правилно": "правильно",
    "правельный": "правильный",
    "правельная": "правильная",
    "памагите": "помогите",
    "помагите": "помогите",
    "памаги": "помоги",
    "помаги": "помоги",
    "завтро": "завтра",
    "зафтра": "завтра",
    "севодня": "сегодня",
    "сигодня": "сегодня",
    "сиводня": "сегодня",
    "сегодне": "сегодня",
    "вчира": "вчера",
    "фчера": "вчера",
    "вчеро": "вчера",
    "кстате": "кстати",
    "кароче": "короче",
    "кароч": "короче",
    "корочи": "короче",
    "лутше": "лучше",
    "лудше": "лучше",
    "луче": "лучше",
    "ничево": "ничего",
    "ничиво": "ничего",
    "сичас": "сейчас",
    "сейчяс": "сейчас",
    "сейчаз": "сейчас",
    "потомушто": "потому что",
    "патамушта": "потому что",
    "патамучто": "потому что",
    "потамучто": "потому что",
    "потомучто": "потому что",
    "пачему": "почему",
    "почиму": "почему",
    "пачиму": "почему",
    "патаму": "потому",
    "потаму": "потому",
    "кагда": "когда",
    "патом": "потом",
    "наверна": "наверное",
    # Russian — слитное «не» и «-то»
    "незнаю": "не знаю",
    "немогу": "не могу",
    "небуду": "не буду",
    "нехочу": "не хочу",
    "невидел": "не видел",
    "непонял": "не понял",
    "непонимаю": "не понимаю",
    "непомню": "не помню",
    "неслышал": "не слышал",
    "нету": "нет",
    "почемуто": "почему-то",
    "ктото": "кто-то",
    "чтото": "что-то",
    "гдето": "где-то",
    "когдато": "когда-то",
    "какойто": "какой-то",
    "какаято": "какая-то",
    "какието": "какие-то",
    "както": "как-то",
    "кудато": "куда-то",
    "откудато": "откуда-то",
    # Russian — глаголы, причастия, непроизносимые согласные
    "придти": "прийти",
    "прийдти": "прийти",
    "прийдёт": "придёт",
    "прийдет": "придёт",
    "прийду": "приду",
    "прийдем": "придём",
    "прийдём": "придём",
    "прийдешь": "придёшь",
    "прийдёшь": "придёшь",
    "пробывать": "пробовать",
    "пробывал": "пробовал",
    "пробывала": "пробовала",
    "пробывали": "пробовали",
    "попробывать": "попробовать",
    "попробывал": "попробовал",
    "учавствовать": "участвовать",
    "учавствую": "участвую",
    "учавствует": "участвует",
    "учавствовал": "участвовал",
    "учавствовали": "участвовали",
    "чуствовать": "чувствовать",
    "чуствую": "чувствую",
    "чуствует": "чувствует",
    "чуствовал": "чувствовал",
    "чуство": "чувство",
    "чуства": "чувства",
    "ложить": "класть",
    "ложит": "кладёт",
    "ложил": "клал",
    "ложила": "клала",
    "ложили": "клали",
    "ложу": "кладу",
    "ложим": "кладём",
    "ложишь": "кладёшь",
    "покласть": "положить",
    "поклал": "положил",
    "ездиет": "ездит",
    "ездиют": "ездят",
    "едит": "едет",
    "едиш": "едешь",
    "едишь": "едешь",
    "хочишь": "хочешь",
    "хочиш": "хочешь",
    "хочетса": "хочется",
    "хочеться": "хочется",
    "нравица": "нравится",
    "кажится": "кажется",
    "кажетса": "кажется",
    "кажица": "кажется",
    "получаеться": "получается",
    "получитса": "получится",
    "получаеца": "получается",
    "смотриш": "смотришь",
    "знаеш": "знаешь",
    "думаеш": "думаешь",
    "делаеш": "делаешь",
    "пойдеш": "пойдёшь",
    "придеш": "придёшь",
    "видиш": "видишь",
    "слышиш": "слышишь",
    "помниш": "помнишь",
    "понимаеш": "понимаешь",
    "можит": "может",
    "можыт": "может",
    "хочит": "хочет",
    "хочят": "хотят",
    "любют": "любят",
    "делаит": "делает",
    "работаит": "работает",
    "работет": "работает",
    "играит": "играет",
    "смотрют": "смотрят",
    "слушаит": "слушает",
    "думаит": "думает",
    "знаит": "знает",
    "понимаит": "понимает",
    "сказат": "сказать",
    "написат": "написать",
    "покупат": "покупать",
    # Russian — словарные, бытовые и праздничные слова
    "девченки": "девчонки",
    "девченка": "девчонка",
    "девченку": "девчонку",
    "мальченка": "мальчонка",
    "симпотичный": "симпатичный",
    "симпотичная": "симпатичная",
    "симпотичное": "симпатичное",
    "симпотичные": "симпатичные",
    "симпатишный": "симпатичный",
    "симпатишная": "симпатичная",
    "будующее": "будущее",
    "будующий": "будущий",
    "будующая": "будущая",
    "будующие": "будущие",
    "следущий": "следующий",
    "следущая": "следующая",
    "следущее": "следующее",
    "следущие": "следующие",
    "координально": "кардинально",
    "ихний": "их",
    "ихняя": "их",
    "ихнее": "их",
    "ихние": "их",
    "ихних": "их",
    "евоный": "его",
    "еёный": "её",
    "ейный": "её",
    "празник": "праздник",
    "празднек": "праздник",
    "празники": "праздники",
    "празновать": "праздновать",
    "подарак": "подарок",
    "падарок": "подарок",
    "поздровляю": "поздравляю",
    "поздравлею": "поздравляю",
    "паздравляю": "поздравляю",
    "поздровляем": "поздравляем",
    "снегурочька": "снегурочка",
    "шампанскае": "шампанское",
    "мандорины": "мандарины",
    "интиресно": "интересно",
    "интиресный": "интересный",
    "интерестно": "интересно",
    "интерестный": "интересный",
    "серьездно": "серьёзно",
    "серезно": "серьёзно",
    "сирьезно": "серьёзно",
    "обсолютно": "абсолютно",
    "абсалютно": "абсолютно",
    "абсалютна": "абсолютно",
    "малодец": "молодец",
    "маладцы": "молодцы",
    "молодци": "молодцы",
    "красавчек": "красавчик",
    "красавчег": "красавчик",
    "приколный": "прикольный",
    "ужастно": "ужасно",
    "ужастный": "ужасный",
    "ужастная": "ужасная",
    "опасдно": "опасно",
    "опастный": "опасный",
    "вкусдно": "вкусно",
    "вкустный": "вкусный",
    "вкустная": "вкусная",
    "грусно": "грустно",
    "грусный": "грустный",
    "чесный": "честный",
    "месность": "местность",
    "месный": "местный",
    "лесница": "лестница",
    "звезный": "звёздный",
    "позний": "поздний",
    "позно": "поздно",
    "радосный": "радостный",
    "щасливый": "счастливый",
    "счасливый": "счастливый",
    "щастье": "счастье",
    "щастья": "счастья",
    "сумашедший": "сумасшедший",
    "сумашедшая": "сумасшедшая",
    "сумашедшие": "сумасшедшие",
    "компютер": "компьютер",
    "кампьютер": "компьютер",
    "интирнет": "интернет",
    "интернэт": "интернет",
    "сообшение": "сообщение",
    "саобщение": "сообщение",
    "преложение": "приложение",
    "прилажение": "приложение",
    "магозин": "магазин",
    "квартера": "квартира",
    "рестаран": "ресторан",
    "уневерситет": "университет",
    "универсетет": "университет",
    "инстетут": "институт",
    "эксзамен": "экзамен",
    "экзамины": "экзамены",
    "канекулы": "каникулы",
    "степендия": "стипендия",
    "общежитее": "общежитие",
    "ошипка": "ошибка",
    "ошыбка": "ошибка",
    "ошыбки": "ошибки",
    "ашибка": "ошибка",
    "граматный": "грамотный",
    "граматно": "грамотно",
    "безграматный": "безграмотный",
    "орфаграфия": "орфография",
    "руский": "русский",
    "рузкий": "русский",
    "англиский": "английский",
    "професия": "профессия",
    "агресия": "агрессия",
    "депресия": "депрессия",
    "дипрессия": "депрессия",
    "дипресия": "депрессия",
    "шизофриния": "шизофрения",
    "псехиатр": "психиатр",
    "психиатор": "психиатр",
    "психолаг": "психолог",
    "афтобус": "автобус",
    "овтобус": "автобус",
    "тромвай": "трамвай",
    "вакзал": "вокзал",
    "самалет": "самолёт",
    "самалёт": "самолёт",
    "верталет": "вертолёт",
    "верталёт": "вертолёт",
    "велосепед": "велосипед",
    "виласипед": "велосипед",
    "машына": "машина",
    "бинзин": "бензин",
    "дишевый": "дешёвый",
    "дишовый": "дешёвый",
    "дешовый": "дешёвый",
    "дарагой": "дорогой",
    "дорагой": "дорогой",
    "скитка": "скидка",
    "скитки": "скидки",
    "денги": "деньги",
    "деняг": "денег",
    "зорплата": "зарплата",
    "мелион": "миллион",
    "милион": "миллион",
    "миллиарт": "миллиард",
    "тысячя": "тысяча",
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
    "maby": "maybe",
    "probaly": "probably",
    "probly": "probably",
    "diffrent": "different",
    "importent": "important",
    "intresting": "interesting",
    "tomoroww": "tomorrow",
    "didnt": "didn't",
    "wont": "won't",
    "shouldnt": "shouldn't",
}

# Homoglyph map: Latin lookalikes -> Cyrillic (for catching mixed-script bypasses like "cука" or "п1зда")
_HOMOGLYPH_TO_CYR = str.maketrans(
    {
        "a": "а",
        "c": "с",
        "e": "е",
        "o": "о",
        "p": "р",
        "x": "х",
        "y": "у",
        "k": "к",
        "m": "м",
        "t": "т",
        "h": "н",
        "b": "в",
        "0": "о",
        "1": "и",
        "3": "з",
        "6": "б",
        "@": "а",
    }
)

# Profanity patterns across Ukrainian, Russian, English, AND Latin transliteration of UA/RU swears
# Careful boundaries avoid false positives on innocent words
# (e.g. "тебе", "себе", "веб", "просрочка", "употреблять", "class", "cocktail", "web", "rebel")
SWEAR_PATTERNS = (
    re.compile(
        r"(?<![A-Za-zА-Яа-яЁёІіЇїЄєҐґ])("
        # UA / RU Cyrillic core roots & prefixed forms
        r"бля(?:т|ть|д|дь|ха|ць|цьк|ство|)\w*|"
        r"блт|"
        r"сук(?:а|и|у|е|о|ой|ою|ам|ами|ах)?|сучк\w*|сучар\w*|"
        r"(?:на|по|до|ни|ні|о|а|от|від|при|за|пере|роз|раз)?ху(?:й|я|ю|е|ё|є|и|ї)\w*|"
        r"нах|пох|нахер\w*|похер\w*|херн\w*|охе[рє]\w*|ахе[рє]\w*|"
        r"(?:с|з|рас|роз|от|від|за|на|при|до|о|у|по|в|вы|ви|пере)?п[иі]зд\w*|пздц|пзд|пзц|"
        r"(?:за|на|у|въ|в'|вы|ви|по|про|до|от|отъ|від|від'|под|подъ|під|під'|съ|с'|з'|раз|разъ|роз|роз'|пере|об|объ|об'|при|долбо|довбо|мозго)?[еёєї]б(?:а|у|о|ё|и|я|н|л|ш|ц|с|т|к|ч|ь)\w*|"
        r"(?:в|с)[ёєї]б\w*|"
        r"муда[кч]\w*|мудил\w*|муден\w*|"
        r"(?:[a-zа-яієїґ]{1,3})?п[иі]д[оа]р\w*|пед[иі]к\w*|"
        r"г[ао]ндон\w*|"
        r"шлюх\w*|шалав\w*|проститут\w*|"
        r"залуп\w*|чмо\w*|курв\w*|ублюд\w*|мраз\w*|падл\w*|"
        r"сран\w*|срать|срати|срак\w*|(?:за|обо|об|від|от|на|пере)ср[аоуыиії]\w*|проср[ау]\w*|(?:за|об|від)с[иі]р\w*|"
        r"говн\w*|гівн\w*|дерьм\w*|жоп\w*|"
        # Censored with symbols like б*ять, х*й, п*здец, е*ать
        r"[бБ][*@#][яЯ][тТдД]\w*|[хХ][*@#][йЙяЯюЮеЕєЄ]\w*|[пП][*@#][зЗ][дД]\w*|[еЕєЄїЇ][*@#][аАуУоО]\w*|"
        # Latin transliteration of UA/RU profanity (e.g. pizda, nihuya, blyat, suka, aipidor, ebat)
        r"blya[td]?\w*|blat\w*|blt|"
        r"suk[aiueo]?\w*|cyk[aiueo]?\w*|suchk\w*|sychk\w*|"
        r"(?:na|po|do|ni|o|a|za|ot|vid|pere|roz|raz)?(?:k?h|x)u(?:y|i|j|e|ya|yu|inya)\w*|"
        r"naher\w*|poher\w*|hern\w*|ahuet\w*|ohuet\w*|"
        r"(?:s|z|ras|roz|ot|vid|za|na|do|o|u|po|vy|vi|pere)?pizd\w*|pzdc|pzd|pzc|"
        r"(?:za|na|u|vy|vi|po|pro|do|ot|vid|pod|pid|raz|roz|pere|ob|pri|dolbo|dovbo|sy|zy)?y?eb(?:at|al|an|ash|el|et|it|ut|l|n|k|sh)\w*|"
        r"(?:za|na|u|po|pro|dolbo|dovbo)?yob\w*|"
        r"mudak\w*|mudil\w*|"
        r"(?:[a-z]{1,3})?pid[oa]r\w*|pedik\w*|"
        r"g[ao]ndon\w*|shly?uh\w*|shalav\w*|zalup\w*|kur[vw]\w*|ubly?ud\w*|mraz\w*|"
        r"sran\w*|srat\w*|srak\w*|govn\w*|givn\w*|dermo\w*|zhop\w*|"
        # English profanity
        r"fuck\w*|fck\w*|fuk\w*|motherfuck\w*|wtf|stfu|"
        r"shit\w*|bullshit\w*|bitch\w*|asshole\w*|dumbass\w*|jackass\w*|"
        r"bastard\w*|cunt\w*|dick(?:head|s)?|cock(?:sucker|s)?|pussy\w*|whore\w*|slut\w*|wanker\w*|twat\w*|bollocks"
        r")(?![A-Za-zА-Яа-яЁёІіЇїЄєҐґ])",
        re.IGNORECASE,
    ),
)

# Separate regex for Latin-transliterated UA/RU swears so we know when someone tries translit bypass
TRANSLIT_SWEAR_RE = re.compile(
    r"(?<![A-Za-z])("
    r"blya[td]?\w*|blat\w*|blt|"
    r"suk[aiueo]?\w*|cyk[aiueo]?\w*|suchk\w*|sychk\w*|"
    r"(?:na|po|do|ni|o|a|za|ot|vid|pere|roz|raz)?(?:k?h|x)u(?:y|i|j|e|ya|yu|inya)\w*|"
    r"naher\w*|poher\w*|hern\w*|ahuet\w*|ohuet\w*|"
    r"(?:s|z|ras|roz|ot|vid|za|na|do|o|u|po|vy|vi|pere)?pizd\w*|pzdc|pzd|pzc|"
    r"(?:za|na|u|vy|vi|po|pro|do|ot|vid|pod|pid|raz|roz|pere|ob|pri|dolbo|dovbo|sy|zy)?y?eb(?:at|al|an|ash|el|et|it|ut|l|n|k|sh)\w*|"
    r"(?:za|na|u|po|pro|dolbo|dovbo)?yob\w*|"
    r"mudak\w*|mudil\w*|"
    r"(?:[a-z]{1,3})?pid[oa]r\w*|pedik\w*|"
    r"g[ao]ndon\w*|shly?uh\w*|shalav\w*|zalup\w*|kur[vw]\w*|ubly?ud\w*|mraz\w*|"
    r"sran\w*|srat\w*|srak\w*|govn\w*|givn\w*|dermo\w*|zhop\w*"
    r")(?![A-Za-z])",
    re.IGNORECASE,
)

OBFUSCATION_CHAR_RE = re.compile(r"[\.\-/\\_#*@~$%^&+=|<>`]")
LEADING_OR_INNER_SYMBOL_RE = re.compile(
    r"^[^A-Za-zА-Яа-яЁёІіЇїЄєҐґ]+|"
    r"(?<=[A-Za-zА-Яа-яЁёІіЇїЄєҐґ])[^A-Za-zА-Яа-яЁёІіЇїЄєҐґ]+(?=[A-Za-zА-Яа-яЁёІіЇїЄєҐґ])"
)
STRIP_SYMBOLS_RE = re.compile(r"[^A-Za-zА-Яа-яЁёІіЇїЄєҐґ0-9]+")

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
    bypassed_swears: list[str]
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


def _extract_swears(text: str) -> tuple[list[str], list[str]]:
    """Detect swears and identify bypass attempts (dots, slashes, hashtags, translit, homoglyphs).

    Returns (all_swears, bypassed_swears).
    """
    found: list[str] = []
    bypassed: list[str] = []
    seen_positions: set[str] = set()

    for raw_token in text.split():
        has_obfuscator = bool(
            OBFUSCATION_CHAR_RE.search(raw_token)
            or LEADING_OR_INNER_SYMBOL_RE.search(raw_token)
        )
        token_variants: list[tuple[str, bool]] = [(raw_token, has_obfuscator)]

        # 1) Collapsed version catches "п.и.з.д.а", "!Блядина", "х/у/й", "#пиздец", "/nihuya", "б!л!я"
        cleaned = STRIP_SYMBOLS_RE.sub("", raw_token)
        if cleaned and cleaned != raw_token:
            token_variants.append((cleaned, has_obfuscator))
        if cleaned and CYRILLIC_RE.search(cleaned) and (
            LATIN_RE.search(cleaned) or any(ch.isdigit() for ch in cleaned)
        ):
            token_variants.append((cleaned.lower().translate(_HOMOGLYPH_TO_CYR), True))

        # 2) Split version catches "слово,пизда" or "слово/хуй" without spaces
        sub_parts = [p for p in STRIP_SYMBOLS_RE.split(raw_token) if len(p) >= 3]
        for part in sub_parts:
            if all(v != part for v, _ in token_variants):
                token_variants.append((part, has_obfuscator))

        matched_word: str | None = None
        is_bypass = False
        for variant, variant_is_bypass in token_variants:
            for pattern in SWEAR_PATTERNS:
                m = pattern.search(variant)
                if m:
                    matched_word = m.group(0).lower()
                    is_bypass = variant_is_bypass or bool(
                        TRANSLIT_SWEAR_RE.search(variant)
                    )
                    break
            if matched_word is not None:
                break

        if matched_word is not None:
            found.append(matched_word)
            if is_bypass:
                bypassed.append(matched_word)

    # Also catch single-letter spaced bypasses like "х у й" or "б л я"
    spaced_letters = re.sub(
        r"(?<=\b[A-Za-zА-Яа-яЁёІіЇїЄєҐґ])\s+(?=[A-Za-zА-Яа-яЁёІіЇїЄєҐґ]\b)",
        "",
        text,
    )
    if spaced_letters != text and not found:
        for pattern in SWEAR_PATTERNS:
            for m in pattern.finditer(spaced_letters):
                key = f"{m.start()}:{m.group(0).lower()}"
                if key not in seen_positions:
                    seen_positions.add(key)
                    word = m.group(0).lower()
                    found.append(word)
                    bypassed.append(word)

    return found, bypassed


def analyze_message(text: str) -> MessageAnalysis:
    raw_words = WORD_RE.findall(text)
    lower_words = [w.lower() for w in raw_words]

    swears, bypassed_swears = _extract_swears(text)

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
        bypassed_swears=bypassed_swears,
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
