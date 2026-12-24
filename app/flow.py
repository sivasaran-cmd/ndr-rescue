"""The conversation rules. No database and no network, so every path is easy to test.

The agent remembers what it last asked (case.asked), so "yes" and "no" always have one meaning.
Details move through stages: plan (they told us) -> sending (they confirmed) -> saved (the TMS has it).
"""
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable

from . import brands
from .reader import Facts
from .when import delivery_days
from .wording import day_text, days_text, order_text, say, summary, word

MAX_PUZZLED = 3
SLOT_ENDS = {"morning": 12, "afternoon": 16, "evening": 21}  # assumed hours, to be checked with the client
OPENERS = {"refused": "want", "cash": "cash", "address": "address"}  # what to settle first, by failure reason
FIELDS = {"address": ("address", "landmark", "pincode"), "prepaid": ("prepaid",), "reattempt": ("date", "slot"),
          "return": ("give_back",)}  # each TMS change, and the details that belong to it. The address goes first.
HOUSE_ONLY = re.compile(r"(?:(?:flat|house|door|plot|h|no|number|block|tower|room|makaan|ghar|मकान|घर|नंबर|வீட்டு|எண்)\W*)*"
                        r"[\w/-]*\d[\w/-]*", re.I)


@dataclass
class Case:
    """Everything the agent remembers about one customer."""
    parcel: dict
    language: str
    asked: str = ""       # want, cash, address, pincode, day, slot, change, confirm, confirm_return, or nothing
    plan: dict = field(default_factory=dict)     # what the customer told us
    sending: dict = field(default_factory=dict)  # what they confirmed, while the TMS has not answered
    saved: dict = field(default_factory=dict)    # what the TMS has
    news: dict = field(default_factory=dict)     # saved, but the customer does not know it yet
    settled: list = field(default_factory=list)  # openers already dealt with
    puzzled: int = 0      # unclear messages in a row
    reminded: bool = False
    called: bool = False
    status: str = "open"  # open, ops (a person is needed), done, closed, opted_out
    outcome: str = ""     # rescued or returned, once the TMS has it
    note: str = ""        # why it has this status, for the console

    @property
    def brand(self) -> str:
        return self.parcel["brand"]


@dataclass
class Step:
    """What one message leads to."""
    say: list[str]
    changes: list[tuple[str, dict]] = field(default_factory=list)  # for the TMS, in this order
    event: str = ""                                                # for the timeline, without personal details


def _say(case: Case, key: str, **values) -> str:
    return brands.in_tone(case.brand, say(case.language, key, **values))


def start(case: Case, now: datetime) -> list[str]:
    """The first messages: who we are, why the delivery failed, and the first question."""
    name = (case.parcel["name"].split() or [""])[0][:20]
    hello = _say(case, "hello", name=f" {name}" if name else "", brand=case.brand, order=order_text(case.parcel))
    if case.outcome:
        return [hello, *_ask(case, now)]
    return [hello, " ".join(_ask(case, now, [_say(case, _why(case.parcel))]))]


def already_settled(case: Case, shipment: dict) -> None:
    """Somebody else has dealt with this parcel in the TMS. Knowing that stops us from booking it again."""
    if shipment["opted_out"]:
        case.status, case.note = "opted_out", "opted out in the TMS"
    elif shipment["status"] == "RTO_CONFIRMED":
        case.status, case.outcome = "done", "returned"
    elif shipment["status"] == "REATTEMPT_SCHEDULED" and shipment["next_attempt"]:
        case.status, case.outcome, case.saved = "done", "rescued", dict(shipment["next_attempt"])


def _why(parcel: dict) -> str:
    """The courier's remark can say more than the reason code."""
    remark = parcel["remark"].lower()
    if parcel["reason"] == "refused" and "not ordered" in remark:
        return "why_not_ordered"
    if parcel["reason"] == "address":
        for clue in ("pincode", "house", "landmark"):
            if clue in remark:
                return f"why_address_{clue}"
    return f"why_{parcel['reason']}"


