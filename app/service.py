"""Joins the pieces: reads the TMS, runs the agent, writes outcomes back, keeps the timeline."""
import json
import logging
import statistics
import threading
import uuid
from datetime import datetime, timedelta

from . import agent, brands, config, db, llm, tms_contract, voice
from .safety import phone_hash
from .texts import say
from .tms import TMSRejected, TMSUnavailable, client_for
from .understand import Facts

log = logging.getLogger("ndr")
_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def lock_for(name: str) -> threading.Lock:
    """One lock per conversation, so two quick messages cannot both book a slot."""
    with _locks_guard:
        return _locks.setdefault(name, threading.Lock())


class OptedOut(Exception):
    pass


def start(awb: str, tms_key: str, event: dict | None = None) -> tuple[str, list[str]]:
    """Open the conversation for a shipment, or return the open one if nobody has replied yet."""
    with lock_for("start:" + awb):
        waiting = db.one("""SELECT id FROM conversations c WHERE awb=? AND tms_key=? AND status='open' AND NOT EXISTS
            (SELECT 1 FROM messages m WHERE m.conversation_id=c.id AND m.sender='customer')""", awb, tms_key)
        if waiting:
            sent = db.rows("SELECT text FROM messages WHERE conversation_id=? AND sender='agent' ORDER BY id", waiting["id"])
            return waiting["id"], [m["text"] for m in sent]

        event = event or client_for(tms_key).shipment(awb)
        phone = phone_hash(tms_contract.phone_of(event))
        if phone and db.one("SELECT 1 FROM opt_outs WHERE phone_hash=?", phone):
            if not db.one("SELECT 1 FROM events WHERE awb=? AND type='skipped'", awb):
                db.add_event(awb, None, "skipped", "customer has opted out")
            raise OptedOut(awb)

        brand, reason = event.get("brand") or "online", tms_contract.reason_of(event)
        conv = {"id": uuid.uuid4().hex, "awb": awb, "brand": brand, "reason": reason,
                "name": tms_contract.name_of(event), "order": tms_contract.order_of(event),
                "lang": brands.language(brand, tms_contract.language_of(event)), "stage": agent.first_stage(reason)}
        db.run("""INSERT INTO conversations(id, awb, ndr_id, name, tms_key, phone_hash, brand, reason, lang, stage, status,
                  created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,'open',?,?)""",
               conv["id"], awb, event.get("ndr_id"), conv["name"], tms_key, phone, brand, reason, conv["lang"], conv["stage"],
               db.stamp(), db.stamp())
        db.add_event(awb, conv["id"], "ndr_received", "reason: " + reason)
        replies = agent.opening(conv)
        send(conv, replies)
        return conv["id"], replies


def send(conv: dict, replies: list[str], sender: str = "agent") -> None:
    for text in replies:
        db.add_message(conv["id"], sender, text)
    if replies:
        db.add_event(conv["awb"], conv["id"], "message_sent", f"{len(replies)} from {sender}")


def receive(cid: str, text: str) -> list[str]:
    """Handle one customer message. Returns only after any TMS write has been tried."""
    with lock_for(cid):
        conv = db.get_conversation(cid)
        if not conv:
            raise KeyError(cid)
        db.add_message(cid, "customer", text)
        db.add_event(conv["awb"], cid, "message_received")
        if conv["status"] in ("human", "opted_out"):
            return []  # a person is handling it, or we promised to stay quiet
        now = config.now()
        facts = llm.read(text, conv, now, agent.changing_address(conv))
        if conv["status"] == "refused_chat":
            if not (facts.stop or agent.is_useful(facts)):
                return []
            conv["status"] = "open"  # the angry customer came back with something we can act on
        if conv["status"] == "no_reply":
            conv["status"] = "open"

        replies = act(conv, text, facts, now)
        send(conv, replies)
        return replies


