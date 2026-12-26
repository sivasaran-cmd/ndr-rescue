"""The whole app through its web address: chats, write-back, timers, opt-outs and the console."""
import logging
import re
from datetime import timedelta

import pytest

from app import desk, jobs, settings, store
from app.wording import CHAT

EN = {key: by["en"] for key, by in CHAT.items()}
TUESDAY = "2026-12-22"
NOTE = ": Agreed with the customer in chat"


def test_hook_shapes_are_what_the_brief_says(world):
    awb = world.sandbox.awb("theirs", "CUSTOMER_NOT_REACHABLE")
    started = world.api.post("/api/eval/conversations", json={"awb": awb, "tms_api_key": "theirs"}).json()
    assert set(started) == {"conversation_id", "messages"} and all(set(m) == {"text"} for m in started["messages"])
    answer = world.api.post(f"/api/eval/conversations/{started['conversation_id']}/messages", json={"text": "tomorrow evening"}).json()
    assert set(answer) == {"messages"} and set(answer["messages"][0]) == {"text"}


def test_hooks_are_off_unless_switched_on(world, monkeypatch):
    monkeypatch.setenv("EVAL_HOOKS", "0")
    assert world.api.post("/api/eval/conversations", json={"awb": "X", "tms_api_key": "k"}).status_code == 404


def test_unknown_parcel_bad_key_and_unknown_chat(world):
    assert world.api.post("/api/eval/conversations", json={"awb": "NOPE", "tms_api_key": "k"}).status_code == 404
    assert world.api.post("/api/eval/conversations", json={"awb": "NOPE", "tms_api_key": "wrong"}).status_code == 401
    assert world.api.post("/api/eval/conversations/nope/messages", json={"text": "hi"}).status_code == 404
    assert world.api.get("/api/chat/nope").status_code == 404


@pytest.mark.parametrize("reason,texts,language,history", [
    ("unreachable", ["kal shaam", "Haan sahi hai"], "hinglish", [f"REATTEMPT_SCHEDULED {TUESDAY} evening{NOTE}"]),
    ("later", ["நாளை மறுநாள் காலை", "ஆம், சரி"], "ta", [f"REATTEMPT_SCHEDULED 2026-12-23 morning{NOTE}"]),
    ("address", ["पता गलत है। House 14, 2nd Cross, Kamaraj Nagar, Hanuman temple के पास, पिनकोड 226010", "हाँ, सही है"], "hi",
     ["ADDRESS_UPDATED House 14, 2nd Cross, Kamaraj Nagar, 226010"]),
    ("cash", ["Send me a UPI link, I will pay now", "Yes, correct"], "en", ["PAYMENT_LINK_SENT https://pay.dellivery.example/{awb}"]),
    ("refused", ["I never ordered this. Cancel it.", "Yes, correct"], "en", ["RTO_CONFIRMED Customer confirmed the return in chat"]),
    ("refused", ["You people are useless idiots, stop wasting my time"], "en", []),
    ("unreachable", ["STOP"], "en", ["CUSTOMER_OPTED_OUT"])])
def test_each_outcome_reaches_the_tms_once(world, reason, texts, language, history):
    _, awb = world.chat(reason, *texts, language=language)
    assert world.history(awb) == [h.replace("{awb}", awb) for h in history]


@pytest.mark.parametrize("seed", range(25))
def test_lost_answers_never_book_twice(world, seed):
    world.new_tms(error_rate=0.2, lose_rate=0.6, seed=seed)
    _, first = world.chat("unreachable", "tomorrow evening", "yes", "yes", "tomorrow evening", "yes")
    _, second = world.chat("address", "Flat 302, Shanti Apartments, 560038, near SBI ATM, tomorrow evening", "yes")
    assert len(world.history(first)) == 1
    assert [h.split()[0] for h in world.history(second)] == ["ADDRESS_UPDATED", "REATTEMPT_SCHEDULED"]


