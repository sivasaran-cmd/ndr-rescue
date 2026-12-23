# Discovery note: NDR rescue pilot

Sources: client brief, kick-off call, 2,000 sample NDR events, 300 sample conversations.

## Users

| Who | What they need |
|---|---|
| Customer | Fix the delivery in a minute, in their own language, without a phone call |
| NDR desk (40 people, led by Fatima) | See every chat, step in, and get only the cases that need a person |
| Ritu, Head of Last-Mile Operations | How many were rescued, how fast, and what each one cost |
| Karan, TMS engineer | An integration that does not overload the TMS or book twice |
| Brands | Lower RTO, and nothing promised in their name |

## Today

A delivery fails, it lands in a spreadsheet, and the desk phones the customer. They reach about 35%, usually
after the courier has already marked the shipment for return. Each return costs the brand ₹150 to ₹200.

What the 2,000 sample events show:

| Reason | Share | What usually fixes it |
|---|---|---|
| Customer not reachable | 38% | New slot |
| Address issue | 23% | House number, landmark, pincode |
| Asked for later delivery | 14% | New slot |
| Refused (about half say "not ordered") | 13% | New slot, or a confirmed return |
| Cash not ready | 12% | Switch to prepaid |

31% have no preferred language, so the agent must follow the language the customer writes in.

## Success metrics

| Metric | Today | Target in 4 weeks |
|---|---|---|
| RTO rate on pilot brands | 31% | below 24% |
| Re-attempt success | not given | above 70% |
| Median time to resolve | not given | under 2 hours |
| First message after a failed attempt | not given | within 30 minutes |
| Cost per rescued shipment | not given | under ₹10 |
| Double-booked re-attempts, promises made, messages after STOP | not given | 0 |

RTO rate and re-attempt success need the final delivery result, which the console does not have yet.

## In scope

Chat in English, Hindi, Hinglish and Tamil. New slot, corrected address, switch to prepaid, confirmed return.
One reminder, one optional call on the chat page, then the desk. STOP. TMS write-back, timeline, console with takeover.

## Out of scope for the pilot

Real WhatsApp numbers and template approval, phone calls through a telephony provider, refunds, collecting payments (the TMS sends the link),
and predicting which orders will fail.

## Rules we took from the client

- Re-attempts from today to 3 days ahead, no Sundays, in three slots.
- Check the pincode before writing an address.
- Return only after the customer confirms. Don't argue.
- Abuse: end politely, write nothing.
- No discounts, refunds or free delivery.
- No phone numbers or addresses in third-party AI logs.

## Risks

| Risk | What we do |
|---|---|
| The TMS saves a write but loses the response | Same idempotency key, and read back before sending again |
| The webhook drops events | Poll. All 2,000 events are 40 pages, under 2 minutes at the rate limit |
| Customers phrase things in ways the rules miss | Hand over after 3 unclear messages. See the accuracy gap in the README |
| The agent promises something | It can only send fixed sentences |
| A wrong pincode or a wrong "cancel" | Confirm every change back before writing it |

## Questions for the client

1. What hours do the three slots cover? We assume they end at 12:00, 16:00 and 20:00.
2. After an address fix with no slot chosen, does the courier try again without being asked?
3. Which brands join the pilot, and may each one offer prepaid?
4. Does STOP cover one brand or all of Dellivery? We assume all.