def act(conv: dict, text: str, facts: Facts, now: datetime) -> list[str]:
    """Run the agent on what the customer said or pressed, save, and write to the TMS. Returns the replies."""
    result = agent.step(conv, text, facts, now, client_for(conv["tms_key"]).serviceable)
    log.info("conversation=%s status=%s", conv["id"], conv["status"])  # never the text: it can hold an address
    if result.event:
        db.add_event(conv["awb"], conv["id"], "agent", result.event)
    if conv["status"] == "opted_out" and conv["phone_hash"]:
        db.run("INSERT OR IGNORE INTO opt_outs VALUES (?,?)", conv["phone_hash"], db.stamp())
        # The same person may have other parcels. STOP covers those chats too.
        db.run("UPDATE conversations SET status='opted_out' WHERE phone_hash=? AND status NOT IN ('resolved','rto')",
               conv["phone_hash"])
    db.save_conversation(conv)
    return result.replies + (write_back(conv, result.writes) if result.writes else [])


def write_back(conv: dict, writes: list[tuple[str, dict]]) -> list[str]:
    """Record every write first, then send it. A crash in between leaves a row to finish later."""
    queued = 0
    for action, payload in writes:
        body = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        # A re-attempt and an RTO replace each other, so compare with whichever came last.
        rivals = ("reattempt", "rto") if action in ("reattempt", "rto") else (action, action)
        last = db.one("SELECT * FROM writes WHERE conversation_id=? AND action IN (?,?) ORDER BY seq DESC LIMIT 1",
                      conv["id"], *rivals)
        if last and last["action"] == action and last["payload"] == body and last["status"] != "rejected":
            continue  # same outcome again, so there is nothing to write
        seq = db.one("SELECT COUNT(*) AS n FROM writes WHERE conversation_id=?", conv["id"])["n"] + 1
        db.run("INSERT INTO writes(key, conversation_id, seq, action, payload, status) VALUES (?,?,?,?,?,'pending')",
               f"{conv['id']}-{seq}", conv["id"], seq, action, body)
        queued += 1
    if not queued:
        return [say(conv["lang"], "same")]
    reply = flush(conv, first_try=True)
    return [] if conv["status"] == "opted_out" else [reply]  # the goodbye was the last message


def flush(conv: dict, first_try: bool = False) -> str:
    """Send this conversation's pending writes in order, and return what to tell the customer."""
    for w in db.rows("SELECT * FROM writes WHERE conversation_id=? AND status='pending' ORDER BY seq", conv["id"]):
        try:
            how = client_for(conv["tms_key"]).write(conv["awb"], w["action"], json.loads(w["payload"]), w["key"],
                                                    maybe_sent=not first_try)
        except TMSUnavailable:
            db.add_event(conv["awb"], conv["id"], "tms_pending", f"{w['action']}: will retry")
            return say(conv["lang"], "pending")
        except TMSRejected as e:
            db.run("UPDATE writes SET status='rejected', note=? WHERE key=?", str(e), w["key"])
            db.add_event(conv["awb"], conv["id"], "tms_rejected", f"{w['action']}: {e}")
            # Later writes depend on this one, so stop them all and give it to a person.
            db.run("UPDATE writes SET status='rejected', note='earlier write rejected' "
                   "WHERE conversation_id=? AND status='pending'", conv["id"])
            if conv["status"] != "opted_out":
                conv["status"] = "human"
                db.save_conversation(conv)
            return say(conv["lang"], "human")
        db.run("UPDATE writes SET status='done', note=? WHERE key=?", how, w["key"])
        db.add_event(conv["awb"], conv["id"], "tms_updated", f"{w['action']}: {how}")
    if conv["status"] == "opted_out":
        return ""
    conv["status"] = "rto" if conv["draft"]["sent"].get("rto") else "resolved"
    conv["resolved_at"] = conv["resolved_at"] or db.stamp()
    db.save_conversation(conv)
    return agent.done_text(conv)


def poll_ndrs() -> None:
    """Open a chat for every NDR not seen before. Events come with all we need, so no extra calls."""
    key = config.env("TMS_API_KEY")
    seen = {r["ndr_id"] for r in db.rows("SELECT ndr_id FROM conversations WHERE ndr_id IS NOT NULL")}
    for event in client_for(key).ndr_events():
        if event["ndr_id"] in seen:
            continue
        try:
            start(event["awb"], key, event)
        except OptedOut:
            pass


