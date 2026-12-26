# Architecture

```mermaid
flowchart LR
  TMS[Dellivery TMS] -- failed deliveries --> jobs[jobs.py<br>polling, webhook, timers]
  hooks[Contest test hooks] --> main[main.py<br>web layer]
  chat[Customer chat and call] --> main
  console[Team console] --> main
  jobs --> desk[desk.py<br>runs each chat]
  main --> desk
  desk --> reader[reader.py<br>understands a message]
  reader -. optional .-> claude[Claude]
  desk --> flow[flow.py<br>decides what to do]
  desk --> store[(store.py<br>database)]
  desk -- confirmed changes --> tms[tms.py] --> TMS
```

## One message, step by step

A customer writes "kal shaam" (tomorrow evening).

1. `main.py` receives it and calls `desk.receive()`. Each chat has a lock, so two quick messages can't overlap.
2. `reader.py` turns the text into facts: day = tomorrow, time = evening, language = Hinglish.
3. `flow.py` puts the facts into the plan, sees that the plan is complete, and asks "Is this correct?".
4. The customer writes "haan". `flow.py` knows it last asked for a confirmation, so this yes means: do it.
5. `desk.py` writes the change to our database, then sends it to the TMS with that change's own key.
6. When the TMS has it, the customer is told "Done", and the chat counts as rescued.

## Files

| File | Job |
|---|---|
| `main.py` | Web addresses, login, error messages |
| `desk.py` | Runs a chat: reads, decides, saves, sends. Also calls, timers and takeover |
| `flow.py` | The conversation rules. No database and no network |
| `reader.py` | One message in, facts out. Uses `words.py` (spelling), `phrases.py` (what customers say), `when.py` (days and times), `where.py` (addresses) |
| `claude.py` | Asks Claude for a better reading, when that is useful and allowed |
| `wording.py` | Every sentence the agent can say, in all languages |
| `voice.py` | What the caller says, and what each key means |
| `brands.py` | What each brand allows |
| `tms.py` | How to talk to the TMS safely |
| `store.py` | Tables and queries |
| `jobs.py` | Background work: new failed deliveries, and timers |
| `privacy.py` | Masking |
| `simulator.py` | Our copy of the TMS sandbox, for tests and demos |

## Data model

| Table | One row for | Notes |
|---|---|---|
| `chats` | Each attempt to reach a customer | `case` holds what the agent remembers: last question, plan, what is saved |
| `messages` | Each message | Plain text, because the desk must read it |
| `events` | Each line on a parcel's timeline | Never holds what the customer wrote |
| `changes` | Each change for the TMS | Written before it is sent. Its id is its idempotency key |
| `opt_outs` | Each STOP | A code made from the phone number, never the number |
| `tenants` | Each TMS key | Needed to finish a change after a restart |
| `llm_calls` | Each call to Claude | Only the cost |

## Why a slot is never booked twice

The TMS sometimes saves a change and loses the answer. So an error means "we don't know", not "it failed".

1. Nothing is sent before the customer says yes to a summary.
2. The change is saved in `changes` first, with a key that never changes.
3. Every retry uses the same key. The TMS then repeats its first answer instead of booking again.
4. If we crash, the chat's timer finds the unfinished change. It looks in the TMS first, and only sends what is missing.
5. If the TMS stays down, the customer is told it is not confirmed yet, and hears from us when it is.
6. The same slot asked for again is recognised, and nothing is sent.

`tests/test_desk.py` cuts the power right before and right after the TMS call, and loses 60% of the answers.

## Understanding messages

The rules compare the message with lists of phrases in five forms: English, Hinglish, Hindi, Tamil, and Tamil in Latin
letters. Spelling is folded first ("nahi", "nahii", "naahi"), and one typo is allowed in longer words. A word that is in our
lists is never read as a typo of another one, because "vendum" (want) and "vendam" (don't want) are one letter apart.

Claude can add its own reading. It only fills in a form: language, yes or no, day, time and so on. It never writes a reply,
never sees the TMS, and does not decide which days we deliver on. It is not asked when the message is STOP or a plain yes or
no, or when it may hold any part of an address. If it is slow, down or unusable, the rules' reading is used. After three
failures in a row it is skipped for a minute.

The model is Claude Opus 5.6, which needs 30 days of data retention at Anthropic. Dellivery's legal team should agree to
that before real customers use it. `CLAUDE_MODEL` changes the model.

## One timer per chat

`chats.next_step` and `due_at` say what happens next if nobody writes: send a change again, remind, call, or hand to the team.
After one reminder and one call the desk gets the parcel. The background job reads the database only when something changed or
is due, so an idle app lets a free hosted database sleep.

## Opt-outs, and why each TMS key is separate

Every sandbox key comes with the same 2,000 customers. So everything is stored per key, and a STOP under one never reaches another.

All test parcels in the sandbox also share one phone number. For those, STOP covers only that parcel, as it does in the TMS.
For real outreach, which we start ourselves, STOP covers the phone number: other chats with that customer end too.

STOP also counts while a person has the chat. The takeover ends, and nobody can write to that customer any more.

Parcels of the contest's automated tests belong to the contest's own key. The console shows those chats, but can't change their
parcels, because the console's demo login is public.

## Trade-offs

- **Fixed sentences instead of written replies.** Less natural, but the agent can't promise a refund or invent a delivery time.
- **Rules first, Claude on top.** Rules are free, instant and give the same answer every time, but miss unusual wording.
- **One process.** Locks and the call counter are in memory, which is simple. Growing means moving both to the database.
- **Polling pages.** The console asks every 4 seconds. Simpler than open connections, and enough for one desk.
- **A keypad for calls.** Browsers may send speech to outside companies, and customers could say their address aloud.
- **An address fix alone doesn't count as rescued.** The TMS keeps the NDR open until there is a new slot, so the agent asks for one.

## If a customer says we booked the wrong slot

Open the parcel. The chat shows the summary they confirmed, with day and time. The timeline shows when they confirmed it, and
what the TMS answered. "Check the TMS" shows what it has now. Then take over and book the right slot from the same screen.
If the summary itself was wrong, the message goes into the test chats, so it can't happen again unnoticed.

## What we would measure in week 1

- How many customers answer, by language and reason, and how fast.
- How often customers say no to our summary. That is the best early sign of a misunderstanding.
- How many chats go to the desk, and why.
- Today's return rate and re-attempt success for the same brands, so there is something to compare with.
