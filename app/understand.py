"""Turn one customer message into structured facts. Rules only: no network, same answer every time.

Covers English, Hindi, Hinglish, Tamil and romanised Tamil. llm.py calls this first, and may then
ask Claude for a better reading. Both return the same Facts.
"""
import re
from dataclasses import dataclass
from datetime import date, timedelta

from .safety import PHONE

MAX_DAYS_AHEAD = 3  # client brief: today to 3 days ahead, no Sundays


def latin(*words: str) -> re.Pattern:
    return re.compile(r"\b(?:" + "|".join(words) + r")\b", re.I)


def indic(*words: str) -> re.Pattern:
    """\\b breaks on Indic vowel signs, so mark the start of a word by hand. Hindi words must
    also end there; Tamil adds suffixes, so Tamil words may continue."""
    hindi = [w.replace(r"\w*", r"[\u0900-\u097F]*") for w in words if re.search(r"[\u0900-\u097F]", w)]
    tamil = [w for w in words if not re.search(r"[\u0900-\u097F]", w)]
    parts = []
    if hindi:
        parts.append(r"(?<![\u0900-\u097F])(?:" + "|".join(hindi) + r")(?![\u0900-\u097F])")
    if tamil:
        parts.append(r"(?<![\u0B80-\u0BFF])(?:" + "|".join(tamil) + r")")
    return re.compile("|".join(parts))


STOP = re.compile(r"^\W*(?:stop|unsubscribe|opt[ -]?out|स्टॉप|ஸ்டாப்)\W*$|"
                  r"\b(?:stop|don'?t|do not) (?:messag|text|contact|sending|whatsapp)\w*|"
                  r"\b(?:message|msg|messages) (?:mat|band|pannadh?|anupp?adh?)\w*|\bbhejna band\b|\bunsubscribe\b|\b(?:remove me|take me off)\b|"
                  r"(?:मैसेज|मेसेज|संदेश) (?:भेजना )?(?:मत|बंद)|(?:மெசேஜ்|செய்தி) (?:அனுப்பாதீ|அனுப்ப வேண்டாம்)", re.I)
ABUSE = [latin("fuck\\w*", "bastards?", "bitch", "assholes?", "idiots?", "useless", "pathetic", "clowns?", "rubbish", "disgusting", "ghatiya", "nikamm\\w*", "dimaa?g kha?ra+b", "stupid", "nonsense", "worst (?:company|service)", "go to hell", "shut up", "frauds?", "scam\\w*",
               "bekaa?r", "pagal", "dimaa?g mat", "pareshan mat", "bakwas\\w*", "chor", "chutiy\\w*", "madarchod", "bhenchod",
               "behenchod", "bhosdi\\w*", "harami\\w*", "saale?", "kutt[ae]", "gandu", "otha", "thevdiya\\w*",
               "punda\\w*", "naaye?"),
         indic("चूतिय\\w*", "मादरचोद", "हरामी", "साले", "कुत्ते", "बेकार", "निकम्म\\w*", "घटिया", "दिमाग खराब", "கேவல", "पागल", "परेशान मत", "दिमाग मत", "बकवास", "चोर", "பயனற்ற", "தொல்லை", "முட்டாள்", "பைத்திய", "நாயே", "தேவடியா")]
MONEY = [latin("refunds?", "discounts?", "cashback", "compensat\\w+", "paisa wapas", "paise wapas", "free delivery", "money back", "(?:less|lower|reduce\\w*) (?:the )?price", "price (?:kam|less)", "kam (?:karo|kar do) (?:price|rate|daam)", "(?:price|rate|daam) kam"),
         indic("रिफंड", "रिफ़ंड", "छूट", "डिस्काउंट", "पैसे वापस", "दाम कम", "सस्ता", "விலை குறை", "ரீஃபண்ட்", "தள்ளுபடி", "டிஸ்கவுண்ட்")]
HUMAN = [latin("human", "real person", "customer care", "support team", "call me", "talk to (?:someone|a person|agent)",
               "already (?:received|delivered|got)", "wrong number", "mil gaya", "baat karni hai", "baat karao"),
         indic("कॉल करो", "कॉल करें", "मिल गया", "बात करनी है", "கால் பண்ணு", "பேச வேண்டும்")]
