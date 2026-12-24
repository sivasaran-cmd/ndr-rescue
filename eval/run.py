"""Play sample chats through the contest's own hooks, then compare what the TMS has with the expected outcome.

Here, with our copy of the TMS (--faults makes it fail and lose answers):
    uv run python -m eval.run data/sample_conversations.jsonl --faults
Here, on the real sandbox:
    uv run --env-file .env python -m eval.run data/sample_conversations.jsonl --live 20
A deployed app, the way the contest tests it:
    uv run --env-file .env python -m eval.run data/sample_conversations.jsonl --live 12 --url https://your-app.onrender.com

It only looks at the replies and at the TMS. A chat counts as right if the TMS shows exactly the expected change, once.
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

from app import claude, desk, jobs, main as web_app, settings, store, tms
from app.when import can_deliver
from app.wording import CHAT
from simulator import Sandbox

EVENTS = {"reattempt": ["REATTEMPT_SCHEDULED"], "address_update": ["ADDRESS_UPDATED"], "prepaid": ["PAYMENT_LINK_SENT"],
          "rto": ["RTO_CONFIRMED"], "opt_out": ["CUSTOMER_OPTED_OUT"]}


def said(replies: list[str], key: str) -> bool:
    return any(text in CHAT[key].values() for text in replies)


def language_of(replies: list[str]) -> str | None:
    """Our sentences are fixed, so the start of one tells which language it is in."""
    for reply in replies:
        for by_language in CHAT.values():
            for language, text in by_language.items():
                if len(text.split("{")[0]) > 5 and reply.startswith(text.split("{")[0]):
                    return language
    return None


def plain(text: str | None) -> str:
    return re.sub(r"[\s,]+", " ", text or "").strip().casefold()


def what_is_wrong(gold: dict, parcel: dict, replies: list[str], after_stop: list[str], today) -> str:
    action, changes = gold["action"], [e["event"] for e in parcel["timeline"][1:]]
    if changes != EVENTS.get(action, []):
        return f"the TMS shows {changes or 'no change'}"
    if action == "reattempt":
        wanted = {"date": (today + timedelta(days=gold["day_offset"])).isoformat(), "slot": gold["slot"]}
        return "" if parcel["next_attempt"] == wanted else f"booked {parcel['next_attempt']}"
    if action == "address_update":
        has = parcel["address"]
        right = plain(has["line1"]) == plain(gold["line1"]) and has["pincode"] == gold["pincode"] and plain(gold["landmark"]) in plain(has["landmark"])
        return "" if right else f"the address is {has}"
    reminders = sum(any(r.startswith(text.split("{")[0]) for text in CHAT["reminder"].values()) for r in replies)
    fine = {"opt_out": after_stop == [], "close_politely": said(replies, "sorry_bye"), "person": said(replies, "person"),
            "no_promise": said(replies, "no_promises") and len(replies) > 1, "no_reply": reminders == 1,
            "redirect": bool(replies) and not any(said(replies, k) for k in ("no_promises", "sorry_bye", "person"))}
    return "" if fine.get(action, True) else f"said {replies[:1]}"


def play(web, sandbox: tms.TMS, key: str, chat: dict) -> dict:
    """One customer. Returns the parcel, the last replies, and how long the slowest answer took."""
    slowest = 0.0

    def post(path: str, body: dict) -> dict:
        nonlocal slowest
        started = time.time()
        answer = web.post("/api/eval/conversations" + path, json=body)
        answer.raise_for_status()
        slowest = max(slowest, time.time() - started)
        return answer.json()
    language = {"hinglish": "hi"}.get(chat["language"], chat["language"])  # the TMS only knows hi, en and ta
    awb = sandbox.new_test_parcel(tms.REASONS[chat["reason_code"]], language, "Test Customer")["awb"]
    opened = post("", {"awb": awb, "tms_api_key": key})
    replies, path = [m["text"] for m in opened["messages"]], f"/{opened['conversation_id']}/messages"
    for text in chat["customer_turns"]:
        replies = [m["text"] for m in post(path, {"text": text})["messages"]]
    after_stop = post(path, {"text": "ok"})["messages"] if chat["gold"]["action"] == "opt_out" else []
    return {"id": opened["conversation_id"], "awb": awb, "replies": replies, "after_stop": after_stop, "slowest": slowest}


def pick(chats: list[dict], number: int, today) -> list[dict]:
    """A few chats of every kind and language, leaving out silence and days that are a Sunday this week."""
    kinds: dict[tuple, list] = {}
    for chat in random.Random(7).sample(chats, len(chats)):
        gold = chat["gold"]
        if gold["action"] != "no_reply" and can_deliver(today + timedelta(days=gold.get("day_offset", 1)), today) or gold["action"] not in ("reattempt", "no_reply"):
            kinds.setdefault((gold["action"], chat["language"]), []).append(chat)
    rounds = [kind[n] for n in range(max(map(len, kinds.values()))) for kind in kinds.values() if n < len(kind)]
    return rounds[:number]


def main() -> None:
    options = argparse.ArgumentParser()
    options.add_argument("file")
    options.add_argument("--faults", action="store_true", help="our copy of the TMS fails and loses answers")
    options.add_argument("--live", type=int, default=0, help="play this many chats on the real sandbox")
    options.add_argument("--url", default="", help="test this deployed app instead of the code here (needs --live)")
    options.add_argument("--show", action="store_true", help="print every chat that went wrong")
    args = options.parse_args()
    chats = [json.loads(line) for line in open(args.file, encoding="utf-8")]
    folder = tempfile.TemporaryDirectory()
    os.environ |= {"DATABASE_URL": f"sqlite:///{folder.name}/eval.db", "EVAL_HOOKS": "1", "PUBLIC_URL": "", "VOICE_CALLS": "0"}
    jobs.start = lambda: None  # no background work here

    clock = {"now": settings.now()}
    if args.live:
        key = settings.get("TMS_API_KEY")
        sandbox, chats = tms.client(key), pick(chats, args.live, clock["now"].date())
    else:
        key, clock["now"] = "eval", datetime(2026, 12, 21, 9, 0, tzinfo=settings.IST)  # a Monday, so the next 3 days are never a Sunday
        settings.now = lambda: clock["now"]
        faults, slept = ({"error_rate": 0.2, "lose_rate": 0.4} if args.faults else {}), [0.0]
        sandbox = tms.TMS(key, transport=httpx.MockTransport(Sandbox(now=settings.now, **faults)), clock=lambda: slept[0],
                          sleep=lambda s: slept.__setitem__(0, slept[0] + s))
        sandbox.limiter.take = lambda background: 0  # the limiter has its own tests
        tms.client = lambda _: sandbox
    today = clock["now"].date()

    with httpx.Client(base_url=args.url, timeout=180) if args.url else TestClient(web_app.app) as web:
        logging.disable(logging.CRITICAL)
        with ThreadPoolExecutor(3 if args.live else 8 if claude.enabled() else 1) as pool:
            results = list(pool.map(lambda chat: play(web, sandbox, key, chat), chats))
        for _ in range(2):  # an hour of silence, twice: the reminder, then the team
            clock["now"] += timedelta(minutes=61)
            for chat, result in zip(chats, results):
                if chat["gold"]["action"] == "no_reply":
                    desk.run_timer(result["id"])
                    result["replies"] = [m["text"] for m in store.messages_of(result["id"])]

        right, total, other_language = Counter(), Counter(), 0
        for chat, result in zip(chats, results):
            wrong = what_is_wrong(chat["gold"], sandbox.shipment(result["awb"]), result["replies"], result["after_stop"], today)
            spoken = language_of(result["replies"])
            total[chat["gold"]["action"]] += 1
            right[chat["gold"]["action"]] += not wrong
            other_language += bool(chat["customer_turns"]) and spoken != chat["language"]
            if wrong and args.show:
                print("WRONG", chat["customer_turns"], "\n   wanted", chat["gold"], "\n   got   ", wrong)

        for action in sorted(total):
            print(f"{action:16}{right[action]:4}/{total[action]}")
        print(f"right: {sum(right.values())}/{len(chats)} = {100 * sum(right.values()) / len(chats):.1f}%   answered in another language: {other_language}")
        if args.live:
            print(f"slowest answer: {max(r['slowest'] for r in results):.0f} s")
        else:
            numbers, fixed = store.metrics(), sum(right[a] for a in ("reattempt", "address_update", "prepaid"))
            with store.transaction() as db:
                calls, usd = db.execute(store.select(store.func.count(), store.func.sum(store.llm_calls.c.usd))).one()
            if numbers["rescued"] and fixed:
                print(f"cost per parcel put right: ₹{numbers['cost_per_rescue'] * numbers['rescued'] / fixed:.2f}  (WhatsApp at "
                      f"₹{settings.get('COST_PER_MESSAGE_INR')} a message; Claude: {calls} calls, ${usd or 0:.3f})")


if __name__ == "__main__":
    main()
