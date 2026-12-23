# Architecture

```
customer chat, eval hooks, ops console
                 |
              main.py          routes and login
                 |
             service.py ------ SQLite
            /    |     \
      llm.py  agent.py  tms.py ------ TMS sandbox
     /     \      |         \
Claude     |   texts.py   tms_contract.py
      understand.py
         (rules)
```

| File | Job |
|---|---|
| `understand.py` | One message in, structured facts out (date, slot, address, cancel, stop) |
| `llm.py` | Asks Claude for a better reading when it is safe and useful. Falls back to the rules |
| `agent.py` | Decides the next reply and the writes. No database or network |
| `texts.py` | Every sentence the agent can say, in four languages |
| `voice.py` | What the caller says, and what each key means |
| `service.py` | Locks a conversation, runs the agent, saves, writes to the TMS, reminds |
| `tms.py`, `tms_contract.py` | How to call the TMS safely, and what its fields are called |
| `brands.py` | What each brand allows |
| `main.py` | Routes and login |

## Data model

- `conversations`: one per attempt to reach a customer. `draft` holds what they have told us so far.
- `messages`: the chat. Raw text, because ops must read it. Never logged unmasked.
- `events`: the timeline per shipment. Holds no customer text.
- `writes`: every TMS write, saved before it is sent. Status is `pending`, `done` or `rejected`.
- `calls`: each voice call and whether it was answered.
- `llm_calls`: the cost of each Claude call.
- `opt_outs`: hashes of phone numbers that sent STOP.

## Why a shipment is never rescheduled twice

The TMS sometimes saves a write and loses the response, so a 500 does not mean "failed".

1. Nothing is written until the customer says yes to a summary.
2. The write is saved in `writes` first. The same outcome again adds no new row.
3. After an unclear answer, the client reads the shipment. It resends only if the change is missing.
4. Every try carries the same idempotency key, in case the TMS supports one.
5. If the TMS stays down, the customer is told it is not confirmed yet. A job retries every 30 seconds and reads before it sends.

`test_lost_responses_never_write_twice` covers this with idempotency keys both honoured and ignored.
One gap stays open: if the TMS applied a write but showed old data on read-back, and ignored keys, it could be sent twice.

## Order of writes

An address or a prepaid switch is saved as soon as the customer confirms it, without waiting for a slot. If they
then stop replying, the fix is already with the courier. Address goes before slot, so a new run never uses the old address.

## What Claude does, and does not do

Claude fills in a fixed form: language, yes or no, cancel, day, time and so on. It never writes a reply, never sees
the TMS, and cannot book anything. Code checks the date rules, asks the customer to confirm, and does the write.

It is skipped when:

- the message is STOP, so opting out works even if Claude is down
- the message is a plain yes or no
- the message may hold an address, in full or in part, because the client's legal team does not allow those in AI logs

If it is slow, down, refuses, or returns something unusable, the rules' reading is used. After 3 failures in a row it
is skipped for 60 seconds, so customers don't wait on an outage.

The model is Claude Opus 5.6 at low effort. `CLAUDE_MODEL` changes it. Opus 5.6 needs 30-day data retention at
Anthropic, which Dellivery's legal team should approve before real customers use it.

## Voice calls

A key press becomes the same facts a chat message would (`1` means "yes", or "tomorrow"), and goes through the same
`agent.step()`. So calls get the same confirmation, the same safe writes and the same timeline, with no second set of rules.

The keypad was chosen over speech recognition because browsers may send recordings to an outside company, and customers
could say their address aloud. For the same reason an address is never read out or taken by phone: the caller asks for it in chat.

The client said "one reminder, then it comes to my team". The brief also asks for a call, so there is exactly one, and it
can be switched off.

## Trade-offs

- **Rules and Claude together.** Rules are free, instant and repeatable, but got only 13 of 26 unseen chats right. Claude adds
  cost and a second or more of waiting to read the rest. After three
  messages it can't understand, the agent hands over to a person.
- **Fixed replies.** Less natural, but the agent cannot promise a refund.
- **SQLite and one process.** Simple to run. Locks and rate limits live in memory, so a second process would
  need a shared store. The host must have a disk that survives restarts, or this moves to Postgres.
- **Polling pages.** The console asks every 5 seconds instead of holding a socket open.