def test_when_the_tms_is_down_the_customer_is_told_the_truth(world):
    chat_id, awb = world.chat("unreachable", "tomorrow evening")
    world.sandbox.error_rate = 1
    assert world.say(chat_id, "yes") == EN["not_saved_yet"]
    assert world.say(chat_id, "ok?") == EN["not_saved_yet"]
    world.sandbox.error_rate = 0
    world.wait(minutes=20)
    assert len(world.history(awb)) == 1
    assert store.messages_of(chat_id)[-1]["text"].startswith("✅ Done.")
    assert store.get(chat_id).case.outcome == "rescued"


def test_a_stop_reaches_the_tms_even_when_the_change_before_it_is_refused(world):
    chat_id, awb = world.chat("unreachable", "tomorrow evening")
    world.sandbox.error_rate = 1
    world.say(chat_id, "yes")
    assert world.say(chat_id, "STOP") == EN["stopped"]
    said = len(store.messages_of(chat_id))
    world.sandbox.error_rate = 0
    world.wait(days=5)  # by now the agreed day is over, so the TMS refuses it
    assert world.history(awb) == ["CUSTOMER_OPTED_OUT"]
    assert len(store.messages_of(chat_id)) == said, "and the customer hears nothing more"
    assert store.get(chat_id).next_step == ""


def test_opted_out_in_the_tms_by_somebody_else(world):
    chat_id, awb = world.chat("unreachable", "tomorrow evening")
    world.sandbox.parcel("ours", awb)["opted_out"] = True
    assert world.say(chat_id, "yes") == ""
    chat = store.get(chat_id)
    assert chat.case.status == "opted_out" and chat.next_step == "" and jobs.run_due(world.now + timedelta(days=1)) is None


def test_a_slot_that_expired_while_the_tms_was_down_is_asked_for_again(world):
    chat_id, awb = world.chat("address", "Flat 302, Shanti Apartments, 560038, near SBI ATM, tomorrow evening")
    world.sandbox.error_rate = 1
    world.say(chat_id, "yes")
    world.sandbox.error_rate = 0
    world.wait(days=4)
    last = store.messages_of(chat_id)[-1]["text"]
    assert world.history(awb) == ["ADDRESS_UPDATED Flat 302, Shanti Apartments, 560038"] and "When should we come?" in last
    world.say(chat_id, "tomorrow morning", "yes")
    assert len(world.history(awb)) == 2 and store.get(chat_id).case.outcome == "rescued"


def test_a_busy_chat_does_not_hold_up_the_others(world):
    busy, _ = world.chat("unreachable")
    other, _ = world.chat("cash")
    with desk.lock(busy):
        world.wait(minutes=61)
        assert not store.get(busy).case.reminded and store.get(other).case.reminded
    world.wait(minutes=1)
    assert store.get(busy).case.reminded


def power_cut(*args, **kwargs):
    raise SystemExit("power cut")


@pytest.mark.parametrize("moment,already", [("settle", 1), ("_send", 0)], ids=["after the TMS saved it", "before it was sent"])
def test_a_crash_neither_loses_nor_repeats_a_change(world, monkeypatch, moment, already):
    chat_id, awb = world.chat("unreachable", "tomorrow evening")
    with monkeypatch.context() as crash:
        crash.setattr(store if moment == "settle" else desk, moment, power_cut)
        with pytest.raises(SystemExit):
            desk.receive(chat_id, "yes")
    assert len(world.history(awb)) == already and store.get(chat_id).case.outcome == ""
    world.wait(minutes=5)
    assert len(world.history(awb)) == 1 and store.get(chat_id).case.outcome == "rescued"
    assert store.messages_of(chat_id)[-1]["text"].startswith("✅ Done.")


def test_starting_twice_gives_the_same_chat(world):
    awb = world.client("k").new_test_parcel("unreachable", "en", "A")["awb"]
    first, texts = world.start(awb, "k"), world.last
    assert world.start(awb, "k") == first and world.last == texts
    world.say(first, "tomorrow")
    second = world.start(awb, "k")
    assert second != first and store.get(first).case.note == "replaced by a newer chat"


