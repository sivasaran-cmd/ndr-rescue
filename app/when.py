"""Finds the day and the time of day in a message, and the days the customer rules out."""
import re
from datetime import date, timedelta
from typing import NamedTuple

from .phrases import DELIVERY_WORDS, QUESTION_WORDS
from .words import Word, fold, match, mentions, phrases, same

MAX_DAYS = 3  # client brief: today to 3 days ahead, no Sundays

# Each value says how to work out the date: days from today, a weekday, or "too far".
DAYS = [
    (("in", 2), phrases("""day after tomorrow | day after tmrw | day after tmr | day after tom | the day after | parso* | परसों |
        நாளை மறுநாள்* | நாளைக்கு மறுநாள்* | நாளை மறுதினம் | naalai maru* | naalaiku maru* | naalai kazhichu | naalanniku""")),
    (("in", 1), phrases("""tomorrow | tommorow | tommorrow | tmrw | tmr | tmrow | tmw | next day | kal | कल | நாளை* | naalai* |
        naalaiku* | naalaki | naalaikki*""")),
    (("in", 0), phrases("today | tonight | aaj | आज | இன்று* | இன்னைக்கு* | இன்னிக்கு* | indru | inniku* | innaiku* | innaikki*")),
    (("weekday", 0), phrases("monday | somwar | सोमवार | திங்கள்* | திங்கட்* | thingal*")),
    (("weekday", 1), phrases("tuesday | mangalwar | मंगलवार | செவ்வாய்* | sevvai*")),
    (("weekday", 2), phrases("wednesday | budhwar | बुधवार | புதன்* | budhan* | puthan*")),
    (("weekday", 3), phrases("thursday | guruwar | brihaspatiwar | veerwar | गुरुवार | गुरूवार | बृहस्पतिवार | வியாழ* | vyazhan* | viyazhan*")),
    (("weekday", 4), phrases("friday | shukrawar | शुक्रवार | வெள்ளி* | velli*")),
    (("weekday", 5), phrases("saturday | weekend | shaniwar | शनिवार | சனிக்கிழமை* | sani kizhamai | sanikizhamai")),
    (("weekday", 6), phrases("sunday | raviwar | itwar | रविवार | इतवार | ஞாயிறு* | ஞாயிற்று* | nyayiru* | gnayiru*")),
    (("far", 0), phrases("""next week | next month | after a week | in a week | one week | agle hafte | agle mahine | ek hafte |
        hafte baad | अगले हफ्ते | अगले महीने | एक हफ्ते | हफ्ते बाद | அடுத்த வாரம்* | அடுத்த மாதம்* | ஒரு வாரம் | adutha vaaram |
        adutha maasam""")),
]
SHORT_DAYS = {"tom": ("in", 1), "mon": ("weekday", 0), "tue": ("weekday", 1), "tues": ("weekday", 1), "wed": ("weekday", 2),
              "thu": ("weekday", 3), "thur": ("weekday", 3), "thurs": ("weekday", 3), "fri": ("weekday", 4),
              "sat": ("weekday", 5), "sun": ("weekday", 6)}  # compared as typed: "sat" is a day, "saat" is seven

SLOTS = [
    ("morning", phrases("""morning | mrng | mornin | before noon | before lunch | forenoon | first half | subah | savere | सुबह |
        सवेरे | காலை* | kaalai* | kaalaila""")),
    ("afternoon", phrases("""afternoon | noon | midday | after lunch | post lunch | lunch time | lunch ke baad | second half | dopahar |
        dupehar | दोपहर | लंच के बाद | மதியம்* | மதியான* | பகல்* | பிற்பகல்* | madhiyam* | mathiyam* | madhyanam* | mathiyanam*""")),
    ("evening", phrases("""evening | evng | eve | tonight | night | nite | after work | after office | office ke baad | shaam | raat |
        शाम | रात | ऑफिस के बाद | மாலை* | சாயங்கால* | சாயந்திர* | சாயந்தர* | இரவு* | ராத்திரி* | நைட்* | maalai* | saayangal* |
        saayandhir* | saayanthir* | iravu* | raathiri*""")),
]
ANYTIME = phrases("""anytime | any time | any slot | any day | whenever | all day | whole day | full day | kabhi bhi | din bhar |
    poora din | koi bhi time | koi bhi din | कभी भी | दिन भर | पूरा दिन | किसी भी समय | किसी भी दिन | எப்போது வேண்டுமானாலும் |
    எப்போ வேணும்னாலும் | எப்ப வேணாலும் | எந்த நேரமும் | eppo venalum | eppa venalum | eppo venumnalum""")

