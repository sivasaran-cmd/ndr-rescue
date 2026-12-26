"""Runs the conversations: reads the TMS, asks the rules what to do, saves it, and sends outcomes back.

The order matters. What the customer confirmed is written to our database first and sent to the TMS second.
If we crash in between, the chat's timer finds it and finishes the job, with the same idempotency key.
"""
import logging
import threading
import uuid
from datetime import datetime, timedelta

from . import brands, claude, flow, privacy, reader, settings, store, tms, voice
from .flow import Case, Step
from .store import Chat

log = logging.getLogger("ndr")
touched = threading.Event()  # set when a timer may have changed, so the background job looks again
_locks: dict[str, threading.Lock] = {}


class NotFound(Exception):
    pass


class NotNow(Exception):
    """The request makes no sense in the chat's current state. The text is shown in the console."""


def lock(name: str) -> threading.Lock:
    """One at a time per chat, so two quick messages can never both book a slot."""
    return _locks.setdefault(name, threading.Lock())


def _get(chat_id: str) -> Chat:
    chat = store.get(chat_id)
    if not chat:
        raise NotFound(chat_id)
    return chat


# Starting

def start(key: str, awb: str, source: str, event: dict | None = None) -> tuple[str, list[str]]:
    """Open a chat about one failed delivery. Returns its id and the first messages."""
    tenant = store.tenant_of(key)
    with lock(f"{tenant}:{awb}"):
        earlier = store.open_chats(tenant, awb)
        for chat in earlier:
            said = store.messages_of(chat.id)
            if all(m["sender"] == "agent" for m in said):
                return chat.id, [m["text"] for m in said]  # asked twice, before the customer said anything

        event = event or tms.client(key).ndr(awb)
        parcel, phone, now = tms.parcel_of(event), tms.phone_of(event), settings.now()
        case = Case(parcel, brands.first_language(parcel["brand"], parcel["language"], parcel["city"]))
        chat = Chat(uuid.uuid4().hex, tenant, source, case, privacy.phone_hash(phone), privacy.phone_hint(phone))
        if store.has_opted_out(chat):
            case.status, case.note = "opted_out", "had already opted out"
        elif event.get("status") == "closed":
            flow.already_settled(case, tms.client(key).shipment(awb))
        texts = [] if case.status == "opted_out" else flow.start(case, now)
        _schedule(chat, now)
        with store.transaction() as db:
            store.remember_key(db, key)
            store.add(db, chat)
            store.log(db, chat, "ndr_received", f"{parcel['reason']}: {parcel['remark']}")
            if case.status == "opted_out":
                store.log(db, chat, "not_contacted", case.note)
            store.say(db, chat, "agent", texts)
    for old in earlier:
        _replace(old.id)
    touched.set()
    return chat.id, texts


def _replace(chat_id: str) -> None:
    with lock(chat_id):
        chat = _get(chat_id)
        if chat.case.status == "open":
            chat.case.status, chat.case.note = "closed", "replaced by a newer chat"
            _save(chat)


def new_test_parcel(reason: str, language: str, name: str) -> str:
    """Ask the sandbox for a fresh failed delivery, and start its chat."""
    key = settings.get("TMS_API_KEY")
    event = tms.client(key).new_test_parcel(reason, language, name)
    return start(key, event["awb"], "test", event)[0]


# Messages

def receive(chat_id: str, text: str) -> list[str]:
    """Handle one customer message. Returns the replies, after any change has been sent to the TMS."""
    with lock(chat_id):
        chat, now = _get(chat_id), settings.now()
        case = chat.case
        with store.transaction() as db:
            store.say(db, chat, "customer", [text])
        if case.status == "opted_out":
            return []  # we promised to be quiet
        if chat.held:
            if not reader.read(text, now).stop:
                return []  # a person is answering
            chat.held = False  # STOP counts for the team too
        facts = claude.read(text, chat_id, case, now)
        if case.status in ("ops", "closed"):
            # Nobody has taken over yet, so the agent carries on if there is something it can do.
            if not (facts.useful or facts.stop or (facts.person and case.status == "closed")):
                return []
            case.status, case.note = "done" if case.outcome else "open", ""
        client = tms.client(store.key_of(chat.tenant))
        return _act(chat, flow.respond(case, facts, now, client.delivers_to), now)


def _act(chat: Chat, step: Step, now: datetime, in_call: bool = False) -> list[str]:
    """Save what the rules decided, in one go. Then send the changes."""
    # Never the message, and only the start of the id: the whole id would open the customer's chat.
    log.info("chat=%s status=%s asked=%s", chat.id[:8], chat.case.status, chat.case.asked)
    with store.transaction() as db:
        if step.event:
            store.log(db, chat, "agent", step.event)
        if step.changes:
            store.queue(db, chat, step.changes)
            chat.next_step, chat.due_at = "resend", store.iso(now + timedelta(minutes=2))  # in case we crash before the end
        else:
            _schedule(chat, now)
        if chat.case.status == "opted_out":
            store.opt_out(db, chat)
        if not in_call:
            store.say(db, chat, "agent", step.say)
        store.save(db, chat)
    touched.set()
    return step.say + (_send(chat) if step.changes else [])