def test_many_first_chats_with_a_new_key_at_once(world):
    """The contest may start several chats in the same second, with a key we have never seen."""
    from concurrent.futures import ThreadPoolExecutor
    awbs = [world.client("brand-new").new_test_parcel("unreachable", "en", "A")["awb"] for _ in range(12)]
    with ThreadPoolExecutor(12) as pool:
        chats = list(pool.map(lambda awb: desk.start("brand-new", awb, "hook")[0], awbs))
        replies = list(pool.map(lambda c: desk.receive(c, "tomorrow evening") and desk.receive(c, "yes"), chats))
    assert len(set(chats)) == 12 and all(r[0].startswith("✅") for r in replies)
    assert all(len(world.history(awb, "brand-new")) == 1 for awb in awbs)


def test_a_crash_logs_where_it_happened_but_no_data(world, monkeypatch, caplog):
    chat_id, _ = world.chat("unreachable")
    caplog.clear()
    real = store.say  # the database refuses a message without a sender, and Postgres then repeats the whole row in its error
    monkeypatch.setattr(store, "say", lambda db, chat, sender, texts: real(db, chat, None, texts))
    answer = world.api.post(f"/api/chat/{chat_id}", json={"text": "my secret address"})
    assert answer.status_code == 500 and "secret" not in answer.text
    assert "/api/chat/{chat_id}: IntegrityError in store.py line" in caplog.text
    assert "secret" not in caplog.text and chat_id not in caplog.text


def test_a_new_chat_knows_what_is_already_booked(world):
    _, awb = world.chat("unreachable", "tomorrow evening", "yes")
    again = world.start(awb)
    assert "You're all set" in world.last[1]
    world.say(again, "tomorrow evening", "yes")
    assert len(world.history(awb)) == 1


def test_stop_on_one_test_parcel_leaves_the_others_alone(world):
    """All test parcels share one phone number in the sandbox, and the contest creates its customers that way."""
    talking, awb = world.chat("unreachable", "tomorrow evening")
    stopped, stopped_awb = world.chat("unreachable", "STOP")
    assert world.say(stopped, "hello?") == ""
    world.say(talking, "yes")
    assert len(world.history(awb)) == 1
    _, later = world.chat("cash", "yes", "yes")
    assert len(world.history(later)) == 1
    world.start(stopped_awb)
    assert world.last == [], "but the stopped parcel stays silent, even in a new chat"


def test_stop_in_real_outreach_covers_the_customers_other_parcels(world):
    for event in world.sandbox.events[:2]:
        event["customer"]["phone"] = "9812345678"
    jobs.poll()
    chats = {c["awb"]: c["id"] for c in store.list_chats(source="pilot")}
    first, second = [chats[awb] for awb in list(world.sandbox.tenants["ours"])[:2]]
    world.say(first, "STOP")
    before = len(store.messages_of(second))
    world.wait(hours=2)
    assert store.get(second).case.status == "opted_out" and len(store.messages_of(second)) == before
    third = world.client("ours").new_test_parcel("unreachable", "en", "A")
    third["customer"]["phone"] = "9812345678"
    assert desk.start("ours", third["awb"], "poll", third)[1] == []


def test_stop_counts_after_a_person_has_taken_over(world):
    chat_id, awb = world.chat("unreachable")
    world.sign_in()
    world.ops(chat_id, "takeover")
    assert world.say(chat_id, "tomorrow evening") == "" and world.history(awb) == [], "a person answers now, not the agent"
    assert world.say(chat_id, "please STOP") == "Done. You won't get any more messages from us."
    assert world.history(awb) == ["CUSTOMER_OPTED_OUT"]
    for action, body in (("reply", {"text": "One more question"}), ("takeover", None), ("release", None), ("call", None)):
        world.ops(chat_id, action, body, status=409)
    before = len(store.messages_of(chat_id))
    world.wait(hours=3)
    assert len(store.messages_of(chat_id)) == before


def test_stop_in_one_chat_ends_a_takeover_in_another(world):
    for event in world.sandbox.events[:2]:
        event["customer"]["phone"] = "9812345678"
    jobs.poll()
    chats = {c["awb"]: c["id"] for c in store.list_chats(source="pilot")}
    first, second = [chats[awb] for awb in list(world.sandbox.tenants["ours"])[:2]]
    world.sign_in()
    world.ops(second, "takeover")
    world.say(first, "STOP")
    world.ops(second, "reply", {"text": "One more question"}, status=409)
    assert store.get(second).case.status == "opted_out"