NUMBERS = {fold(word): n for n, words in enumerate([
    "one ek एक ஒரு oru", "two do दो இரண்டு ரெண்டு rendu irandu couple", "three teen तीन மூன்று மூணு moonu",
    "four chaar char चार நான்கு நாலு naalu", "five paanch panch पांच ஐந்து அஞ்சு anju", "six chhe chey छह छः छे ஆறு aaru",
    "seven saat सात ஏழு ezhu", "eight aath आठ எட்டு ettu", "nine nau नौ ஒன்பது onbathu", "ten das दस பத்து pathu",
    "eleven gyarah ग्यारह பதினொன்று", "twelve barah बारह பன்னிரண்டு"], start=1) for word in words.split()}
DAY_WORDS = phrases("day | days | din | दिन | दिनों | நாள்* | நாட்கள்* | naal | naatkal")
IN_WORDS = {fold(w) for w in "in after by".split()}
LATER_WORDS = phrases("later | after | baad | ke baad | from | बाद | के बाद | கழித்து* | கழிச்சு* | பிறகு | அப்புறம்* | kazhichu | kalichu | aprom | appuram")
HOUR_UNITS = phrases("am | pm | a m | p m | baje | bje | oclock | ish | बजे | மணி* | mani*")
HOUR_LIMITS = phrases("ke baad | ke pehle | tak | के बाद | के पहले | तक")
HOUR_BEFORE = {fold(w) for w in "at by after before around about till until from between".split()}

MONTHS = {name: n for n, names in enumerate([
    "jan जनवरी ஜனவரி", "feb फरवरी பிப்ரவரி", "mar मार्च மார்ச்", "apr अप्रैल ஏப்ரல்", "may मई மே", "jun जून ஜூன்",
    "jul जुलाई ஜூலை", "aug अगस्त ஆகஸ்ட்", "sep सितंबर செப்டம்பர்", "oct अक्टूबर அக்டோபர்", "nov नवंबर நவம்பர்",
    "dec दिसंबर டிசம்பர்"], start=1) for name in names.split()}
_MONTH = "(" + "|".join(sorted(MONTHS, key=len, reverse=True)) + ")[a-z]*"
DAY_MONTH = re.compile(r"(?<!\d)(\d{1,2})(?:st|nd|rd|th)?\s*(?:of\s+)?" + _MONTH, re.I)
MONTH_DAY = re.compile(r"\b" + _MONTH + r"\s+(\d{1,2})(?:st|nd|rd|th)?(?!\d)", re.I)
NUMERIC = re.compile(r"(?<![\d/-])(\d{1,2})(?:/(\d{1,2})(?:/\d{2,4})?|-(\d{1,2})-\d{2,4})(?![\d/-])")
ORDINAL = re.compile(r"(?<!\d)(\d{1,2})(?:st\b|nd\b|rd\b|th\b|\s*tari?e?kh|\s*तारीख|\s*(?:ம்|ஆம்)?\s*தேதி)", re.I)

