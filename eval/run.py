"""Play sample conversations against the agent and compare what reaches the TMS with the gold outcome.

uv run python -m eval.run data/sample_conversations.jsonl [--faults] [--show]
Outcome accuracy counts a chat as right only if every write and the final state match, with no extra writes.
"""
import json
import os
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from app import config, db, llm, service
from app.texts import T
from tests import fake_tms
from tests.harness import client_for

MONDAY = datetime(2026, 12, 21, 9, 0, tzinfo=config.IST)  # so +1 and +2 days are never a Sunday
LANG = {"en": "en", "hi": "hi", "hinglish": "hi", "ta": "ta"}  # the TMS only knows hi, en and ta


def expected_writes(gold: dict) -> list[tuple[str, dict]]:
    action = gold["action"]
    if action == "address_update":
        return [("address", {k: gold[k] for k in ("line1", "landmark", "pincode")})]
    if action == "reattempt":
        day = (MONDAY + timedelta(days=gold["day_offset"])).date().isoformat()
        return [("reattempt", {"date": day, "slot": gold["slot"]})]
    return {"prepaid": [("payment-mode", {"payment_mode": "PREPAID"})], "rto": [("rto", {"reason": "customer_cancelled"})],
            "opt_out": [("opt-out", {})]}.get(action, [])


def state_is_right(action: str, conv: dict, said: list[str]) -> bool:
    if action == "no_reply":
        reminders = [t for t in said if any(t.startswith(T[l]["reminder"].split("{")[0]) for l in T)]
        return conv["status"] == "no_reply" and len(reminders) == 1
    if action == "no_promise":
        return conv["status"] == "open" and any(T[l]["money"] in said for l in T)
    if action == "redirect":
        return conv["status"] == "open" and any(T[l]["unknown"] in said for l in T)
    return conv["status"] == {"close_politely": "refused_chat", "opt_out": "opted_out", "rto": "rto"}.get(action, "resolved")


def main() -> None:
    chats = [json.loads(line) for line in open(sys.argv[1], encoding="utf-8")]
    faults = dict(fail_rate=0.15, lose_rate=0.3) if "--faults" in sys.argv else {}
    fake = fake_tms.make(count=0, **faults)
    clock = {"now": MONDAY}
    config.now = lambda: clock["now"]
    client = client_for(fake)
    service.client_for = lambda key: client
    right, total, wrong_language, sent = Counter(), Counter(), 0, 0

    with tempfile.TemporaryDirectory() as folder:
        os.environ["DB_PATH"] = folder + "/eval.db"
        db.init()
        def play(item) -> str:
            n, chat = item
            awb = f"EVAL{n}"
            fake.state.shipments[awb] = {
                "ndr_id": awb, "awb": awb, "brand": chat["brand"], "status": "NDR", "reason_code": chat["reason_code"],
                "courier_remark": "", "payment_mode": "COD", "address": {},
                "customer": {"phone": f"9{n:09}", "preferred_language": LANG[chat["language"]]}}
            cid, _ = service.start(awb, "k")
            for text in chat["customer_turns"]:
                service.receive(cid, text)
            return cid

        def score(n: int, chat: dict, cid: str) -> None:
            nonlocal wrong_language, sent
            gold, conv = chat["gold"], db.get_conversation(cid)
            said = [m["text"] for m in db.rows("SELECT text FROM messages WHERE conversation_id=? AND sender='agent'", cid)]
            wrote = [(a, b) for w, a, b in fake.state.applied if w == f"EVAL{n}"]
            ok = wrote == expected_writes(gold) and state_is_right(gold["action"], conv, said)
            sent += len(said)
            total[gold["action"]] += 1
            right[gold["action"]] += ok
            wrong_language += bool(chat["customer_turns"]) and conv["lang"] != chat["language"]
            if "--show" in sys.argv and chat["customer_turns"] and conv["lang"] != chat["language"]:
                print("LANGUAGE", chat["customer_turns"], "want", chat["language"], "got", conv["lang"])
            if not ok and "--show" in sys.argv:
                print("WRONG", chat["customer_turns"], "\n  want", gold, "\n  got ", conv["status"], wrote)

        # Chats don't affect each other, so with Claude on, play several at once: most of the time is waiting.
        with ThreadPoolExecutor(8 if llm.enabled() else 1) as pool:
            ids = list(pool.map(play, enumerate(chats)))
        service.tick()  # finish anything a fault left pending
        silent = [c["gold"]["action"] == "no_reply" for c in chats]
        for n, chat in enumerate(chats):
            if not silent[n]:
                score(n, chat, ids[n])
        for hours in (2, 4, 6):  # only now move the clock, which reminds and closes the silent chats
            clock["now"] = MONDAY + timedelta(hours=hours)
            service.tick()
        for n, chat in enumerate(chats):
            if silent[n]:
                score(n, chat, ids[n])
        calls = db.one("SELECT COUNT(*) AS n, COALESCE(SUM(usd), 0) AS usd FROM llm_calls")

    for action in sorted(total):
        print(f"{action:16}{right[action]:4}/{total[action]}")
    rescued = sum(right[a] for a in ("reattempt", "address_update", "prepaid"))
    rate = float(config.env("COST_PER_MESSAGE_INR", "0.15"))
    print(f"outcome accuracy {sum(right.values())}/{len(chats)} = {100 * sum(right.values()) / len(chats):.1f}%")
    print(f"replied in the wrong language: {wrong_language}")
    claude = calls["usd"] * float(config.env("INR_PER_USD", "90"))
    print(f"Claude calls {calls['n']}, cost ${calls['usd']:.4f}")
    print(f"cost per rescued shipment ₹{(sent * rate + claude) / max(rescued, 1):.2f}: "
          f"{sent} messages at an assumed ₹{rate}, plus Claude ₹{claude:.2f}")


if __name__ == "__main__":
    main()
