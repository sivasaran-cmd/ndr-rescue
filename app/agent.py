"""The conversation rules. Pure code: no database, no network, so every path is easy to test.

step() takes the conversation, one message and the facts read from it, changes the conversation, and returns what to
say plus the TMS writes to make. Nothing is written until the customer has said yes to it.

Stages: decide (does the customer want it?) -> collect -> confirm -> done
Statuses: open, human, resolved, rto, refused_chat, opted_out, no_reply
draft holds what the customer has told us and we have not yet sent; draft["sent"] is the last thing we sent.
"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable

from . import brands
from .texts import T, days_text, say, summary
from .understand import Facts, delivery_days

MAX_CONFUSED = 3
SLOT_ENDS = {"morning": 12, "afternoon": 16, "evening": 20}  # assumed hours, IST


@dataclass
class Step:
    replies: list[str] = field(default_factory=list)
    writes: list[tuple[str, dict]] = field(default_factory=list)  # (action, payload)
    event: str = ""


def first_stage(reason: str) -> str:
    return "decide" if reason in ("not_ordered", "refused") else "collect"


def opening(conv: dict) -> list[str]:
    """conv["order"] describes the parcel, so that the customer recognises it."""
    first_name = (conv["name"].split() or [""])[0][:20]
    hello = say(conv["lang"], "hello", brand=conv["brand"], order=conv["order"], name=" " + first_name if first_name else "")
    if brands.rules(conv["brand"])["tone"] == "formal":
        hello = hello.replace("!", ".")
    return [hello, say(conv["lang"], "open_" + conv["reason"])]


def changing_address(conv: dict) -> bool:
    draft = conv["draft"]
    if draft.get("address") or draft.get("pincode") or draft.get("landmark"):
        return True
    return conv["reason"] == "address" and not draft.get("address_ok")


def question(conv: dict, now: datetime) -> str:
    """The next thing we need. Moves to the confirm stage once there is something complete to confirm."""
    lang, draft = conv["lang"], conv["draft"]
    if conv["stage"] == "decide":
        return say(lang, "open_" + conv["reason"])
    if draft.get("rto"):
        conv["stage"] = "confirm"
        return say(lang, "confirm_rto", brand=conv["brand"])
    if changing_address(conv):
        for part in ("address", "pincode"):
            if not draft.get(part):
                return say(lang, "ask_" + part)
        if not draft.get("landmark") and not draft.get("no_landmark"):
            draft["asked_landmark"] = True
            return say(lang, "ask_landmark")
    date_and_slot = bool(draft.get("date")) + bool(draft.get("slot"))
    if date_and_slot == 1 or not (date_and_slot or draft.get("address") or draft.get("prepaid")):
        return say(lang, "ask_slot", days=days_text(lang, delivery_days(now.date())))
    conv["stage"] = "confirm"
    return say(lang, "confirm", summary=summary(lang, draft))


def suggestions(conv: dict, now: datetime) -> list[str]:
    """Up to 3 tap-to-reply answers (WhatsApp's limit). A tap is sent as an ordinary message."""
    words, draft = T[conv["lang"]], conv["draft"]
    if conv["status"] != "open" or conv["stage"] == "done":
        return []
    if conv["stage"] in ("decide", "confirm"):
        return [words["yes"], words["no"]]
    if changing_address(conv):
        return [words["tap_no_landmark"]] if draft.get("asked_landmark") else []
    slots = [words[s] for s in SLOT_ENDS]
    if draft.get("date"):
        return slots
    day = words["days"][delivery_days(now.date())[0].weekday()]
    if conv["reason"] == "cod" and not draft.get("prepaid"):
        return [words["tap_pay"], f"{day}, {slots[0]}", f"{day}, {slots[2]}"]
    return [f"{day}, {slot}" for slot in slots]


def writes_for(draft: dict) -> list[tuple[str, dict]]:
    """Address and payment go first, so the driver never gets a new slot with the old address."""
    if draft.get("rto"):
        return [("rto", {"reason": "customer_cancelled"})]
    writes = []
    if draft.get("address"):
        writes.append(("address", {k: draft[k] for k in ("address", "pincode", "landmark") if draft.get(k)}))
    if draft.get("prepaid"):
        writes.append(("prepaid", {"payment_mode": "PREPAID"}))
    if draft.get("date"):
        writes.append(("reattempt", {"date": draft["date"], "slot": draft["slot"]}))
    return writes


def done_text(conv: dict) -> str:
    """What to say once every write is in the TMS."""
    lang, sent = conv["lang"], conv["draft"]["sent"]
    if sent.get("rto"):
        return say(lang, "done_rto", brand=conv["brand"])
    lines = [say(lang, "done", summary=summary(lang, sent))]
    if sent.get("prepaid"):
        lines.append(say(lang, "link"))
    if not sent.get("date"):
        lines.append(say(lang, "offer_slot"))
    return "\n".join(lines)


def close(conv: dict, status: str, reply: str, event: str) -> Step:
    conv["status"] = status
    return Step([say(conv["lang"], reply)], event=event)


def is_useful(f: Facts) -> bool:
    return bool(f.details or f.cancel or f.prepaid or f.same_address)


def step(conv: dict, text: str, f: Facts, now: datetime, serviceable: Callable[[str], bool] = lambda pincode: True) -> Step:
    if f.lang:
        conv["lang"] = brands.language(conv["brand"], f.lang)
    lang, draft = conv["lang"], conv["draft"]

    if f.stop:
        result = close(conv, "opted_out", "stop", "customer opted out")
        result.writes = [("opt_out", {})]
        return result
    if f.abuse and not is_useful(f):
        return close(conv, "refused_chat", "abuse", "closed after abuse")
    if f.human and not is_useful(f):
        return close(conv, "human", "human", "handed to a person")

    before = [say(lang, "money")] if f.money else []
    if draft.get("rto"):
        # We asked "are you sure you want to cancel?", so here "cancel it" is a yes and "don't cancel" is a no.
        f.yes, f.no = (f.yes or f.cancel) and not f.keep, f.keep or (f.no and not f.cancel)
    elif f.cancel and not draft.get("sent", {}).get("rto"):
        conv.update(stage="confirm", draft=kept(draft) | {"rto": True}, confused=0)
        return Step(before + [question(conv, now)], event="customer asked to cancel")

    if draft.pop("asked_landmark", None) and conv["stage"] == "collect" and not f.landmark:
        # The answer to "any landmark?" can be any words at all.
        if f.no or f.yes or is_useful(f):
            draft["no_landmark"] = True
        elif not f.money:
            f.landmark = text.strip()[:60]
        if f.no and not is_useful(f):
            return Step(before + [question(conv, now)], event="no landmark")

    changes = bool(f.details or f.prepaid or f.same_address or f.bad_date or f.bad_pincode)
    if conv["stage"] == "done" and not changes:
        return Step(before or [say(lang, "same")])

    # "Yes, tomorrow evening" repeats what we just asked about, so it still counts as a yes.
    nothing_new = (all(draft.get(k) == v for k, v in f.details.items()) and not f.bad_date and not f.bad_pincode
                   and (not f.prepaid or draft.get("prepaid")))
    if conv["stage"] == "confirm" and nothing_new:
        if f.yes:
            return commit(conv, before)
        if f.no:
            # Back a step: the customer says what to change, or wants the order after all.
            was_rto = draft.pop("rto", None)
            conv.update(stage="collect", confused=0)
            return Step(before + [question(conv, now) if was_rto else say(lang, "ask_change")], event="customer said no")
    if conv["stage"] == "decide" and f.no and not changes:
        conv.update(stage="confirm", draft={"rto": True}, confused=0)
        return Step([question(conv, now)], event="customer does not want the order")

    if changes or (conv["stage"] == "decide" and (f.yes or f.keep)):
        conv.update(stage="collect", confused=0)
        before += apply(conv, f, now, serviceable)
        return Step(before + [question(conv, now)], event="details received: " + (", ".join(f.details) or "other"))
    if before or f.yes or f.keep:
        return Step(before + [question(conv, now)])

    conv["confused"] += 1
    if conv["confused"] >= MAX_CONFUSED:
        return close(conv, "human", "human", "handed to a person: not understood")
    return Step([say(lang, "unknown"), question(conv, now)])


def kept(draft: dict) -> dict:
    return {k: draft[k] for k in ("sent", "address_ok") if k in draft}


def commit(conv: dict, before: list[str]) -> Step:
    draft = conv["draft"]
    writes = writes_for(draft)
    allowed = brands.rules(conv["brand"])["actions"]
    if any(action not in allowed for action, _ in writes):
        return close(conv, "human", "human", "this brand does not allow the agent to do this")
    sent = {k: v for k, v in draft.items() if k != "sent"}
    conv.update(stage="done", confused=0, draft={"sent": sent, "address_ok": True})
    return Step(before, writes, "customer confirmed")


def apply(conv: dict, f: Facts, now: datetime, serviceable: Callable[[str], bool]) -> list[str]:
    """Merge new details into the draft. Returns anything we must tell the customer about them."""
    draft, problems = conv["draft"], []
    draft.pop("rto", None)
    if f.pincode and f.pincode != draft.get("pincode") and not serviceable(f.pincode):
        f.pincode = None
        draft.pop("pincode", None)
        problems.append("bad_pincode")
    if f.address and not f.pincode:
        draft.pop("pincode", None)  # never pair a new address with an old pincode
    draft.update(f.details)
    if f.prepaid:
        draft["prepaid"] = True
    if f.same_address:
        draft["address_ok"] = True
    if f.bad_date:
        draft.pop("date", None)
        problems.append("bad_date")
    if draft.get("slot") == "anytime":
        draft["slot"] = "morning"  # the TMS has three slots; the summary lets the customer object
    too_late = draft.get("date") == now.date().isoformat() and now.hour >= SLOT_ENDS.get(draft.get("slot"), 24)
    if too_late:
        draft.pop("date"), draft.pop("slot")
        problems.append("bad_date")
    return [say(conv["lang"], p) for p in problems]