# A day the customer rules out: "not tomorrow", "kal mat aana", "நாளை முடியாது". Also the past: "kal aaya tha".
NOT_BEFORE = {fold(w) for w in "not cant cannot wont dont didnt except unable".split()}
NOT_AFTER = phrases("""nahi | nahin | nhi | nai | mat | not | cant | cannot | wont | isnt | impossible | busy | travelling | traveling | away |
    bahar | tha | thi | नहीं | मत | बाहर | व्यस्त | था | थी | थे | வேண்டாம்* | வேணாம்* | முடியாது* | இல்லை | இல்ல | mudiyathu |
    mudiyadhu | vendam | venam | illa | illai""")
WAS = {fold(w) for w in "was were".split()}
OTHERWISE = {fold(w) for w in "to toh तो".split()}


class When(NamedTuple):
    date: str | None     # a day we can deliver on
    bad_day: bool        # the customer named a day, but not one we can deliver on
    slot: str | None
    words: set[int]      # which words were about time
    ruled_out: set[int]  # which words said "not then"


def can_deliver(day: date, today: date) -> bool:
    return today <= day <= today + timedelta(days=MAX_DAYS) and day.weekday() != 6


def delivery_days(today: date) -> list[date]:
    """The days we offer, from tomorrow on."""
    return [day for n in range(1, MAX_DAYS + 1) if can_deliver(day := today + timedelta(days=n), today)]


def slot_at(hour: int) -> str:
    return "morning" if hour < 12 else "afternoon" if hour < 16 else "evening"


def read(text: str, words: list[Word], today: date, in_address: bool = False) -> When:
    slots = mentions(words, SLOTS) + _clock(words, text, in_address)
    days = _days(words, text, today, in_address)
    times = {i for first, last, _ in days + slots for i in range(first, last + 1)}

    out_slots = {m: r for m in slots if (r := _ruled_out(words, m, times))}
    out_days = {m: r for m in days if (r := _ruled_out(words, m, times))}
    ruled_out = {i for r in [*out_slots.values(), *out_days.values()] for i in r}

    slot = next((value for mention in slots if mention not in out_slots for value in mention[2:]), None)
    if not slot and any(match(p, words, i) is not None for p in ANYTIME for i in range(len(words))):
        slot = "anytime"

    # "Who won the match today?" names a day but asks nothing of us.
    if days and not slot and _any(words, QUESTION_WORDS) and not _any(words, DELIVERY_WORDS):
        days = []

    def order(mention):
        first, last, _ = mention
        weak = any(s[0] in (last + 1, last + 2) for s in out_slots)  # "kal subah nahi, parso": kal is not really meant
        clause = [w for w in words if w.clause == words[first].clause]
        return weak, not _any(clause, DELIVERY_WORDS), first
    wanted = [_date(value, today) for *_, value in sorted((m for m in days if m not in out_days), key=order)]
    good = next((day for day in wanted if day and can_deliver(day, today)), None)
    return When(good.isoformat() if good else None, bool(wanted) and not good, slot, times, ruled_out)


def _any(words: list[Word], listed: list[list[str]]) -> bool:
    return any(match(p, words, i) is not None for p in listed for i in range(len(words)))


def _date(value: tuple, today: date) -> date | None:
    kind, n = value
    if kind == "in":
        return today + timedelta(days=n)
    if kind == "weekday":
        return today + timedelta(days=(n - today.weekday()) % 7)
    return n if kind == "date" else None


def _number(word: Word) -> int | None:
    return int(word.key) if word.key.isdigit() and len(word.key) <= 2 else NUMBERS.get(word.key)


def _follows(words: list[Word], at: int, listed: list[list[str]]) -> int | None:
    """The last word of a listed phrase that starts here in the same clause."""
    if at >= len(words):
        return None
    return next((end for p in listed if (end := match(p, words, at)) is not None), None)