PREPAID = [latin("pre-?paid", "pay(?:ment)? online", "online pay\\w*", "upi", "gpay", "phonepe", "paytm",
                 "pay (?:it )?now", "(?:by|with|via) card", "card (?:pay\\w*|se|la)", "net ?banking", "online (?:kar|de)\\w*", "payment link", "link (?:bhej|send)\\w*"),
           indic("ऑनलाइन", "यूपीआई", "पेमेंट लिंक", "ஆன்லைன\\w*", "யுபிஐ")]
KEEP = [latin("(?:don'?t|do not|not) cancel", "cancel (?:mat|nahi|na) \\w+", "cancel panna ?(?:dh?|vend)\\w*"),
        indic("कैंसल मत", "कैंसिल मत", "கேன்சல் பண்ணாதீ")]
CANCEL = [latin("cancel\\w*", "return (?:it|this|kar\\w*|the)", "send (?:it )?back", "(?:not|never|didn'?t|did not) order\\w*",
                "(?:don'?t|do not|no longer) (?:want|need)", "not interested", "(?:not|never) needed", "by mistake", "galti se", "take (?:it|this) back", "bought (?:it )?elsewhere", "mera (?:order )?nah?in?", "mat bhej\\w*",
                "order (?:hi )?nah?in? (?:kiya|kiya tha|diya)", "maine nah?in? (?:mangaya|kiya)",
                "nah?in? (?:chahiye|chaiye|lena|mangaya)", "wapas (?:le|bhej|kar)\\w*", "order pann(?:a|av)\\w*", "vend[ah]+m", "venam"),
          indic("कैंसल", "कैंसिल", "रद्द", "नहीं चाहिए", "नहीं मंगाया", "नहीं मंगवाया", "ऑर्डर नहीं", "नहीं लेना", "वापस ले\\w*", "वापस भेज\\w*", "वापस कर\\w*",
                "मेरा नहीं", "गलती से", "ரத்து", "தேவையில்லை", "தேவை இல்லை", "திருப்பி அனுப்ப", "கேன்சல்", "வேண்டாம்", "ஆர்டர் செய்யவில்லை", "ஆர்டர் பண்ணல")]
NO = [latin("no", "nope", "nah?in?", "galat", "wrong", "incorrect", "illa", "illai", "thappu"),
      indic("नहीं", "नही", "गलत", "இல்லை", "இல்ல", "தவறு")]
YES = [latin("yes", "yeah", "yep", "ya", "ok", "okay", "sure", "correct", "right", "confirm\\w*", "ha+n?", "ji", "sahi",
             "theek", "thik", "done", "fine", "yup", "perfect", "great", "alright", "bilkul", "pakka", "sounds good", "aa?ma+m?", "sari", "seri"),
       indic("हाँ", "हां", "जी", "ठीक", "सही", "बिल्कुल", "बिलकुल", "पक्का", "ஓகே", "ஆம்", "ஆமா", "சரி")]
SAME_ADDRESS = [latin("same address", "address is (?:correct|right|same)", "address (?:sahi|same|correct) (?:hai|than?)"),
                indic("पता सही", "वही पता", "அதே முகவரி", "முகவரி சரி")]

MORNING = [latin("morning", "before noon", "subah", "savere", "kaala?i\\w*"), indic("सुबह", "காலை")]
AFTERNOON = [latin("afternoon", "noon", "dopah?ar", "dopeh?ar", "mad[hd]?iyam"), indic("दोपहर", "மதியம்")]
EVENING = [latin("evening", "night", "sha+m", "raat", "maala?i\\w*", "sa+yanga?lam"), indic("शाम", "रात", "மாலை", "சாயங்கால")]
ANYTIME = [latin("any ?time", "kabhi bhi", "eppo venalum"), indic("कभी भी", "எப்போது வேண்டுமானாலும்")]
CLOCK = re.compile(r"\b(\d{1,2})(?::\d{2})?\s*(am|pm|a\.m\.|p\.m\.|baje|बजे|மணி|mani|o'?clock)|"
                   r"\b(?:after|before|by|around) (\d{1,2})\b(?!\s*(?:st|nd|rd|th|dec|jan))", re.I)

