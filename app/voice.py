"""The voice call: what the caller says, and what each key means.

A key becomes the same Facts a chat message would, so a call follows the same rules, the same confirmation
and the same TMS writes as the chat. An address or a phone number is never read out.
"""
from datetime import datetime

from . import brands, flow
from .flow import Case
from .reader import Facts
from .when import delivery_days
from .wording import CALL, DAYS, day_text, word

FIRST_HOUR, LAST_HOUR = 9, 21  # automatic calls only between 09:00 and 21:00
SLOT_KEYS = {"1": "morning", "2": "afternoon", "3": "evening"}


def spoken_language(case: Case) -> str:
    return "hi" if case.language == "hinglish" else case.language


def say(case: Case, key: str, **values) -> str:
    return CALL[key][spoken_language(case)].format(**values)


def may_call_at(now: datetime) -> bool:
    return FIRST_HOUR <= now.hour < LAST_HOUR


def menu(case: Case, now: datetime) -> tuple[str, dict[str, Facts]]:
    """What to say now, and what each key would mean."""
    plan, language = case.plan, spoken_language(case)
    if case.asked in ("confirm", "confirm_return"):
        parts = []
        if plan.get("give_back"):
            parts.append(say(case, "got_return"))
        if plan.get("address"):
            parts.append(say(case, "got_address"))
        if plan.get("prepaid"):
            parts.append(say(case, "got_pay"))
        if plan.get("date"):
            parts.append(say(case, "got_day", day=day_text(language, plan["date"]), slot=word(language, plan["slot"])))
        return " ".join(parts + [say(case, "yes_no")]), {"1": Facts(yes=True), "2": Facts(no=True)}
    if case.asked == "slot":
        return say(case, "slot"), {key: Facts(slot=slot) for key, slot in SLOT_KEYS.items()}

    parts, keys = [], {"3": Facts(give_back=True), "9": Facts(person=True), "0": Facts(stop=True)}
    if flow.next_question(case) in ("address", "pincode"):
        parts.append(say(case, "address"))  # nobody can type an address on a keypad
    else:
        day = delivery_days(now.date())[0]
        parts.append(say(case, "day", day=DAYS[language][day.weekday()]))
        keys["1"] = Facts(date=day.isoformat())
        if "prepaid" in brands.rules(case.brand)["actions"] and not case.saved.get("prepaid"):
            parts.append(say(case, "pay"))
            keys["2"] = Facts(prepaid=True)
    return " ".join(parts + [say(case, key) for key in ("cancel", "person", "stop")]), keys


def goodbye(case: Case) -> str:
    if case.status == "opted_out":
        return say(case, "bye_stopped")
    if case.status == "ops":
        return say(case, "bye_person")
    return say(case, "bye_pending" if case.sending else "bye_done")
