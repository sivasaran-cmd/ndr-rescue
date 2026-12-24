"""Turns one customer message into facts. Rules only: no network, and the same answer every time.

claude.py can improve on these facts, but the app works without it.
"""
from dataclasses import dataclass
from datetime import datetime

from . import when, where
from .phrases import COMMON_WORDS, POLITE_WORDS, QUESTION_WORDS, SAID_PHRASES, WHOLE_PHRASES
from .words import Word, match, mentions, split


@dataclass
class Facts:
    text: str = ""
    language: str | None = None  # None when the message gives no clue ("ok", "6 pm")
    stop: bool = False
    abuse: bool = False
    money: bool = False          # wants a refund or a discount
    person: bool = False         # needs a human
    about: bool = False          # asks about the order or about us
    give_back: bool = False      # does not want the parcel
    keep: bool = False           # still wants it, or "don't cancel"
    yes: bool = False
    no: bool = False
    prepaid: bool = False
    same_address: bool = False
    date: str | None = None
    bad_day: bool = False        # named a day we can't deliver on
    slot: str | None = None      # morning, afternoon, evening or anytime
    address: str | None = None
    landmark: str | None = None
    pincode: str | None = None
    pincode_typo: bool = False
    question: bool = False       # asks us something

    @property
    def useful(self) -> bool:
        """Is there something here that moves the delivery forward?"""
        return bool(self.give_back or self.keep or self.prepaid or self.same_address or self.date or self.bad_day
                    or self.slot or self.address or self.landmark or self.pincode or self.pincode_typo)

    @property
    def unclear(self) -> bool:
        return not (self.useful or self.stop or self.abuse or self.money or self.person or self.about or self.yes or self.no)


def read(text: str, now: datetime, expect_address: bool = False) -> Facts:
    words = split(text)
    time = when.read(text, words, now.date(), expect_address)
    place = where.read(text, words, time.words, expect_address)

    # "Not tomorrow" is not a "no", and "no problem" is not one either. Take such words out first.
    words = [w for i, w in enumerate(words) if i not in time.ruled_out]
    neutral = {i for first, last, _ in mentions(words, [(1, SAID_PHRASES["neutral"])]) for i in range(first, last + 1)}
    words = [w for i, w in enumerate(words) if i not in neutral]

    def says(meaning: str) -> bool:
        return any(match(p, words, i) is not None for p in SAID_PHRASES[meaning] for i in range(len(words)))

    def edge(meaning: str) -> bool:
        """Is it how the message starts or ends? In a question, only the start counts: "is this correct?" is no yes."""
        return any(end is not None and (i == 0 or (end == len(words) - 1 and not question))
                   for p in SAID_PHRASES[meaning] for i in range(len(words)) for end in [match(p, words, i)])

    question = "?" in text or any(match(p, words, i) is not None for p in QUESTION_WORDS for i in range(len(words)))
    f = Facts(text=text.strip(), language=language(text, split(text)))
    f.date, f.bad_day, f.slot = time.date, time.bad_day, time.slot
    f.address, f.landmark, f.pincode, f.pincode_typo = place
    f.stop = says("stop") or _is_only(words, "stop")
    f.abuse, f.money, f.about = says("abuse"), says("money"), says("about")
    f.person = says("person") or _is_only(words, "person")
    f.same_address = says("same_address") and not f.address

    dont_cancel = says("dont_cancel")
    # "I don't want it, come Monday" is a new day. "Cancel it, I'll be back Monday" is still a cancel.
    soft = says("unwanted") and not (f.date or f.bad_day or f.address or f.pincode)
    f.give_back = (says("cancel") or soft) and not dont_cancel
    f.keep = dont_cancel or (says("wants") and not f.give_back)
    f.prepaid = says("prepaid") and not says("not_prepaid") and not f.give_back
    f.no = says("no") or _is_only(words, "no")
    f.question = question
    f.yes = (edge("yes") or edge("yes_at_edge") or (says("yes") and not question)) and not f.no
    if says("soon") and not (f.date or f.bad_day or f.give_back):
        f.date = when.delivery_days(now.date())[0].isoformat()
    return f


def _is_only(words: list[Word], meaning: str) -> bool:
    """Is this the whole message, leaving out words like "please"?"""
    words = [w for w in words if not any(match(p, [w], 0) is not None for p in POLITE_WORDS)]
    return bool(words) and any(match(p, words, 0) == len(words) - 1 for p in WHOLE_PHRASES[meaning])


def language(text: str, words: list[Word]) -> str | None:
    """The script tells Tamil and Hindi. For Latin letters, count the everyday words of each language."""
    if any("\u0B80" <= c <= "\u0BFF" for c in text):
        return "ta"
    if any("\u0900" <= c <= "\u097F" for c in text):
        return "hi"
    count = {name: sum(w.key in common for w in words) for name, common in COMMON_WORDS.items()}
    if max(count["hinglish"], count["tanglish"]) >= max(count["en"], 1):
        return "ta" if count["tanglish"] > count["hinglish"] else "hinglish"
    return "en" if count["en"] >= 2 else None  # one English word proves nothing: everybody mixes them in