def respond(case: Case, facts: Facts, now: datetime, delivers_to: Callable[[str], bool] = lambda pincode: True) -> Step:
    """Decide what one message means for this case. Changes the case, and returns what to say and to send."""
    case.language = brands.language(case.brand, facts.language or case.language)

    if facts.stop:
        case.status, case.note = "opted_out", "asked us to stop"
        return Step([_say(case, "stopped")], [("opt_out", {})], "customer opted out")
    if facts.abuse and not facts.useful:
        case.status, case.note = "closed", "ended politely after abuse"
        return Step([_say(case, "sorry_bye")], event=case.note)
    if facts.person and not facts.useful:
        return hand_over(case, "asked for a person")
    if case.outcome == "returned" and facts.useful and not facts.give_back:
        return hand_over(case, "wants the parcel after confirming a return")  # only a person may undo a return

    first = []
    if facts.money:
        first.append(_say(case, "no_promises"))
        facts.yes = facts.keep = False  # "yes, if you give me a discount" is not a yes
    elif facts.about:
        first.append(_say(case, "order_info", brand=case.brand, order=order_text(case.parcel)))

    before = dict(case.plan)
    problem = _take(case, facts, now, delivers_to)
    if problem or case.plan != before:
        case.puzzled = 0
        told = ", ".join(sorted(case.plan)) or "a day we can't do"
        return Step(_ask(case, now, first, problem, pincode=facts.pincode or ""), event=f"told us: {told}")

    yes, no = facts.yes, facts.no
    if case.asked == "confirm_return":  # here "cancel it" is a yes, and "don't cancel" or "I want it" is a no
        yes, no = (yes or facts.give_back) and not facts.keep, facts.keep or (no and not facts.give_back)
    elif case.asked == "want":
        yes = yes or facts.keep
    if yes or no:
        case.puzzled = 0
        return _answer(case, yes, now, first)

    if (case.asked == "confirm" and case.plan.get("address") and not case.plan.get("landmark")
            and facts.unclear and not facts.question and len(facts.text) <= 60):
        case.plan["landmark"] = facts.text  # we asked for a landmark, and any words can be one
        return Step(_ask(case, now), event="told us: landmark")
    if first or facts.useful or case.outcome or case.sending:
        return Step(_ask(case, now, first))
    case.puzzled += 1
    if case.puzzled >= MAX_PUZZLED:
        return hand_over(case, "agent did not understand")
    return Step(_ask(case, now, [_say(case, "not_understood")]), event="not understood")


def hand_over(case: Case, note: str) -> Step:
    case.status, case.note = "ops", note
    return Step([_say(case, "person")], event=f"handed to the team: {note}")


# Taking in new details. These return the key of a problem to tell the customer about, or "".

def _take(case: Case, facts: Facts, now: datetime, delivers_to: Callable[[str], bool]) -> str:
    if facts.give_back:
        if not case.plan.get("give_back") and case.outcome != "returned":
            case.plan = {"give_back": True}
        return ""
    if facts.date or facts.slot or facts.address or facts.pincode or facts.prepaid or facts.same_address:
        case.plan.pop("give_back", None)  # they want it after all
    if facts.same_address:
        case.settled.append("address")
    if facts.prepaid and not (case.saved.get("prepaid") or case.sending.get("prepaid")):
        case.plan["prepaid"] = True

    problem = "typo_pincode" if facts.pincode_typo else ""
    if facts.pincode and not delivers_to(facts.pincode):
        problem = "bad_pincode"
    _take_address(case, facts, pincode_ok=not problem)
    return problem or _take_time(case, facts, now)


def _take_address(case: Case, facts: Facts, pincode_ok: bool) -> None:
    if not (facts.address or facts.landmark or facts.pincode or facts.pincode_typo):
        return
    plan, old = case.plan, case.parcel
    if facts.address and not HOUSE_ONLY.fullmatch(facts.address):
        plan["address"] = facts.address
        if plan.get("pincode") == old["pincode"]:
            plan.pop("pincode")  # never pair a new address with the old pincode
    else:
        # Only a part, such as "the pincode is 560038" or "house number 14". The rest of the address stays.
        if not plan.get("address"):
            plan.update(address=old["address"], landmark=old["landmark"], pincode=old["pincode"])
        if facts.address:
            plan["address"] = f"{facts.address}, " + re.sub(r"^[\w\s./-]*\d[\w/-]*\s*,\s*", "", plan["address"])
    if facts.landmark:
        plan["landmark"] = facts.landmark
    if not pincode_ok:
        plan.pop("pincode", None)
    elif facts.pincode:
        plan["pincode"] = facts.pincode


