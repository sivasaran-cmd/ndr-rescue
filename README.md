# Dellivery NDR Rescue

When a cash-on-delivery parcel can't be delivered, this agent chats with the customer in their own language, finds out
what went wrong, reads the fix back to them, and saves it in Dellivery's transport system (TMS). The NDR desk watches
every chat in a console and can step in at any time.

- **Live link:** https://ndr-rescue-c6re.onrender.com
- **Test login:** name `ops`. The login page shows the password

## Try it

1. Sign in, and press **New test parcel**. Choose why the delivery failed and the customer's language.
2. In the parcel panel, press **Open as the customer** and answer the agent. You can type or tap.
3. Back in the console, press **Check the TMS** to see what the TMS now has.
4. Try **Call customer**, **Take over**, or write STOP as the customer.

## Run it on your machine

You need Python 3.12 or newer and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
```

```bash
cp .env.example .env
```

Fill in `TMS_API_KEY` (the file says how to get one) and `OPS_PASSWORD`, then:

```bash
uv run --env-file .env uvicorn app.main:app --port 8000
```

Open http://localhost:8000. Without a sandbox key, start our local copy of the TMS and set `TMS_BASE_URL=http://localhost:9100`
and `TMS_API_KEY=anything`:

```bash
uv run uvicorn simulator:serve --factory --port 9100
```

## What works

| Item | Status |
|---|---|
| M1 Discovery note | [docs/discovery.md](docs/discovery.md) |
| M2 TMS integration | Retries, rate limit, paging, safe writes and polling, checked against the real sandbox. The webhook registers itself when the app starts, and `/health` counts its messages |
| M3 Conversation agent | Five failure reasons, four languages, slot, address, landmark, pincode check, prepaid, return, one reminder |
| M4 Write-back and timeline | Every change is confirmed first and saved once. One timeline per parcel, next to the TMS's own |
| M5 Console | Queues, filters, chat, takeover, booking for the customer, and the metrics from the brief |
| M6 Safety | Fixed sentences only, personal details masked for AI and kept out of logs, STOP saved here and in the TMS |
| G1 Evaluation and cost | See below |
| G2 Settings per brand | [app/brands.py](app/brands.py): languages, allowed actions, tone. The two overrides are examples |
| Bonus: voice call | On the customer's chat page, in English, Hindi and Tamil, answered with a keypad |
| Bonus: pincode check, Tamil and Hindi script | Work |
| Deployment | On Render in Singapore with a Neon database (`render.yaml`). The app keeps itself awake, but the first page after a restart can take a minute |

## How well it understands customers

A chat counts as right only if the TMS ends up with exactly the expected change, once, and nothing else.

| Chats | Right | What it tells us |
|---|---|---|
| 300 pilot chats | 300 | Also with a TMS that fails 20% of calls and loses 40% of its answers. The rules were tuned on these |
| 38 pilot chats on the real sandbox | 38 | The integration works, not only our copy of the TMS. 14 of them went over the web, like the contest's tests |
| 18 pilot chats on the live link | 18 | Played from outside through the contest's test hooks, 6 of them STOP. The slowest answer took 1 second |
| 74 reworded chats | 74 | Written by us, then tuned on |
| **65 unseen chats** | **56 (86%)** | Written by us before the rules existed, and never tuned on. The fairest guess for new wording |

These are the rules alone. Claude can read the messages as well (`LLM_PROVIDER=claude`), but **that has not been measured yet**.
The first version of this project got 34 of the 65 unseen chats right.

```bash
uv run python -m eval.run eval/chats/unseen.jsonl
```

```bash
uv run python -m eval.run data/sample_conversations.jsonl --faults --show
```

```bash
uv run --env-file .env python -m eval.run data/sample_conversations.jsonl --live 20
```

The pilot pack is not in this repository. Put its files in `data/`.

**Cost:** about ₹1 for each parcel put right in the 300 pilot chats, without Claude. This counts every message at ₹0.145, the
higher of two published WhatsApp rates for India. Check Meta's rate card before giving finance a number.

## Tests

```bash
uv run pytest -n 4
```

They use a local copy of the TMS that fails on purpose. To check that the copy still behaves like the real sandbox:

```bash
uv run --env-file .env pytest -m live
```

## Deploy

Free on Render (app) and Neon (database), until at least 31 January.

1. **Neon:** create a project in the Singapore region and copy its direct connection string (without "-pooler").
2. **Render:** New > Blueprint, and choose this repository. Render reads `render.yaml` and asks for:
   - `DATABASE_URL`: the string from Neon
   - `TMS_API_KEY`: your sandbox key
   - `OPS_PASSWORD`: the password for the console. The login page shows it to visitors, so don't reuse one of yours
3. Test it the way the contest does. This uses `TMS_API_KEY` from `.env`:

```bash
uv run --env-file .env python -m eval.run data/sample_conversations.jsonl --live 12 --url https://your-app.onrender.com --show
```

4. The app starts chats for up to 60 failed deliveries by itself. Replay pilot customers on them, so the console has something
   to show. These are not real customers:

```bash
uv run python -m eval.fill_console https://your-app.onrender.com
```

To let Claude read messages, first run `eval/run.py` with a key on your machine. If it beats the rules on the unseen chats, set
`LLM_PROVIDER=claude` and `ANTHROPIC_API_KEY` in Render.

## Known gaps

- Claude's reading has never run against the real model. It is switched off until it has been measured.
- The chat is a web page, not WhatsApp, and the call rings on that page, not on a phone.
- Address messages are read by rules only, because we never send an address to an AI service.
- Names are masked when they match the order. Another name the customer types can get through.
- The hours of the delivery slots are assumed (see the questions in the discovery note).
- The app runs as one process. More than one would need shared locks and a shared call counter.

## AI usage log

| Date | Tool | Used for | Checked by |
|---|---|---|---|
| 21 to 23 Dec 2026 | Claude Code (Opus 5.5, Opus 5.6) | First version (this repository's first commit), replaced on 24 December after the TMS sandbox moved | Automated tests, browser runs |
| 24 Dec 2026 | Claude Code (Opus 5.6) | This version: design, code, translations, tests and docs | Automated tests, the real sandbox, browser runs. **Author's own review: to be filled in** |
