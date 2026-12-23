# Dellivery NDR Rescue

When a cash-on-delivery order fails, this app opens a WhatsApp-style chat with the customer in their
language, finds out what went wrong, confirms the fix, and writes it back to the transport system (TMS).

## Run it

Needs Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pytest
```

Local demo with a fake TMS that fails on purpose (two terminals):

```bash
uv run uvicorn tests.fake_tms:app --port 9000
```

```bash
TMS_BASE_URL=http://localhost:9000 TMS_API_KEY=demo EVAL_HOOKS=1 OPS_PASSWORD=choose-one uv run uvicorn app.main:app --port 8000
```

Open http://localhost:8000, sign in as `ops`, and start a chat for `AWB000` to `AWB059`.
All settings are listed in `.env.example`. To use a `.env` file, add `--env-file .env` after `uv run`.

To let Claude read messages, set `LLM_PROVIDER=claude` and `ANTHROPIC_API_KEY`. Without them the app uses rules only.

## Feature status

| Item | Status |
|---|---|
| M1 Discovery note | [docs/discovery.md](docs/discovery.md) |
| M2 TMS integration | Retries, backoff, rate limit, pagination and safe writes work against the fake TMS. **Paths and some field names are assumed**, because the sandbox was offline (`app/tms_contract.py`) |
| M3 Conversation agent | English, Hindi, Hinglish, Tamil. All five TMS reasons, pincode check, one reminder, tap-to-reply buttons |
| M4 Write-back and timeline | Works against the fake TMS |
| M5 Ops console | Filters, conversation view, takeover, metrics |
| M6 Safety | Fixed replies, no customer text in logs, STOP recorded here and sent to the TMS. Personal details are masked before anything goes to Claude, and messages that look like an address are never sent |
| G1 Eval harness and cost | Works, see below. The message price is a placeholder |
| G2 Config per brand | `app/brands.py`: languages, allowed actions, a small tone switch. The overrides are examples |
| Bonus: Tamil and Hindi script | Works. Wording needs a native speaker's check |
| Bonus: pincode serviceability | Works against the fake TMS |
| Bonus: voice call | Works on the customer's chat page, in English, Hindi and Tamil. It is not a real phone call (see below) |
| Deployment | Not started |

## The voice call

If a customer ignores the reminder, the app rings them once on their chat page. The call is read out by the browser's
own voice and answered with a keypad. If they don't pick up within a minute, or nothing is settled, ops gets the shipment.

To try it: sign in to the console, open a chat, press **Call customer**, then **Open customer chat**, and answer.

- `VOICE_CALLS=1` turns on automatic calls. The console button works either way.
- Calls only go out from 09:00 to 21:00.
- The page must be open. Reaching a closed phone needs a telephony provider, which could use the same `service.press()`.
- Some devices have no Tamil or Hindi voice. The words are always shown on screen too.

## How accurate is it?

A chat counts as right only if every TMS write and the final state match, with nothing extra.

| Set | Right | What it tells us |
|---|---|---|
| 300 pilot conversations | 300 (100%) | The rules were tuned on these, and only 130 are distinct |
| 48 reworded chats, `eval/paraphrases.jsonl` | 48 (100%) | Was 30 (62.5%) before tuning on them |
| 26 unseen chats, `eval/holdout.jsonl` | **13 (50%)** | Never tuned on. The fairest guess for new wording |

These are the rules alone. They do well on familiar wording and poorly on new wording, which is why Claude now reads
the messages too (`app/llm.py`). **Its score has not been measured yet**: that needs an API key.
We wrote the last two sets ourselves, so they are small and not real customers. Don't tune on the holdout.

Put the pilot pack's files in `data/` (not committed), then:

```bash
uv run python -m eval.run data/sample_conversations.jsonl --faults
```

```bash
uv run python -m eval.run eval/holdout.jsonl --show
```

With Claude (costs money, and prints how much):

```bash
uv run --env-file .env python -m eval.run eval/holdout.jsonl --show
```

## Known gaps

- Address messages are read by rules only, because we never send addresses to Claude.
- The masking catches names from the order and common phone, email and pincode formats. A different name typed by the customer can get through.
- The exchange rate and WhatsApp price in the cost figure are assumptions.
- Slot end times (12:00, 16:00, 20:00) are assumed.
- The TMS key given to the eval hook is stored in the database so that a pending write can be finished later.

## AI usage log

| Date | Tool | Used for | Checked by |
|---|---|---|---|
| 23 Dec 2026 | Claude Code (Claude Opus 5.6) | Voice call, new message wording, reply buttons, and their tests | Automated tests and a browser run by the tool. **Author's own review: to be filled in** |
| 22 Dec 2026 | Claude Code (Claude Opus 5.6) | Claude message reader, its prompt and tests | Tests with a stand-in client. **Author's own review: to be filled in** |
| 21 Dec 2026 | Claude Code (Claude Opus 5.5) | First version of all code, tests, templates and docs | Automated tests and a browser run by the tool. **Author's own review: to be filled in** |