def tick() -> None:
    """Runs every 30 seconds: finish pending writes, drop dead calls, remind once, call once, then hand to ops."""
    for row in db.rows("SELECT DISTINCT conversation_id AS id FROM writes WHERE status='pending'"):
        with lock_for(row["id"]):
            conv = db.get_conversation(row["id"])
            if not db.one("SELECT 1 FROM writes WHERE conversation_id=? AND status='pending'", row["id"]):
                continue
            reply = flush(conv)
            if reply != say(conv["lang"], "pending") and conv["status"] != "opted_out":
                send(conv, [reply])

    for call in db.rows("SELECT * FROM calls WHERE status IN ('ringing','answered')"):
        limit = timedelta(minutes=1 if call["status"] == "ringing" else 5)
        with lock_for(call["conversation_id"]):
            now_call = latest_call(call["conversation_id"])
            if now_call["status"] == call["status"] and datetime.fromisoformat(now_call["at"]) < config.now() - limit:
                end_call(db.get_conversation(call["conversation_id"]), call, "missed" if call["status"] == "ringing" else "ended")

    remind_before = (config.now() - timedelta(minutes=int(config.env("REMINDER_AFTER_MIN", "60")))).isoformat(timespec="seconds")
    close_before = (config.now() - timedelta(minutes=int(config.env("CLOSE_AFTER_MIN", "60")))).isoformat(timespec="seconds")
    for row in db.rows("SELECT id FROM conversations WHERE status='open' AND updated_at < ?", remind_before):
        with lock_for(row["id"]):
            conv = db.get_conversation(row["id"])
            if conv["status"] != "open" or conv["updated_at"] >= remind_before or conv["stage"] == "done":
                continue
            if not conv["reminded"]:
                conv["reminded"] = 1
                db.save_conversation(conv)
                send(conv, [say(conv["lang"], "reminder", brand=conv["brand"], awb=conv["awb"]), agent.question(conv, config.now())])
            elif conv["updated_at"] < close_before and config.env("VOICE_CALLS") == "1" and not latest_call(conv["id"]) \
                    and voice.can_call_at(config.now()):
                ring(conv, "agent")
            elif conv["updated_at"] < close_before:
                conv["status"] = "no_reply"
                db.save_conversation(conv)
                db.add_event(conv["awb"], conv["id"], "handed_to_ops", "no reply after one reminder")


def latest_call(cid: str) -> dict | None:
    return db.one("SELECT * FROM calls WHERE conversation_id=? ORDER BY id DESC LIMIT 1", cid)


def ring(conv: dict, by: str) -> None:
    """Start a call. The caller holds the conversation's lock."""
    conv["status"] = "open"
    db.save_conversation(conv)
    db.run("INSERT INTO calls(conversation_id, status, at) VALUES (?,'ringing',?)", conv["id"], db.stamp())
    db.add_event(conv["awb"], conv["id"], "call_started", "by " + by)


def end_call(conv: dict, call: dict, status: str) -> None:
    """Close the call. If it settled nothing, the shipment goes to the ops team."""
    db.run("UPDATE calls SET status=? WHERE id=?", status, call["id"])
    db.add_event(conv["awb"], conv["id"], "call_" + status)
    if conv["status"] == "open" and conv["stage"] != "done":
        conv["status"] = "no_reply"
        db.save_conversation(conv)
        db.add_event(conv["awb"], conv["id"], "handed_to_ops", "the call settled nothing")


def call_customer(cid: str) -> None:
    """The console's Call button."""
    with lock_for(cid):
        conv, call = db.get_conversation(cid), latest_call(cid)
        if not conv:
            raise KeyError(cid)
        if conv["status"] not in ("open", "no_reply") or conv["stage"] == "done":
            raise ValueError("this customer does not need a call")
        if call and call["status"] in ("ringing", "answered"):
            raise ValueError("a call is already in progress")
        if not voice.can_call_at(config.now()):
            raise ValueError("calls are only allowed from 09:00 to 21:00")
        ring(conv, "ops")