DAY_AFTER = [latin("day after tomorrow", "the day after", "parso\\w*", "naa?lai? ?ma?ru\\w*"), indic("परसों", "நாளை மறுநாள்", "நாளை மறுதினம்")]
TOMORROW = [latin("tomorrow", "tmrw?", "tmw", "tomm?or?row", "kal", "naa?lai\\w*", "naalaikk?u?"), indic("कल", "நாளை")]
TODAY = [latin("today", "aaj", "inn?ai?kk?u", "indru"), indic("आज", "இன்று", "இன்னைக்கு")]
WEEKDAYS = [("mon(?:day)?|somv?a+r", "सोमवार", "திங்கள்"), ("tue(?:s|sday)?|mangalv?a+r", "मंगलवार", "செவ்வாய்"),
            ("wed(?:nesday)?|budhv?a+r", "बुधवार", "புதன்"), ("thu(?:rs|rsday)?|guruva+r", "गुरुवार", "வியாழன்"),
            ("fri(?:day)?|shukrava+r", "शुक्रवार", "வெள்ளி"), ("saturday|shaniva+r", "शनिवार", "சனி"),
            ("sunday|raviva+r|itwa+r", "रविवार", "ஞாயிறு")]
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
DAY_MONTH = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s*(?:of )?(" + "|".join(MONTHS) + r")[a-z]*\b", re.I)
MONTH_DAY = re.compile(r"\b(" + "|".join(MONTHS) + r")[a-z]*\s+(\d{1,2})(?:st|nd|rd|th)?\b", re.I)
ORDINAL = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)\b", re.I)
NUMERIC = re.compile(r"\b(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?\b")
# "not tomorrow", "kal mat aana": a day the customer rules out must not be booked.
RULED_OUT = re.compile(
    r"\b(?:not (?:available |possible |free |at home )?|can'?t (?:do |come )?|except |don'?t (?:come|deliver) )"
    r"(?:on )?(?:today|tomorrow|(?:mon|tues|wednes|thurs|fri|satur|sun)day)\b|"
    r"\b(?:today|tomorrow|(?:mon|tues|wednes|thurs|fri|satur|sun)day) (?:is )?not\b[^,.;]*|"
    r"\b(?:kal|aaj|parso) (?:mat|nah?in?|ghar (?:par|pe) nah?in?)\b[^,.;]*|(?:कल|आज|परसों) (?:मत|नहीं)[^,.;।]*|"
    r"(?:நாளை|இன்று) (?:வேண்டாம்|முடியாது|வர வேண்டாம்)", re.I)

PINCODE = re.compile(r"(?<!\d)([1-9]\d{2})\s?(\d{3})(?!\d)")
LANDMARK = re.compile(r"\b(?:landmark(?: is)?\s*:?\s*|(?=near |opposite |opp\.? |behind |beside |next to ))([^,.;\n]{3,60})|"
                      r"([^,.;\n]{3,40}?(?: ke (?:paas|saamne|samne|pass)| pakkathula| के पास| के सामने| அருகில்))", re.I)
STREET = re.compile(r"\b(?:flat|house|h\.?no|door|plot|street|st\.|road|rd|nagar|colony|sector|block|floor|lane|gali|"
                    r"apartments?|apts?|society|layout|main|cross|phase|tower|building|marg|salai|theru)\b|"
                    r"मकान|गली|रोड|नगर|फ्लैट|कॉलोनी|தெரு|சாலை|நகர்|வீடு", re.I)
PLACE_WORDS = re.compile(r"^\s*(?:landmark(?: is)?\s*:?|near|beside|next to)\s*|"
                         r"\s*(?:ke (?:paas|pass)|pakkathula|के पास|அருகில்)\s*$", re.I)
COMPLAINT = re.compile(r"wrong|missing|incomplete|incorrect|galat|adhura|गलत|अधूरा|தவறு", re.I)
FILLER = re.compile(r"^\W*(?:(?:my |the |new |correct |mera |sahi |naya )*(?:address|pata|mugavari)(?: is| hai)?|"
                    r"(?:मेरा |सही |नया )*पता(?: है)?|முகவரி|it is|it should be|use|deliver to|send (?:it )?to|full address(?: is)?)?\W*|(?:पिनकोड|பின்கோடு)\W*|\b(?:pin ?code|pin)\b(?: is)?\W*|[\s,.:;।-]+$", re.I)

WITHOUT_TODAY = re.compile(r"\baaj\b|आज", re.I)  # "aaj" (today) must not match "aa..." (come)
# "Who won the match today?" names a day but asks for nothing from us.
QUESTION = [latin("who", "what", "which", "how", "kaun", "kya", "kaisa", "kaise", "yaaru?", "enna", "eppadi"),
            indic("कौन", "क्या", "कैसा", "कैसे", "யார்", "என்ன", "எப்படி")]