def _days(words: list[Word], text: str, today: date, in_address: bool) -> list[tuple]:
    found = mentions(words, DAYS)
    for i, word in enumerate(words):
        if word.raw in SHORT_DAYS:
            found.append((i, i, SHORT_DAYS[word.raw]))
        # "in 2 days", "do din baad", "இரண்டு நாள் கழித்து"
        if (n := _number(word)) and (end := _follows(words, i + 1, DAY_WORDS)) is not None:
            later = _follows(words, end + 1, LATER_WORDS)
            if later is not None or (i and words[i - 1].key in IN_WORDS):
                found.append((i, later or end, ("in", n)))
    if in_address:  # "7/12, 3rd Main Road" is a door and a street, not dates
        return sorted(found)

    def add(m, day, month):
        try:
            found_day = date(today.year, month, day)
            if (today - found_day).days > 180:  # "2 Jan", said in December
                found_day = date(today.year + 1, month, day)
        except ValueError:
            return
        inside = [i for i, w in enumerate(words) if w.start < m.end() and w.end > m.start()]
        found.append((inside[0], inside[-1], ("date", found_day)))
    for m in DAY_MONTH.finditer(text):
        add(m, int(m[1]), MONTHS[m[2].lower()])
    for m in MONTH_DAY.finditer(text):
        add(m, int(m[2]), MONTHS[m[1].lower()])
    for m in NUMERIC.finditer(text):
        add(m, int(m[1]), int(m[2] or m[3]))
    if not any(value[0] == "date" for *_, value in found):
        for m in ORDINAL.finditer(text):  # "on the 23rd"
            coming = next((d for n in range(28) if (d := today + timedelta(days=n)).day == int(m[1])), None)
            if coming:
                add(m, coming.day, coming.month)
    return sorted(found)


def _clock(words: list[Word], text: str, in_address: bool) -> list[tuple]:
    """Hours such as "6 pm", "5 baje", "after 4", "நாலு மணிக்கு"."""
    found = []
    for i, word in enumerate(words):
        hour, end = _number(word), i
        if hour is None or hour > 23:
            continue
        if end + 1 < len(words) and re.fullmatch(r"\d\d", words[end + 1].key) and text[word.end:words[end + 1].start] in (":", "."):
            end += 1  # the minutes in "6:30"
        unit = _follows(words, end + 1, HOUR_UNITS)
        if unit is None:
            # "by 5" and "5 tak" are times, but "after 2 days" and "at 12 Gandhi Road" are not.
            digits = word.key.isdigit() and 1 <= hour <= 12 and not in_address
            before = i and words[i - 1].key in HOUR_BEFORE and words[i - 1].clause == word.clause
            next_word = words[end + 1].key if end + 1 < len(words) else ""
            counted = _follows(words, end + 1, DAY_WORDS) is not None or next_word[:3] in MONTHS
            if not digits or counted or not (before or _follows(words, end + 1, HOUR_LIMITS) is not None):
                continue
            unit = end
        said = words[unit].key[:1] if words[unit].key in ("am", "pm", "m") else ""
        if words[unit].key == "m":
            said = words[unit - 1].key
        if said == "p" and hour < 12:
            hour += 12
        elif said == "a" and hour == 12:
            hour = 0
        elif not said and hour <= 7:
            hour += 12  # nobody asks for a delivery at 5 in the morning
        found.append((i, unit, slot_at(hour)))
    return found


def _ruled_out(words: list[Word], mention: tuple, times: set[int]) -> range | None:
    """The words that say "not then", or None when the customer means it."""
    first, last, _ = mention
    clause = words[first].clause
    for i in range(first - 1, max(first - 5, -1), -1):
        if words[i].clause != clause or i in times:
            break
        if words[i].key in NOT_BEFORE and not (i and words[i - 1].key in WAS):
            return range(i, last + 1)
    left, i = 4, last + 1
    while left and i < len(words) and words[i].clause == clause and i not in times:
        if any(same(words[i].key, p[0]) for p in NOT_AFTER):
            if i + 1 < len(words) and words[i + 1].key in OTHERWISE:
                return None  # "kal bhejo nahi to cancel": "or else", not "no"
            return range(first, i + 1)
        left = min(left - 1, 1) if _any([words[i]], DELIVERY_WORDS) else left - 1  # after "send it", at most one word more
        i += 1
    return None