def test_a_reminder_checks_for_stop_one_last_time(world):
    event = world.client("ours").new_test_parcel("unreachable", "en", "A")
    chat_id, _ = desk.start("ours", event["awb"], "poll", event)
    phone = store.get(chat_id).phone_hash
    with store.transaction() as db:  # the STOP came in through another chat, and this one was not closed in time
        db.execute(store.opt_outs.insert().values(tenant=store.tenant_of("ours"), awb="OTHER", phone_hash=phone, at="now"))
    before = len(store.messages_of(chat_id))
    world.wait(minutes=61)
    assert len(store.messages_of(chat_id)) == before and store.get(chat_id).case.status == "opted_out"


def test_tenants_never_mix(world):
    """Every TMS key has the same 2,000 customers, so a STOP under one key must not reach another."""
    mine, theirs = world.sandbox.awb("ours", "CUSTOMER_NOT_REACHABLE"), world.sandbox.awb("theirs", "CUSTOMER_NOT_REACHABLE")
    world.say(world.start(mine, "ours"), "STOP")
    chat_id = world.start(theirs, "theirs")
    assert len(world.last) == 2
    world.say(chat_id, "tomorrow evening", "yes")
    assert len(world.history(theirs, "theirs")) == 1 and world.history(mine) == ["CUSTOMER_OPTED_OUT"]


def test_one_reminder_then_the_team(world):
    chat_id, awb = world.chat("unreachable")
    world.wait(minutes=59)
    assert len(store.messages_of(chat_id)) == 2
    world.wait(minutes=2)
    assert store.messages_of(chat_id)[2]["text"].startswith("Reminder: your Wakefit order") and "When should we come?" in store.messages_of(chat_id)[3]["text"]
    world.wait(hours=2)
    world.wait(hours=9)
    chat = store.get(chat_id)
    assert (chat.case.status, chat.case.note, len(store.messages_of(chat_id))) == ("ops", "no reply", 4)
    assert "Evening" in world.say(chat_id, "sorry, tomorrow evening"), "a late customer is still served"
    world.wait(hours=2)
    assert sum(m["text"].startswith("Reminder") for m in store.messages_of(chat_id)) == 1, "never a second reminder"


def test_address_fixed_but_no_day_ends_with_the_team(world):
    chat_id, _ = world.chat("address", "Flat 302, Shanti Apartments, 560038, near SBI ATM", "yes")
    assert store.get(chat_id).case.note == "fixed, but no new delivery day yet"
    world.wait(minutes=61)
    world.wait(minutes=61)
    assert store.get(chat_id).case.status == "ops"


def test_intake_contacts_each_new_failure_once(world):
    world.new_tms(error_rate=0.2, seed=3)
    jobs.poll()
    jobs.poll()
    assert store.metrics()["contacted"] == 60
    jobs._seen.clear()  # as after a restart
    jobs.poll()
    assert store.metrics()["contacted"] == 60


def test_only_pilot_brands_are_contacted(world, monkeypatch):
    monkeypatch.setenv("PILOT_BRANDS", "Plum, boAt")
    jobs.poll()
    assert set(store.brands_seen()) == {"Plum", "boAt"} and store.metrics()["contacted"] == 40


def test_a_pilot_starts_small(world, monkeypatch):
    monkeypatch.setenv("PILOT_SIZE", "7")
    jobs.poll()
    jobs._seen.clear()  # as after a restart
    jobs.poll()
    assert store.metrics()["contacted"] == 7


def test_a_full_pilot_stops_calling_the_tms(world, monkeypatch):
    monkeypatch.setenv("PILOT_SIZE", "7")
    jobs.poll()
    assert world.sandbox.calls == 1, "the first page is enough for seven parcels"
    jobs.poll()
    jobs._seen.clear()  # as after a restart
    jobs.poll()
    jobs.look_at(world.sandbox.awb("ours", "ADDRESS_ISSUE"))
    assert world.sandbox.calls == 1


