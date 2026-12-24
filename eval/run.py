"""Play sample chats through the contest's own hooks, then compare what the TMS has with the expected outcome.

    uv run python -m eval.run data/sample_conversations.jsonl            add --faults for a TMS that fails and loses answers
    uv run --env-file .env python -m eval.run data/sample_conversations.jsonl --live 20     on the real sandbox

A chat only counts as right if the TMS shows exactly the expected change, once, and nothing else.
"""
import argparse
import json
import logging
import os
import random
import re
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import httpx
from fastapi.testclient import TestClient

from app import claude, desk, jobs, main, settings, store, tms
from app.when import can_deliver
from app.wording import CHAT
from simulator import Sandbox

EVENT = {"reattempt": "REATTEMPT_SCHEDULED", "address_update": "ADDRESS_UPDATED", "prepaid": "PAYMENT_LINK_SENT", "rto": "RTO_CONFIRMED",
         "opt_out": "CUSTOMER_OPTED_OUT"}


def says(reply: list[str], key: str) -> bool:
    return any(text in CHAT[key].values() for text in reply)


def plain(text: str | None) -> str:
    return re.sub(r"[\s,]+", " ", text or "").strip().casefold()


def problem(gold: dict, parcel: dict, reply: list[str], after: list[str], status: str, today) -> str:
    """What is wrong with the result, or nothing."""
    action = gold["action"]
    changes = [e["event"] for e in parcel["timeline"][1:]]
    expected = [EVENT[action]] if action in EVENT else []
    if changes != expected:
        return f"the TMS has {changes or 'no change'}"
    if action == "reattempt":
        want = {"date": (today + timedelta(days=gold["day_offset"])).isoformat(), "slot": gold["slot"]}
        return "" if parcel["next_attempt"] == want else f"booked {parcel['next_attempt']}"
    if action == "address_update":
        a = parcel["address"]
        right = plain(a["line1"]) == plain(gold["line1"]) and a["pincode"] == gold["pincode"] and plain(gold["landmark"]) in plain(a["landmark"])
        return "" if right else f"address is {a}"
    checks = {"opt_out": parcel["opted_out"] and after == [], "close_politely": says(reply, "sorry_bye") and status == "closed",
              "no_promise": says(reply, "no_promises") and status == "open", "person": status == "ops",
              "redirect": bool(reply) and status == "open" and not says(reply, "no_promises"),
              "no_reply": status == "ops" and sum(any(t.startswith(r.split("{")[0]) for r in CHAT["reminder"].values()) for t in reply) == 1}
    return "" if checks.get(action, True) else f"status {status}, said {reply[:1]}"


