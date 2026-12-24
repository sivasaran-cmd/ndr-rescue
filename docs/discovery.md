# Discovery note: NDR rescue pilot

Sources: client brief, kick-off call, 2,000 failed deliveries (NDRs), 300 sample chats, and tests on the TMS sandbox.

## Users

| Who | What they need |
|---|---|
| Customer | To fix the delivery in a minute, in their own language, without a phone call |
| NDR desk: 40 people, led by Fatima | To see every chat, step in, and get only the cases that need a person |
| Ritu, Head of Last-Mile Operations | How many parcels were rescued, how fast, and what each one cost |
| Karan, TMS engineer | An integration that respects the limits and never books a courier twice |
| Brands | Fewer returns, and nothing promised in their name |

## Today

A delivery fails and lands in a spreadsheet. The desk phones the customer and reaches about 35%, usually after the
courier has already marked the parcel for return. Each return costs the brand ₹150 to ₹200.

What the 2,000 failed deliveries show:

| Reason | Share | What usually fixes it |
|---|---|---|
| Customer not reachable | 38% | A new slot |
| Address issue (pincode, house number or landmark) | 23% | A corrected address, then a slot |
| Asked for a later delivery | 14% | A new slot |
| Refused, about half of them "not ordered" | 13% | A new slot, or a confirmed return |
| Cash not ready | 12% | Paying online, then a slot |

For 31% the language is not known. We start with what the desk told us about each region, then follow the customer.

## Success metrics

| Metric | Today | Target after 4 weeks |
|---|---|---|
| Return (RTO) rate, pilot brands | 31% | below 24% |
| Re-attempt success | unknown | above 70% |
| Median time to resolve | unknown | under 2 hours |
| First message after a failed attempt | unknown | within 30 minutes |
| Cost per rescued parcel | unknown | under ₹10 |
| Double bookings, promises of money, messages after STOP | unknown | 0 |

The console shows contacted, resolved, rescued, time and cost. Return rate and re-attempt success need the final
delivery result, which the sandbox does not send. In week 1 we would measure today's values first.

## In scope

Chat in English, Hindi, Hinglish and Tamil. A new slot, a corrected address, paying online, a confirmed return. One
reminder, one call on the chat page, then the desk. STOP. Write-back, timeline, and a console with takeover.

## Out of scope for the pilot

A real WhatsApp number and Meta's template approval, calls to real phones, refunds, taking payments (the TMS sends the
link), and predicting which orders will fail.

## Rules from the client

- Re-attempts from today to 3 days ahead, never on Sunday, in three slots.
- Check the pincode before writing an address.
- Return a parcel only after the customer confirms it. Don't argue.
- Abuse: end politely, and change nothing.
- Never offer discounts, refunds or free delivery.
- No phone numbers or addresses in third-party AI logs.

## Risks

| Risk | What we do about it |
|---|---|
| The TMS saves a change but its answer is lost | One key per change, for ever. The TMS never applies a key twice |
| About 1 call in 5 fails, and only 30 a minute are allowed | Retry with pauses. Customers go ahead of background work |
| The webhook drops events | Use it as a tip, and go through the full list every 10 minutes, for as long as the pilot has room |
| Customers write in ways the agent misses | It asks again, and hands over after 3 unclear messages |
| A wrong slot or a wrong return | Every change is read back and confirmed first |

## Questions for the client

1. What hours do the slots cover? We assume they end at 12:00, 16:00 and 21:00.
2. An address fix alone leaves the NDR open in the TMS. Does the courier still go out? We assume not, so we ask for a day.
3. Does STOP cover one parcel or the customer? The TMS stores it per parcel. For real outreach we apply it to the phone number.
4. Which brands join first, and may each one offer online payment?