DELIVERY = [latin("deliver\\w*", "come", "send", "bring", "order", "parcel", "courier", "aa\\w*", "bhej\\w*", "va+nga", "anup\\w*"),
            indic("आ\\w*", "भेज\\w*", "डिलीवरी", "ऑर्डर", "வா", "அனுப்ப", "டெலிவரி", "ஆர்டர்", "கொண்டு")]

HINGLISH = latin("hai", "nah?in?", "kal", "aaj", "parso", "ka", "ki", "ke", "ko", "kar\\w*", "mera", "mujhe", "chahiye",
                 "baje", "shaam", "subah", "ha+n", "bhai", "kya", "mat", "theek", "bhej\\w*", "ghar", "maine", "aap", "se", "pehle", "paisa", "paise", "wapas", "kab", "toh", "tum", "log", "ho", "lunga", "lungi", "kyun", "accha", "batao", "hoon", "hu", "sakta", "abhi",
                 "tha", "thi", "yaar")
ENGLISH = latin("the", "is", "i", "i'?m", "my", "you", "it", "this", "that", "please", "want", "can", "not", "will", "to",
                "at", "for", "was", "when", "what", "and", "tomorrow", "today")
TANGLISH = latin("naa?lai\\w*", "naalaikk?u?", "vend[ah]+m", "venam", "illa", "illai", "enna", "panna\\w*", "pannu\\w*",
                 "anup\\w*", "aama+m?", "seri", "sari", "maalai", "kaalai", "veetla", "inga", "naan", "en", "unga")


@dataclass
class Facts:
    lang: str | None = None
    stop: bool = False
    abuse: bool = False
    money: bool = False
    human: bool = False
    cancel: bool = False
    keep: bool = False  # "don't cancel"
    yes: bool = False
    no: bool = False
    prepaid: bool = False
    same_address: bool = False
    date: str | None = None
    bad_date: bool = False
    slot: str | None = None
    address: str | None = None
    pincode: str | None = None
    bad_pincode: bool = False  # 5 or 7 digits: a typo
    landmark: str | None = None

    @property
    def details(self) -> dict:
        found = {k: getattr(self, k) for k in ("date", "slot", "address", "pincode", "landmark")}
        return {k: v for k, v in found.items() if v}


def has(patterns: list[re.Pattern], text: str) -> bool:
    return any(p.search(text) for p in patterns)


def language(text: str) -> str | None:
    """None means the message gives no clue ("ok", "6 pm"), so keep the language we have."""
    if re.search(r"[\u0B80-\u0BFF]", text):
        return "ta"
    if re.search(r"[\u0900-\u097F]", text):
        return "hi"
    tamil, hindi = len(TANGLISH.findall(text)), len(HINGLISH.findall(text))
    english = len(ENGLISH.findall(text))
    if max(tamil, hindi) > 0 and max(tamil, hindi) >= english:
        return "ta" if tamil > hindi else "hinglish"
    return "en" if english >= 2 else None


def find_date(text: str, today: date) -> tuple[date | None, str]:
    """The first date named, and the text without it."""
    for patterns, days in ((DAY_AFTER, 2), (TOMORROW, 1), (TODAY, 0)):
        if has(patterns, text):
            for p in patterns:
                text = p.sub(" ", text)
            return today + timedelta(days=days), text
    for index, (roman, hindi, tamil) in enumerate(WEEKDAYS):
        pattern = re.compile(rf"\b(?:next |on |this )?(?:{roman})\b|{hindi}|{tamil}", re.I)
        if pattern.search(text):
            return today + timedelta(days=(index - today.weekday()) % 7 or 7), pattern.sub(" ", text)
    for pattern in (DAY_MONTH, MONTH_DAY, NUMERIC):
        m = pattern.search(text)
        if not m:
            continue
        if pattern is NUMERIC:
            day, month = int(m[1]), int(m[2])
        else:
            word, number = (m[2], m[1]) if pattern is DAY_MONTH else (m[1], m[2])
            day, month = int(number), MONTHS.index(word[:3].lower()) + 1
        try:
            found = date(today.year, month, day)
            if (today - found).days > 180:  # "2 Jan" said in December means next year
                found = date(today.year + 1, month, day)
        except ValueError:
            continue
        return found, text.replace(m[0], " ")
    m = ORDINAL.search(text)
    if m and not STREET.search(text):  # "on the 23rd", but not "2nd Cross"
        for days in range(28):
            if (today + timedelta(days=days)).day == int(m[1]):
                return today + timedelta(days=days), text.replace(m[0], " ")
    return None, text


