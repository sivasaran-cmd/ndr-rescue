"""Give a running app's console something to show: play the customers of its open chats, using the pilot pack's words.

    uv run python -m eval.fill_console https://your-app.onrender.com

It asks for the console's password, unless OPS_PASSWORD is set. These are replays, not real customers. It answers the chats
that the app started by itself, also those it handed to the team because nobody replied, and leaves one in six silent.
"""
import argparse
import getpass
import json
import random
from concurrent.futures import ThreadPoolExecutor

import httpx

from app import settings, tms

NEXT = {"en": ("tomorrow morning", "yes"), "hinglish": ("kal subah", "haan"), "hi": ("कल सुबह", "हाँ"), "ta": ("நாளை காலை", "ஆம்")}


def main() -> None:
    options = argparse.ArgumentParser()
    options.add_argument("address")
    options.add_argument("--chats", type=int, default=100, help="answer at most this many")
    options.add_argument("--file", default="data/sample_conversations.jsonl")
    args = options.parse_args()
    dice, samples = random.Random(3), {}
    for chat in (json.loads(line) for line in open(args.file, encoding="utf-8")):
        if chat["customer_turns"]:
            samples.setdefault((tms.REASONS[chat["reason_code"]], chat["language"]), []).append(chat)

    with httpx.Client(base_url=args.address.rstrip("/"), timeout=180) as web:
        password = settings.get("OPS_PASSWORD") or getpass.getpass("Password of the console (nothing shows while you type): ")
        if web.post("/api/login", json={"user": settings.get("OPS_USER"), "password": password}).status_code != 200:
            raise SystemExit("The console did not accept this password.")
        waiting = [chat for view in ("open", "ops") for chat in web.get("/api/ops/overview", params={"view": view, "source": "pilot"}).json()["chats"]
                   if view == "open" or chat["note"] == "no reply"]

        def answer(chat: dict) -> str:
            language = "hinglish" if chat["language"] == "hi" and dice.random() < 0.5 else chat["language"]
            choices = samples.get((chat["reason"], language)) or samples.get((chat["reason"], "en"))
            if dice.random() < 1 / 6 or not choices:
                return "silent"
            sample = dice.choice(choices)
            turns = sample["customer_turns"] + (list(NEXT[sample["language"]]) if sample["gold"]["action"] in ("address_update", "prepaid") else [])
            for text in turns:
                web.post(f"/api/chat/{chat['id']}", json={"text": text}).raise_for_status()
            state = web.get(f"/api/ops/chats/{chat['id']}").json()
            return state["outcome"] or state["status"]

        with ThreadPoolExecutor(3) as pool:
            for work in [pool.submit(answer, chat) for chat in waiting[:args.chats]]:
                try:
                    print(work.result(), flush=True)
                except httpx.HTTPError as problem:  # go on with the others
                    print("failed:", type(problem).__name__, flush=True)


if __name__ == "__main__":
    main()