def press(cid: str, key: str) -> dict:
    """The customer answered, declined, hung up, or pressed a key. Returns what to say next."""
    with lock_for(cid):
        conv, call = db.get_conversation(cid), latest_call(cid)
        if not conv:
            raise KeyError(cid)
        if not call or call["status"] != ("ringing" if key in ("answer", "decline") else "answered"):
            raise ValueError("no call in progress")
        lang, now = voice.spoken_language(conv["lang"]), config.now()
        if key in ("decline", "hangup"):
            end_call(conv, call, "declined" if key == "decline" else "ended")
            return {"say": "", "keys": [], "lang": lang, "ended": True}
        if conv["status"] != "open":  # ops took over, or STOP arrived in the chat, during the call
            end_call(conv, call, "ended")
            return {"say": voice.goodbye(conv), "keys": [], "lang": lang, "ended": True}

        words, keys = voice.menu(conv, now)
        intro = ""
        if key == "answer":
            db.run("UPDATE calls SET status='answered', at=? WHERE id=?", db.stamp(), call["id"])
            db.add_event(conv["awb"], cid, "call_answered")
            intro = voice.say(conv, "hello", brand=conv["brand"])
        elif key not in keys:
            intro = voice.say(conv, "invalid")
        else:
            db.add_event(conv["awb"], cid, "call_key", key)
            replies = act(conv, "", keys[key], now)
            if conv["status"] != "open" or conv["stage"] == "done":
                send(conv, replies)  # the chat keeps a written record of the outcome
                end_call(conv, call, "ended")
                return {"say": voice.goodbye(conv), "keys": [], "lang": lang, "ended": True}
            if keys[key].no:  # start the choices again
                conv["draft"] = agent.kept(conv["draft"])
                db.save_conversation(conv)
            words, keys = voice.menu(conv, now)
        return {"say": f"{intro} {words}".strip(), "keys": sorted(keys), "lang": lang, "ended": False}


def set_human(cid: str, on: bool) -> None:
    with lock_for(cid):
        conv = db.get_conversation(cid)
        if not conv:
            raise KeyError(cid)
        if conv["status"] == "opted_out":
            raise OptedOut(cid)
        conv["status"], conv["confused"] = ("human" if on else "open"), 0
        db.save_conversation(conv)
        db.add_event(conv["awb"], cid, "takeover" if on else "released", "by ops")


def human_reply(cid: str, text: str) -> None:
    with lock_for(cid):
        conv = db.get_conversation(cid)
        if not conv:
            raise KeyError(cid)
        if conv["status"] != "human":
            raise ValueError("take over the conversation first")
        send(conv, [text], sender="ops")


def metrics() -> dict:
    r = db.one("""SELECT COUNT(*) AS contacted, SUM(status IN ('resolved','rto')) AS resolved,
        SUM(status='resolved') AS rescued, SUM(status IN ('human','no_reply')) AS with_ops FROM conversations""")
    minutes = [m["m"] for m in db.rows("""SELECT (julianday(resolved_at)-julianday(created_at))*1440 AS m
        FROM conversations WHERE resolved_at IS NOT NULL""")]
    sent = db.one("SELECT COUNT(*) AS n FROM messages WHERE sender != 'customer'")["n"]
    n, rescued = r["contacted"], r["rescued"] or 0
    claude = (db.one("SELECT SUM(usd) AS usd FROM llm_calls")["usd"] or 0) * float(config.env("INR_PER_USD", "90"))
    total = sent * float(config.env("COST_PER_MESSAGE_INR", "0.15")) + claude
    return {"contacted": n, "resolved": r["resolved"] or 0, "rescued": rescued,
            "rescued_pct": round(100 * rescued / n, 1) if n else 0.0, "with_ops": r["with_ops"] or 0,
            "median_minutes": round(statistics.median(minutes), 1) if minutes else 0.0,
            "cost_per_rescue": round(total / rescued, 2) if rescued else 0.0}