def find_slot(text: str) -> tuple[str | None, str]:
    slot = None
    for name, patterns in (("morning", MORNING), ("afternoon", AFTERNOON), ("evening", EVENING), ("anytime", ANYTIME)):
        if has(patterns, text):
            slot = slot or name
            for p in patterns:
                text = p.sub(" ", text)
    m = CLOCK.search(text)
    if m:
        hour, unit = int(m[1] or m[3]), (m[2] or "").lower()
        if hour <= 23:
            if hour < 12 and (unit.startswith("p") or (not unit.startswith("a") and hour <= 7)):
                hour += 12  # "6 baje" for a delivery means the evening
            slot = slot or ("morning" if hour < 12 else "afternoon" if hour < 16 else "evening")
        text = text.replace(m[0], " ")
    return slot, text


def bookable(day: date, today: date, max_days: int = MAX_DAYS_AHEAD) -> bool:
    return today <= day <= today + timedelta(days=max_days) and day.weekday() != 6


def delivery_days(today: date, first: int = 1) -> list[date]:
    """The days we can offer, tomorrow onwards unless told otherwise."""
    return [d for d in (today + timedelta(days=n) for n in range(first, MAX_DAYS_AHEAD + 1)) if bookable(d, today)]


def find_address(text: str, expected: bool) -> str | None:
    """The street part of a message, without openers such as "The address is wrong. It is"."""
    start = 0
    for part in re.finditer(r"[^.।:]+(?:[.।:]+\s*|$)", text):
        if COMPLAINT.search(part[0]) or not re.search(r"\d|" + STREET.pattern, part[0], re.I):
            start = part.end()
        else:
            break
    text = text[start:]
    # "I was out of the house" is not an address, so ask for more proof unless we asked for one.
    looks_real = expected or re.search(r"\d", text) or text.count(",") >= 2
    if not looks_real or not (STREET.search(text) or (expected and len(re.findall(r"\w{3,}", text)) >= 3)):
        return None
    text = re.sub(r"\s+", " ", FILLER.sub(" ", text))
    return re.sub(r"\s*,(?:\s*,)*", ",", text).strip(" ,.-।")[:200] or None


def understand(text: str, today: date, want_address: bool = False, max_days: int = MAX_DAYS_AHEAD) -> Facts:
    f = Facts(lang=language(text))
    f.stop = bool(STOP.search(text))
    f.abuse, f.money, f.human = has(ABUSE, text), has(MONEY, text), has(HUMAN, text)
    f.prepaid, f.same_address = has(PREPAID, text), has(SAME_ADDRESS, text)

    rest = PHONE.sub(" ", RULED_OUT.sub(" ", text))  # "98765 43210" is not a mistyped pincode
    day, without_day = find_date(rest, today)
    off_topic = has(QUESTION, text) and not has(DELIVERY, WITHOUT_TODAY.sub(" ", text))
    if day and off_topic and not find_slot(rest)[0]:
        day = None
    else:
        rest = without_day
    if day and bookable(day, today, max_days):
        f.date = day.isoformat()
    elif day:
        f.bad_date = True
    f.slot, rest = find_slot(rest)

    pin = PINCODE.search(rest)
    if pin:
        f.pincode, rest = pin[1] + pin[2], rest.replace(pin[0], " ")
    else:
        typo = re.search(r"(?<!\d)(?:\d{5}|\d{7})(?!\d)", rest)
        if typo:
            f.bad_pincode, rest = True, rest.replace(typo[0], " ")

    mark = LANDMARK.search(rest)
    if mark:
        f.landmark = PLACE_WORDS.sub("", (mark[1] or mark[2]).strip()).strip()
        without_mark = rest.replace(mark[0], " ")
    else:
        without_mark = rest
    f.address = find_address(without_mark, want_address or bool(pin) or f.bad_pincode)

    f.keep = has(KEEP, text)
    f.cancel = has(CANCEL, RULED_OUT.sub(" ", text)) and not f.keep and not f.date and not f.address
    f.no = has(NO, RULED_OUT.sub(" ", text))
    f.yes = has(YES, text) and not f.no and not f.keep
    return f