def test_webhook_is_only_a_tip(world):
    event, before = world.client("ours").new_test_parcel("cash", "ta", "Meena"), world.api.get("/health").json()["webhook_tips"]
    assert world.api.post("/api/tms/webhook", json={"type": "ndr.created", "data": {"awb": event["awb"], "customer": {"name": "Fake"}}}).status_code == 200
    jobs.look_at(jobs.nudges.get_nowait())
    assert store.list_chats()[0]["name"] == "Meena"
    world.api.post("/api/tms/webhook", content=b"not json")
    assert jobs.nudges.empty() and world.api.get("/health").json() == {"ok": True, "webhook_tips": before + 1}


def test_a_quiet_app_leaves_the_database_alone(world, monkeypatch):
    chat_id, _ = world.chat("unreachable", "tomorrow evening", "yes")
    assert jobs.run_due(world.now) is None, "nothing is due, so there is no reason to look again"
    monkeypatch.setattr(store, "engine", lambda: pytest.fail("the health check used the database"))
    assert world.api.get("/health").json()["ok"]


def test_logs_and_timeline_hold_nothing_personal(world, caplog):
    with caplog.at_level(logging.DEBUG, logger="ndr"):
        chat_id, awb = world.chat("address", "Kavya here, 12, Hill Road, Bandra 400050, near Lilavati, call 98765 43210", "yes")
    timeline = " ".join(e["detail"] for e in store.timeline_of(store.get(chat_id)))
    for secret in ("Hill Road", "400050", "Lilavati", "98765", "Kavya", "9167021521"):
        assert secret not in caplog.text and secret not in timeline, secret
    assert chat_id not in caplog.text and chat_id[:8] in caplog.text
    assert "9167021521" not in str(store.get(chat_id)), "the full phone number is not stored"


# The console

def test_console_needs_a_login(world):
    assert world.api.get("/api/ops/overview").status_code == 401
    assert world.api.get("/", follow_redirects=False).headers["location"] == "/login"
    assert world.api.post("/api/login", json={"user": "ops", "password": ""}).status_code == 401
    world.sign_in()
    assert world.api.get("/api/ops/overview").status_code == 200 and world.api.get("/").status_code == 200
    world.api.post("/api/logout")
    assert world.api.get("/api/ops/overview").status_code == 401


def test_the_login_is_only_shown_when_asked_to(world, monkeypatch):
    assert world.api.get("/api/login").json() == {"hint": ""}
    monkeypatch.setenv("SHOW_LOGIN", "1")
    assert "let-me-in" in world.api.get("/api/login").json()["hint"]


def test_console_stays_locked_without_a_password(world, monkeypatch):
    monkeypatch.setenv("OPS_PASSWORD", "")
    assert world.api.post("/api/login", json={"user": "ops", "password": ""}).status_code == 503


def test_metrics_and_filters(world):
    world.sign_in()
    assert world.api.get("/api/ops/overview").json()["metrics"]["rescued_pct"] is None
    rescued, awb = world.chat("unreachable", "tomorrow evening")
    world.now += timedelta(minutes=10)
    world.say(rescued, "yes")
    world.chat("refused", "cancel", "yes", language="ta")
    world.chat("cash")
    world.chat("cash", "call me back")
    data = world.api.get("/api/ops/overview").json()
    m = data["metrics"]
    assert (m["contacted"], m["resolved"], m["rescued"], m["rescued_pct"], m["median_minutes"]) == (4, 2, 1, 25.0, 5.0)
    assert m["views"] == {"ops": 1, "open": 1, "rescued": 1, "returned": 1, "ended": 0, "": 4} and m["cost_per_rescue"] > 0

    def listed(**filters):
        return len(world.api.get("/api/ops/overview", params=filters).json()["chats"])
    assert (listed(view="ops"), listed(reason="cash"), listed(search=awb[-6:].lower()), listed(source="hook"), listed(source="pilot")) == (1, 2, 1, 4, 0)


def test_the_team_can_take_over_and_give_back(world):
    world.sign_in()
    chat_id, _ = world.chat("unreachable")
    world.ops(chat_id, "reply", {"text": "hi"}, status=409)
    world.ops(chat_id, "takeover")
    assert world.say(chat_id, "tomorrow evening") == "", "the agent stays silent while a person is helping"
    world.ops(chat_id, "reply", {"text": "Hi, Ravi here"})
    assert store.messages_of(chat_id)[-1]["sender"] == "ops"
    world.wait(hours=5)
    assert store.messages_of(chat_id)[-1]["text"] == "Hi, Ravi here", "and sends no reminder"
    world.ops(chat_id, "release")
    assert "Evening" in world.say(chat_id, "tomorrow evening")