# Sending changes to the TMS

def _send(chat: Chat, again: bool = False) -> list[str]:
    """Send everything the customer confirmed, in order. Returns what to tell them."""
    case, client = chat.case, tms.client(store.key_of(chat.tenant))
    shipment, refusal = {}, ""
    for change in store.waiting(chat.id):
        if refusal and change.action != "opt_out":  # it belongs to the change that was refused. A STOP always goes through
            with store.transaction() as db:
                store.settle(db, change.id, "dropped", refusal)
            continue
        store.count_try(change.id)
        try:
            shipment, how = _send_one(client, chat.awb, change)
        except tms.Unreachable:
            pause = min(2 ** change.tries, 15)
            texts = [] if again or case.status == "opted_out" else flow.not_saved_yet(case)
            chat.next_step, chat.due_at = "resend", store.iso(settings.now() + timedelta(minutes=pause))
            _save(chat, texts, "tms_waiting", f"{_describe(change)}: no answer, trying again in {pause} min", keep_timer=True)
            return texts
        except tms.Refused as problem:
            refusal = problem.code
            with store.transaction() as db:
                store.settle(db, change.id, "refused", refusal)
                store.log(db, chat, "tms_refused", f"{_describe(change)}: {refusal}")
            continue
        flow.stored(case, change.action, change.details)
        with store.transaction() as db:
            store.settle(db, change.id, "done", how)
            store.log(db, chat, "tms_saved", f"{_describe(change)}: {how}")
            store.save(db, chat)
    now = settings.now()
    if case.status == "opted_out":
        case.sending, texts = {}, []  # we promised not to write again, whatever became of the rest
    else:
        texts = flow.refused(case, refusal, now) if refusal else flow.confirmed(case, shipment, now)
    chat.next_step = ""
    _save(chat, texts)
    return texts


def _send_one(client: tms.TMS, awb: str, change) -> tuple[dict, str]:
    if change.tries:  # an earlier run may have got through, so look before sending again
        shipment = client.shipment(awb)
        if tms.shows(shipment, change.action, change.details):
            return shipment, "found in the TMS when we looked again"
    shipment, repeated = client.write(awb, change.action, change.details, key=change.id)
    if not tms.shows(shipment, change.action, change.details):
        raise tms.Refused(200, "TMS_SHOWS_SOMETHING_ELSE")
    return shipment, "saved on a retry, not twice" if repeated else "saved"


def _describe(change) -> str:
    d = change.details
    return {"reattempt": f"new slot {d.get('date')} {d.get('slot')}", "address": "new address", "prepaid": "switch to prepaid",
            "return": "return to the brand", "opt_out": "opt-out"}[change.action]


# The one timer of each chat

def _schedule(chat: Chat, now: datetime) -> None:
    """What happens next if the customer stays silent: one reminder, one call, then the team."""
    case = chat.case
    if case.sending and chat.next_step == "resend":
        return  # the TMS still has to get what the customer confirmed, and that comes first
    if chat.held or case.status != "open":
        chat.next_step, chat.due_at = "", None
        return
    calls = settings.on("VOICE_CALLS") and not case.called
    chat.next_step = "remind" if not case.reminded else "call" if calls else "hand_over"
    chat.due_at = store.iso(now + timedelta(minutes=int(settings.get("REMIND_AFTER_MIN"))))


def _save(chat: Chat, texts: list[str] = (), kind: str = "", detail: str = "", keep_timer: bool = False) -> None:
    if not keep_timer:
        _schedule(chat, settings.now())
    with store.transaction() as db:
        if kind:
            store.log(db, chat, kind, detail)
        store.say(db, chat, "agent", list(texts))
        store.save(db, chat)
    touched.set()


def run_timer(chat_id: str) -> None:
    chat_lock = lock(chat_id)
    if not chat_lock.acquire(blocking=False):
        return  # the customer is writing right now. The job looks again in half a minute, and other chats don't wait
    try:
        chat, now = _get(chat_id), settings.now()
        if not chat.next_step or chat.due_at > store.iso(now):
            return  # the customer wrote in the meantime
        step = chat.next_step
        if step in ("remind", "call") and store.has_opted_out(chat):  # they may have said STOP about another parcel just now
            chat.case.status, chat.case.note = "opted_out", "opted out in another chat"
            _save(chat)
        elif step == "resend":
            _send(chat, again=True)
        elif step == "remind":
            _save(chat, flow.remind(chat.case, now), "reminder", "no reply so far")
        elif step == "call" and voice.may_call_at(now):
            _ring(chat, "the agent")
        elif step == "hang_up":
            _end_call(chat, "missed" if chat.call == "ringing" else "dropped")
        else:
            _to_team(chat, "no reply")
    finally:
        chat_lock.release()


def _to_team(chat: Chat, note: str) -> None:
    chat.case.status, chat.case.note = "ops", note
    _save(chat, kind="handed_over", detail=note)


# Voice calls