def _take_time(case: Case, facts: Facts, now: datetime) -> str:
    plan, saved, today = case.plan, case.saved, now.date().isoformat()
    day, slot = facts.date, facts.slot
    if facts.bad_day:
        plan.pop("date", None)
        return "bad_day"
    if not (day or slot):
        return ""
    if case.outcome == "rescued" and not (plan.get("date") or plan.get("slot")):
        day, slot = day or saved["date"], slot or saved["slot"]  # "make it morning" keeps the day we agreed on
        if (day, slot) == (saved["date"], saved["slot"]):
            return ""
    if slot == "anytime":
        day = day or plan.get("date") or delivery_days(now.date())[0].isoformat()
        slot = next((s for s, end in SLOT_ENDS.items() if day != today or now.hour < end), "evening")
    plan.update({k: v for k, v in (("date", day), ("slot", slot)) if v})
    if plan.get("date") == today and now.hour >= SLOT_ENDS.get(plan.get("slot"), 24):
        plan.pop("date"), plan.pop("slot")  # that part of today is over
        return "bad_day"
    return ""


# Yes and no

def _answer(case: Case, yes: bool, now: datetime, first: list[str]) -> Step:
    """What yes or no means depends only on what we asked."""
    asked = case.asked
    if asked in ("confirm", "confirm_return") and yes:
        return _commit(case, first)
    if asked == "confirm" or (asked == "" and case.outcome == "rescued" and not yes):
        case.plan, case.asked = {}, "change"
        return Step(first + [_say(case, "ask_change")], event="customer wants to change something")
    if asked == "confirm_return":
        case.plan = {}
        case.settled.append("want")
    elif asked == "want":
        if yes:
            case.settled.append("want")
        else:
            case.plan = {"give_back": True}
    elif asked == "cash":
        if yes:
            case.plan["prepaid"] = True
        else:
            case.settled.append("cash")
    elif asked in ("day", "change") and not yes:
        case.asked = "want"  # "no" to "when should we come?"
        return Step(first + [_say(case, "ask_want")])
    return Step(_ask(case, now, first), event=f"answered {'yes' if yes else 'no'}")


def _commit(case: Case, first: list[str], by: str = "customer") -> Step:
    """The customer said yes to the summary. Turn the plan into changes for the TMS."""
    plan = case.plan
    changes = [(action, {k: plan[k] for k in keys if plan.get(k) and k not in ("prepaid", "give_back")})
               for action, keys in FIELDS.items() if plan.get(keys[0])]
    if by == "customer" and any(action not in brands.rules(case.brand)["actions"] for action, _ in changes):
        return hand_over(case, "the brand does not let the agent do this")
    case.sending = case.sending | {k: v for k, v in plan.items() if v}
    case.plan, case.asked = {}, ""
    case.settled += [opener for opener, key in (("address", "address"), ("cash", "prepaid"), ("cash", "date"), ("want", "date"))
                     if plan.get(key)]
    return Step(first, changes, f"{by} confirmed: " + ", ".join(action for action, _ in changes))


# After the TMS has answered

def stored(case: Case, action: str, details: dict) -> None:
    """The TMS has this one change now."""
    details = details or {key: True for key in FIELDS.get(action, ())}  # prepaid and return have no details
    case.saved, case.news = case.saved | details, case.news | details
    case.sending = {k: v for k, v in case.sending.items() if details.get(k) != v}


def confirmed(case: Case, shipment: dict, now: datetime) -> list[str]:
    """The TMS has everything we sent. Tell the customer, and go on with what is still open."""
    done, case.news = case.news, {}
    if not done:
        return []  # the customer has heard it already
    if done.get("give_back"):
        case.status, case.outcome, case.note = "done", "returned", ""
        return [_say(case, "returned", brand=case.brand)]
    lines = [_say(case, "saved", summary=summary(case.language, done))]
    if done.get("prepaid") and shipment.get("payment_link"):
        lines.append(_say(case, "pay_link", link=shipment["payment_link"]))
    if done.get("date"):
        case.status, case.outcome, case.note = "done", "rescued", ""
    if case.outcome == "rescued":
        return lines
    # An address or a payment change alone does not send the courier out again.
    case.note = "fixed, but no new delivery day yet"
    return _ask(case, now, lines)


