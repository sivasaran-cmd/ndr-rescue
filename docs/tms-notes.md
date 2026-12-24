# What the TMS sandbox really does

Its docs are short. This is what we found by calling it on 24 December 2026. `simulator.py` copies all of it, and
`uv run --env-file .env pytest -m live` checks that the copy still matches.

- About 1 call in 5 fails with a 500. Failed calls count towards the limit.
- The limit is 30 calls in a fixed 60-second window for each key. `Retry-After` can be close to 60 seconds.
- Only `GET /v1/ndr` has the customer, the reason and the language. `GET /v1/shipments/{awb}` does not.
- Lists hold at most 50 rows a page, whatever `per_page` says.
- The same `Idempotency-Key` always gives the first answer again, even when the body is different.
- A new key with the same body books the courier a second time.
- A refused change does not use up its key.
- An address or payment change alone leaves the NDR open. A re-attempt or a return closes it.
- It accepts a re-attempt after a return, and a slot today that has already passed. Our own rules prevent both.
- After an opt-out, every other change is refused with 409 `OPTED_OUT`. The docs don't mention this.
- Opting out covers one parcel, not the customer.
- Each key gets its own copy of the same 2,000 customers, with its own AWB numbers.
- The webhook is quick: all 5 test parcels made on the live app's key arrived within a second.
- `POST /v1/sandbox/ndr` always copies the first customer, so all test parcels share one phone number and one courier remark.