def call(chat_id: str) -> None:
    """The console's Call button. A person decided this, so there are no quiet hours."""
    with lock(chat_id):
        chat = _get(chat_id)
        if chat.call in ("ringing", "live"):
            raise NotNow("A call is already in progress.")
        if chat.held or chat.case.status not in ("open", "ops"):
            raise NotNow("This customer does not need a call.")
        chat.case.status, chat.case.note = "open", ""
        _ring(chat, "the team")


def _ring(chat: Chat, by: str) -> None:
    chat.case.called, chat.call = True, "ringing"
    chat.next_step, chat.due_at = "hang_up", store.iso(settings.now() + timedelta(minutes=1))
    _save(chat, kind="call_started", detail=f"by {by}", keep_timer=True)


def _end_call(chat: Chat, how: str) -> None:
    chat.call = "over"
    if chat.case.status == "open" and not chat.case.sending:
        chat.case.status, chat.case.note = "ops", "no reply" if how in ("missed", "declined") else "the call settled nothing"
    _save(chat, kind=f"call_{how}", keep_timer=bool(chat.case.sending))


def press(chat_id: str, key: str) -> dict:
    """The customer answered, declined, hung up or pressed a key. Returns what the caller says next."""
    with lock(chat_id):
        chat, now = _get(chat_id), settings.now()
        case = chat.case
        if chat.call != ("ringing" if key in ("answer", "decline") else "live"):
            raise NotNow("There is no call to answer.")

        def reply(text: str, keys: dict = {}, over: bool = False) -> dict:
            return {"say": text, "keys": sorted(keys), "language": voice.spoken_language(case), "over": over}
        if key in ("decline", "hangup"):
            _end_call(chat, "declined" if key == "decline" else "ended")
            return reply("", over=True)
        if chat.held or case.status != "open":  # the team took over, or STOP came in by chat, during the call
            _end_call(chat, "ended")
            return reply(voice.goodbye(case), over=True)

        words, keys = voice.menu(case, now)
        if key == "answer":
            chat.call, intro = "live", voice.say(case, "hello", brand=case.brand)
        elif key not in keys:
            intro = voice.say(case, "wrong_key")
        else:
            step = flow.respond(case, keys[key], now)
            _act(chat, step, now, in_call=True)
            if case.status != "open" or case.sending:
                _end_call(chat, "ended")
                return reply(voice.goodbye(case), over=True)
            intro = voice.say(case, "saved") if step.changes else ""
            words, keys = voice.menu(case, now)
        chat.next_step, chat.due_at = "hang_up", store.iso(now + timedelta(minutes=5))
        _save(chat, kind="call_answered" if key == "answer" else "call_key", detail="" if key == "answer" else key, keep_timer=True)
        return reply(f"{intro} {words}".strip(), keys)


# What the team can do

def take_over(chat_id: str) -> None:
    with lock(chat_id):
        chat = _get(chat_id)
        if chat.case.status == "opted_out":
            raise NotNow("This customer has opted out. Nobody may message them.")
        chat.held, chat.case.status, chat.case.note = True, "ops", "a person is helping"
        _save(chat, kind="taken_over")


def release(chat_id: str) -> None:
    with lock(chat_id):
        chat = _get(chat_id)
        if chat.case.status != "ops":
            raise NotNow("The agent already has this chat.")
        chat.held, chat.case.status, chat.case.note = False, "done" if chat.case.outcome else "open", ""
        _save(chat, kind="given_back", detail="the agent answers again")


def reply(chat_id: str, text: str) -> None:
    with lock(chat_id):
        chat = _get(chat_id)
        if not chat.held:
            raise NotNow("Take over the chat first, so the agent stops answering.")
        with store.transaction() as db:
            store.say(db, chat, "ops", [text])
            store.save(db, chat)


def finish(chat_id: str) -> None:
    """The team is done with it, for example after a phone call that changed nothing."""
    with lock(chat_id):
        chat = _get(chat_id)
        if chat.case.status != "ops":
            raise NotNow("Only chats that wait for the team can be closed here.")
        chat.held, chat.case.status, chat.case.note = False, "done" if chat.case.outcome else "closed", "closed by the team"
        _save(chat, kind="closed", detail="by the team")


def settle(chat_id: str, plan: dict) -> None:
    """The team agreed something with the customer. It takes the same safe road to the TMS."""
    with lock(chat_id):
        chat, now = _get(chat_id), settings.now()
        _not_a_test(chat)
        if not chat.held:
            raise NotNow("Take over the chat first.")
        chat.held, chat.case.status, chat.case.note = False, "open", ""
        _act(chat, flow.settled_by_team(chat.case, plan), now)


def tms_view(chat_id: str) -> dict:
    """What the TMS itself says about this parcel right now."""
    chat = _get(chat_id)
    _not_a_test(chat)
    return tms.client(store.key_of(chat.tenant)).shipment(chat.awb)


def _not_a_test(chat: Chat) -> None:
    """Automated tests bring their own TMS key. Visitors of the console must not use it."""
    if chat.source == "hook":
        raise NotNow("This parcel belongs to an automated test. It can only be changed through its chat.")