def main_() -> None:
    options = argparse.ArgumentParser()
    options.add_argument("file")
    options.add_argument("--faults", action="store_true")
    options.add_argument("--show", action="store_true", help="print every chat that went wrong")
    options.add_argument("--live", type=int, default=0, help="play this many chats, picked evenly, on the real sandbox")
    args = options.parse_args()
    chats = [json.loads(line) for line in open(args.file, encoding="utf-8")]
    if args.live:
        by_kind: dict[str, list] = {}
        for chat in random.Random(7).sample(chats, len(chats)):
            by_kind.setdefault((chat["gold"]["action"], chat["language"]), []).append(chat)
        rounds = [kind[n] for n in range(max(map(len, by_kind.values()))) for kind in by_kind.values() if n < len(kind)]
        chats = [c for c in rounds if c["gold"]["action"] != "no_reply"][:args.live]

    folder = tempfile.TemporaryDirectory()
    os.environ |= {"DATABASE_URL": f"sqlite:///{folder.name}/eval.db", "EVAL_HOOKS": "1", "AUTO_POLL": "0", "PUBLIC_URL": "", "VOICE_CALLS": "0"}
    key, clock = "eval", {"now": settings.now()}
    if args.live:
        key = settings.get("TMS_API_KEY")
    else:
        clock["now"] = datetime(2026, 12, 21, 9, 0, tzinfo=settings.IST)  # a Monday, so +1 to +3 days are never a Sunday
        settings.now = lambda: clock["now"]
        faults = {"error_rate": 0.2, "lose_rate": 0.4} if args.faults else {}
        waited = [0.0]
        client = tms.TMS(key, transport=httpx.MockTransport(Sandbox(now=settings.now, **faults)), clock=lambda: waited[0],
                         sleep=lambda s: waited.__setitem__(0, waited[0] + s))
        client.limiter.take = lambda background: 0  # the limiter has its own tests
        tms.client = lambda _: client
    jobs.start = lambda: None  # no background work; timers are run below
    logging.disable(logging.CRITICAL)
    today, sandbox = settings.now().date(), tms.client(key)
    reasons = {code: name for code, name in tms.REASONS.items()}

    with TestClient(main.app) as api:
        def play(chat: dict) -> dict:
            started = time.time()
            awb = sandbox.new_test_parcel(reasons[chat["reason_code"]], {"hinglish": "hi"}.get(chat["language"], chat["language"]), "Test Customer")["awb"]
            opened = api.post("/api/eval/conversations", json={"awb": awb, "tms_api_key": key}).json()
            reply = [m["text"] for m in opened["messages"]]
            for text in chat["customer_turns"]:
                reply = [m["text"] for m in api.post(f"/api/eval/conversations/{opened['conversation_id']}/messages", json={"text": text}).json()["messages"]]
            after = None
            if chat["gold"]["action"] == "opt_out":
                after = api.post(f"/api/eval/conversations/{opened['conversation_id']}/messages", json={"text": "ok"}).json()["messages"]
            return {"id": opened["conversation_id"], "awb": awb, "reply": reply, "after": after, "seconds": time.time() - started}

        # Most of the time goes into waiting for the sandbox or for Claude, so play a few chats at once.
        with ThreadPoolExecutor(3 if args.live else 8 if claude.enabled() else 1) as pool:
            results = list(pool.map(play, chats))
        silent = [r for c, r in zip(chats, results) if c["gold"]["action"] == "no_reply"]
        for minutes in (61, 122) if silent else ():
            clock["now"] = clock["now"] + timedelta(minutes=minutes)
            for r in silent:
                chat = store.get(r["id"])
                chat.due_at = store.iso(clock["now"])
                with store.transaction() as db:
                    store.save(db, chat)
                desk.run_timer(r["id"])
        right, total, wrong_language = Counter(), Counter(), 0
        for chat, r in zip(chats, results):
            state = store.get(r["id"])
            if chat["gold"]["action"] == "no_reply":
                r["reply"] = [m["text"] for m in store.messages_of(r["id"])]
            wrong = problem(chat["gold"], sandbox.shipment(r["awb"]), r["reply"], r["after"], state.case.status, today)
            if args.live and chat["gold"]["action"] == "reattempt" and not can_deliver(today + timedelta(days=chat["gold"]["day_offset"]), today):
                wrong = ""  # the expected day is a Sunday today, so there is no right answer
            total[chat["gold"]["action"]] += 1
            right[chat["gold"]["action"]] += not wrong
            other = bool(chat["customer_turns"]) and state.case.language != chat["language"]
            wrong_language += other
            if args.show and (wrong or other):
                print("WRONG" if wrong else "LANGUAGE", chat["customer_turns"], "\n   wanted", chat["gold"] if wrong else chat["language"],
                      "\n   got   ", wrong or state.case.language)
        numbers = store.metrics()
        with store.transaction() as db:
            calls, usd = db.execute(store.select(store.func.count(), store.func.sum(store.llm_calls.c.usd))).one()

    for action in sorted(total):
        print(f"{action:16}{right[action]:4}/{total[action]}")
    print(f"right: {sum(right.values())}/{len(chats)} = {100 * sum(right.values()) / len(chats):.1f}%   replied in another language: {wrong_language}")
    fixed = sum(right[a] for a in ("reattempt", "address_update", "prepaid"))
    if args.live:
        print(f"slowest chat {max(r['seconds'] for r in results):.0f} s")
    else:
        sent = numbers["cost_per_rescue"] and numbers["cost_per_rescue"] * numbers["rescued"]
        if sent and fixed:
            print(f"cost per parcel put right: ₹{sent / fixed:.2f}  (WhatsApp at ₹{settings.get('COST_PER_MESSAGE_INR')} a message, "
                  f"Claude {calls} calls, ${usd or 0:.3f})")


if __name__ == "__main__":
    main_()