def own_parcel(world, reason, *texts):
    """A test parcel made in the console, which uses our own TMS key."""
    chat_id = world.api.post("/api/ops/test-parcel", json={"reason": reason, "language": "en", "name": "Asha"}).json()["id"]
    for text in texts:
        world.api.post(f"/api/chat/{chat_id}", json={"text": text})
    return chat_id, store.get(chat_id).awb


def test_visitors_cannot_change_parcels_of_automated_tests(world):
    """The console's demo login is public, and those parcels belong to somebody else's TMS key."""
    world.sign_in()
    chat_id, awb = world.chat("unreachable", key="theirs")
    world.ops(chat_id, "takeover")
    world.ops(chat_id, "book", {"date": TUESDAY, "slot": "morning"}, status=409)
    world.ops(chat_id, "return", status=409)
    assert world.api.get(f"/api/ops/chats/{chat_id}/tms").status_code == 409 and world.history(awb, "theirs") == []


def test_the_team_can_book_and_return_for_the_customer(world):
    world.sign_in()
    chat_id, awb = own_parcel(world, "unreachable", "call me back")
    world.ops(chat_id, "book", {"date": TUESDAY, "slot": "morning"}, status=409)
    world.ops(chat_id, "takeover")
    world.ops(chat_id, "book", {"date": TUESDAY, "slot": "morning"})
    assert world.history(awb) == [f"REATTEMPT_SCHEDULED {TUESDAY} morning{NOTE}"] and "✅" in store.messages_of(chat_id)[-1]["text"]
    other, awb = own_parcel(world, "refused", "call me back")
    world.ops(other, "takeover")
    world.ops(other, "return")
    assert world.history(awb)[0].startswith("RTO_CONFIRMED") and store.get(other).case.outcome == "returned"


def test_the_team_can_close_a_chat_but_not_message_after_stop(world):
    world.sign_in()
    chat_id, _ = world.chat("unreachable", "call me back")
    world.ops(chat_id, "finish")
    assert store.get(chat_id).case.status == "closed"
    stopped, _ = world.chat("unreachable", "STOP")
    world.ops(stopped, "takeover", status=409)


def test_detail_and_the_tms_view(world):
    world.sign_in()
    chat_id, awb = own_parcel(world, "address", "Flat 302, Shanti Apartments, 560038, near SBI ATM", "yes")
    detail = world.detail(chat_id)
    assert detail["phone"] == "91••••••21" and detail["parcel"]["item"] == "Kurta" and len(detail["days"]) == 3
    kinds = [e["kind"] for e in detail["timeline"]]
    assert kinds[0] == "ndr_received" and "tms_saved" in kinds and "message_in" in kinds
    seen = world.api.get(f"/api/ops/chats/{chat_id}/tms").json()
    assert seen["address"]["city"] == "Bengaluru" and [t["event"] for t in seen["timeline"]] == ["DELIVERY_FAILED", "ADDRESS_UPDATED"]


def test_a_test_parcel_from_the_console(world):
    world.sign_in()
    chat_id = world.api.post("/api/ops/test-parcel", json={"reason": "cash", "language": "ta", "name": "Meena"}).json()["id"]
    state = world.api.get(f"/api/chat/{chat_id}").json()
    assert "வணக்கம் Meena" in state["messages"][0]["text"] and len(state["suggestions"]) == 3
    assert store.get(chat_id).source == "test"


def test_pages_are_served_with_safe_headers(world):
    for path in ("/login", "/chat/anything"):
        answer = world.api.get(path)
        assert answer.status_code == 200 and "default-src 'self'" in answer.headers["content-security-policy"]
        assert answer.headers["referrer-policy"] == "no-referrer"
        assert world.api.get("/static/app.css").headers["cache-control"] == "no-cache"
        assert not re.search(r"<script(?![^>]*\bsrc=)|\son\w+=|\sstyle=", answer.text), "nothing inline: the policy would block it"