def refused(case: Case, code: str, now: datetime) -> list[str]:
    """The TMS said no to a change. Ask again if the customer can fix it, otherwise hand over."""
    worked, left, case.news, case.sending = case.news, case.sending, {}, {}
    if code == "OPTED_OUT":
        case.status, case.note = "opted_out", "opted out in the TMS"
        return []
    first = [_say(case, "saved", summary=summary(case.language, worked))] if worked else []
    if code in ("BAD_PINCODE", "NOT_SERVICEABLE"):
        problem, bad = "bad_pincode", ("pincode",)
    elif code in ("BAD_DATE", "SUNDAY", "BAD_SLOT"):
        problem, bad = "bad_day", ("date", "slot")
    else:
        return first + hand_over(case, f"the TMS refused: {code}").say
    case.plan = {k: v for k, v in left.items() if k not in bad}
    return _ask(case, now, first, problem, pincode=left.get("pincode", ""))


def not_saved_yet(case: Case) -> list[str]:
    return [_say(case, "not_saved_yet")]


def remind(case: Case, now: datetime) -> list[str]:
    case.reminded = True
    return _ask(case, now, [_say(case, "reminder", brand=case.brand, awb=case.parcel["awb"])])


def settled_by_team(case: Case, plan: dict) -> Step:
    """A person agreed this with the customer, for example on the phone."""
    case.plan = plan
    return _commit(case, [], by="the team")


def expects_address(case: Case) -> bool:
    return bool(case.plan.get("address")) or next_question(case) in ("address", "pincode")


# The next question

def next_question(case: Case) -> str:
    plan, opener = case.plan, OPENERS.get(case.parcel["reason"])
    if plan.get("give_back"):
        return "confirm_return"
    if plan.get("address") or (opener == "address" and "address" not in case.settled):
        if not plan.get("address"):
            return "address"
        if not plan.get("pincode"):
            return "pincode"
    if plan.get("slot") and not plan.get("date"):
        return "day"
    if plan.get("date") and not plan.get("slot"):
        return "slot"
    if plan:
        return "confirm"
    if case.outcome or case.sending:
        return ""
    return opener if opener and opener not in case.settled else "day"


def _ask(case: Case, now: datetime, first: list[str] = (), problem: str = "", pincode: str = "") -> list[str]:
    """`first`, then the problem if there is one, then the next question."""
    asked = case.asked = next_question(case)
    texts = list(first)
    if problem:
        texts.append(_say(case, problem, **({"pincode": pincode} if problem == "bad_pincode" else {})))
        if problem != "bad_day" and asked == "pincode":
            return texts  # it already asks for the pincode again
    if asked == "":
        if case.sending:
            return texts + not_saved_yet(case)
        if case.outcome == "returned":
            return texts + [_say(case, "going_back", brand=case.brand)]
        return texts + [_say(case, "all_set", day=day_text(case.language, case.saved["date"]), slot=word(case.language, case.saved["slot"]))]
    if asked == "day":
        question = _say(case, "ask_day", days=days_text(case.language, delivery_days(now.date())))
    elif asked == "slot":
        question = _say(case, "ask_slot", day=day_text(case.language, case.plan["date"]))
    elif asked == "confirm":
        question = _say(case, "ask_confirm", summary=summary(case.language, case.plan))
        if case.plan.get("address") and not case.plan.get("landmark"):
            question += " " + _say(case, "add_landmark")
    elif asked == "confirm_return":
        question = _say(case, "ask_confirm_return", brand=case.brand)
    else:
        question = _say(case, f"ask_{asked}")
    return texts + [question]


def suggestions(case: Case, now: datetime) -> list[str]:
    """Up to three tap-to-reply answers, which is WhatsApp's limit. A tap is sent as an ordinary message."""
    if case.status != "open":
        return []
    slots = [word(case.language, slot) for slot in SLOT_ENDS]
    day = day_text(case.language, delivery_days(now.date())[0]).split(",")[0]
    if case.asked in ("want", "confirm", "confirm_return"):
        return [word(case.language, "yes"), word(case.language, "no")]
    if case.asked == "cash":
        return [word(case.language, "yes"), f"{day}, {slots[0]}", f"{day}, {slots[2]}"]
    if case.asked == "slot":
        return slots
    return [f"{day}, {slot}" for slot in slots] if case.asked == "day" else []
