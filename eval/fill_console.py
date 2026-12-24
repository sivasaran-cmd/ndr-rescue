"""Fill a running app's console by replaying pilot chats on sandbox parcels, so there is something to look at.

    uv run python -m eval.fill_console http://localhost:8000 --chats 24

These are replays, not real customers. It signs in with OPS_USER and OPS_PASSWORD.
"""
import argparse
import json
import random
from concurrent.futures import ThreadPoolExecutor

import httpx

from app import settings, tms

NAMES = ["Kavya Sharma", "Rohit Verma", "Meena Raj", "Imran Khan", "Divya Pillai", "Arjun Rao", "Sunita Devi", "Karthik Iyer", "Pooja Singh",
         "Vikram Mishra", "Lakshmi Krishnan", "Anjali Gupta", "Suresh Kumar", "Priya Nair", "Rahul Yadav", "Fathima Begum"]


def main() -> None:
    options = argparse.ArgumentParser()
    options.add_argument("address")
    options.add_argument("--chats", type=int, default=24)
    options.add_argument("--file", default="data/sample_conversations.jsonl")
    args = options.parse_args()
    chats = [json.loads(line) for line in open(args.file, encoding="utf-8")]
    dice = random.Random(3)
    dice.shuffle(chats)
    with httpx.Client(base_url=args.address.rstrip("/"), timeout=180) as web:
        web.post("/api/login", json={"user": settings.get("OPS_USER"), "password": settings.get("OPS_PASSWORD")}).raise_for_status()

        def replay(numbered) -> str:
            n, chat = numbered
            made = web.post("/api/ops/test-parcel", json={"reason": tms.REASONS[chat["reason_code"]], "language": chat["language"],
                                                          "name": NAMES[n % len(NAMES)]})
            if made.is_error:
                return f"not created: {made.text}"
            chat_id = made.json()["id"]
            turns = chat["customer_turns"]
            if chat["gold"]["action"] in ("address_update", "prepaid"):
                turns = turns + [{"en": "tomorrow morning", "hinglish": "kal subah", "hi": "कल सुबह", "ta": "நாளை காலை"}[chat["language"]],
                                 {"en": "yes", "hinglish": "haan", "hi": "हाँ", "ta": "ஆம்"}[chat["language"]]]
            for text in turns:
                web.post(f"/api/chat/{chat_id}", json={"text": text}).raise_for_status()
            state = web.get(f"/api/ops/chats/{chat_id}").json()
            return f"{chat['gold']['action']:15} -> {state['status']} {state['outcome']}"

        with ThreadPoolExecutor(3) as pool:
            for work in [pool.submit(replay, numbered) for numbered in enumerate(chats[:args.chats])]:
                try:
                    print(work.result(), flush=True)
                except httpx.HTTPError as problem:  # go on with the others
                    print("failed:", type(problem).__name__, flush=True)


if __name__ == "__main__":
    main()
