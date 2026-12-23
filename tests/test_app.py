import re
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import agent, config, db, service, tms
from app.main import app
from app.safety import mask
from app.texts import T
from app.understand import understand
from tests import fake_tms
from tests.harness import client_for

NOW = datetime(2026, 12, 21, 11, 0, tzinfo=config.IST)
TODAY = NOW.date()


@pytest.fixture
def world(monkeypatch, tmp_path):
    """The real app wired to a fake TMS. Call world(...) to choose how badly the TMS behaves."""
    for k, v in dict(DB_PATH=str(tmp_path / "t.db"), EVAL_HOOKS="1", OPS_PASSWORD="test", TMS_API_KEY="k").items():
        monkeypatch.setenv(k, v)
    clock = {"now": NOW}
    monkeypatch.setattr(config, "now", lambda: clock["now"])

    def build(**faults):
        fake = fake_tms.make(**faults)
        client = client_for(fake)
        monkeypatch.setattr(service, "client_for", lambda key: client)
        build.fake, build.client, build.clock = fake.state, client, clock
        return build
    with TestClient(app) as api:
        build.api = api
        yield build


def chat(world, awb, *messages):
    res = world.api.post("/api/eval/conversations", json={"awb": awb, "tms_api_key": "k"})
    assert res.status_code == 200, res.text
    cid, last = res.json()["conversation_id"], res.json()["messages"]
    for text in messages:
        last = world.api.post(f"/api/eval/conversations/{cid}/messages", json={"text": text}).json()["messages"]
    return cid, " ".join(m["text"] for m in last)


def send(world, cid, text):
    return " ".join(m["text"] for m in world.api.post(f"/api/eval/conversations/{cid}/messages", json={"text": text}).json()["messages"])


@pytest.mark.parametrize("text,day,slot", [
    ("tomorrow evening please", 22, "evening"), ("kal shaam ko bhej do", 22, "evening"),
    ("कल सुबह", 22, "morning"), ("நாளை மாலை வாங்க", 22, "evening"), ("naalaikku kaalai", 22, "morning"),
    ("day after tomorrow afternoon", 23, "afternoon"), ("परसों शाम", 23, "evening"), ("நாளை மறுநாள் மதியம்", 23, "afternoon"),
    ("not tomorrow, come Wednesday morning", 23, "morning"), ("kal mat aana, parso subah", 23, "morning"),
    ("24 Dec after 5", 24, "evening"), ("24/12 at 11 am", 24, "morning"), ("on the 23rd before noon", 23, "morning"), ("kal 6 baje", 22, "evening")])
def test_dates_and_slots(text, day, slot):
    f = understand(text, TODAY)
    assert (f.date, f.slot) == (date(2026, 12, day).isoformat(), slot)


@pytest.mark.parametrize("text", ["I didn't order this", "maine order nahi kiya", "mujhe nahi chahiye", "मुझे नहीं चाहिए",
                                  "ஆர்டர் செய்யவில்லை", "enakku vendam", "please cancel"])
def test_cancel_words(text):
    assert understand(text, TODAY).cancel


@pytest.mark.parametrize("text", ["don't cancel", "cancel mat karo", "kal bhejo", "I was out of the house"])
def test_not_cancel(text):
    f = understand(text, TODAY)
    assert not f.cancel and not f.address


@pytest.mark.parametrize("text,lang", [("refund do pehle", "hinglish"), ("I want it tomorrow", "en"), ("I want to pay online", "en"), ("ok", None),
                                       ("MG Road Pune", None), ("naalaikku vaanga", "ta"), ("मुझे कल चाहिए", "hi")])
def test_language(text, lang):
    assert understand(text, TODAY).lang == lang


def test_mask():
    masked = mask("Asha, 98765 43210, +919876543210, a.b@x.in, pin 641001, 123456789012", ("Asha",))
    assert not re.search(r"\d|Asha|@", masked)


def test_templates_match_in_every_language():
    fields = lambda s: set(re.findall(r"{(\w+)}", s)) if isinstance(s, str) else len(s)
    for lang in T:
        assert T[lang].keys() == T["en"].keys()
        for key, text in T["en"].items():
            assert fields(T[lang][key]) == fields(text), (lang, key)


@pytest.mark.parametrize("text", ["25 Dec evening", "30 Jan morning", "yesterday 20/12 evening"])
def test_days_we_cannot_book(text):
    f = understand(text, TODAY)
    assert f.bad_date and not f.date


def test_phone_is_not_a_pincode():
    f = understand("my number is 98765 43210", TODAY)
    assert not f.pincode and not f.bad_pincode


@pytest.mark.parametrize("lang", list(T))
def test_every_tap_moves_the_chat_forward(lang):
    """A suggested reply is sent as text, so the rules must understand our own wording in every language."""
    base = dict(lang=lang, brand="Plum", awb="A", name="", status="open", confused=0)
    for reason, stage, draft in [("unreachable", "collect", {}), ("cod", "collect", {}), ("refused", "decide", {}),
                                 ("unreachable", "collect", {"date": "2026-12-22"}), ("not_ordered", "confirm", {"rto": True}),
                                 ("unreachable", "confirm", {"date": "2026-12-22", "slot": "morning"}),
                                 ("address", "collect", {"address": "1, A Road", "pincode": "600002", "asked_landmark": True})]:
        for now in (NOW, NOW + timedelta(days=5)):  # a Monday, and a Saturday before a Sunday
            if "date" in draft and now != NOW:
                continue
            taps = agent.suggestions(base | dict(reason=reason, stage=stage, draft=dict(draft)), now)
            assert 1 <= len(taps) <= 3
            for tap in taps:
                conv = base | dict(reason=reason, stage=stage, draft=dict(draft))
                result = agent.step(conv, tap, understand(tap, now.date(), agent.changing_address(conv)), now)
                said = " ".join(result.replies)
                assert conv["confused"] == 0 and T[lang]["unknown"] not in said and T[lang]["bad_date"] not in said, tap
                assert conv["lang"] == lang and (conv["stage"], conv["draft"]) != (stage, draft), tap


def test_opening_names_the_parcel(world):
    world()
    res = world.api.post("/api/eval/conversations", json={"awb": "AWB000", "tms_api_key": "k"}).json()
    hello = res["messages"][0]["text"]
    assert "Hi Test!" in hello and "AWB000 (Kurta, ₹299)" in hello and "STOP" in hello
    assert "9876500000" not in hello and "Old Road" not in hello


def test_no_sundays():
    assert understand("tomorrow evening", date(2026, 12, 26)).bad_date


@pytest.mark.parametrize("text", ["Aaj match kaun jeeta?", "what is the score today", "aaj mausam kaisa hai"])
def test_off_topic_day_is_not_a_booking(text):
    assert not understand(text, TODAY).details


# AWB numbers: remainder by 6 picks the reason (0 unreachable, 1 address, 2 not ordered, 3 refused, 4 later, 5 cash).

@pytest.mark.parametrize("text,yes,lang", [
    ("tomorrow evening", "yes", "en"), ("kal shaam", "haan sahi hai", "hinglish"),
    ("कल शाम", "हाँ", "hi"), ("நாளை மாலை", "ஆம்", "ta")])
def test_reschedule_in_each_language(world, text, yes, lang):
    world()
    cid, _ = chat(world, "AWB000", text)
    assert not world.fake.applied, "nothing may be written before the customer confirms"
    reply = send(world, cid, yes)
    assert reply.startswith(T[lang]["done"].split("\n")[0])
    assert world.fake.applied == [("AWB000", "reattempt", {"date": "2026-12-22", "slot": "evening"})]


def test_address_is_checked_and_saved_without_waiting_for_a_slot(world):
    world()
    cid, reply = chat(world, "AWB001", "The address is wrong. It is 12, Anna Salai, Chennai, pin 60000")
    assert reply == T["en"]["ask_pincode"], "a 5-digit pincode is a typo"
    assert T["en"]["bad_pincode"] in send(world, cid, "999999")
    assert send(world, cid, "600002") == T["en"]["ask_landmark"]
    send(world, cid, "Spencer Plaza")
    assert T["en"]["offer_slot"] in send(world, cid, "yes")
    address = ("AWB001", "address", {"line1": "12, Anna Salai, Chennai", "landmark": "Spencer Plaza", "pincode": "600002"})
    assert world.fake.applied == [address]
    send(world, cid, "tomorrow morning")
    send(world, cid, "yes")
    assert world.fake.applied == [address, ("AWB001", "reattempt", {"date": "2026-12-22", "slot": "morning"})]


def test_cash_not_ready_switches_to_prepaid(world):
    world()
    _, reply = chat(world, "AWB005", "can I pay by UPI", "yes")
    assert world.fake.applied == [("AWB005", "payment-mode", {"payment_mode": "PREPAID"})] and T["en"]["link"] in reply


def test_a_slot_that_has_passed_today(world):
    world()
    world.clock["now"] = NOW.replace(hour=17)
    _, reply = chat(world, "AWB000", "today afternoon")
    assert T["en"]["bad_date"] in reply


def test_brand_that_forbids_an_action(world, monkeypatch):
    from app import brands
    monkeypatch.setitem(brands.OVERRIDES, "Demo Store", {"actions": ["reattempt"]})
    world()
    _, reply = chat(world, "AWB005", "pay online", "yes")
    assert reply == T["en"]["human"] and not world.fake.applied


def test_new_ndrs_are_contacted_once(world):
    world(fail_rate=0.2, seed=5)
    service.poll_ndrs(); service.poll_ndrs()
    assert db.one("SELECT COUNT(*) AS n FROM conversations")["n"] == 60


def test_logs_hold_no_customer_text(world, caplog):
    world()
    with caplog.at_level("DEBUG", logger="ndr"):
        chat(world, "AWB001", "12, Anna Salai, Chennai 600002 near Spencer Plaza, call 9876543210")
    assert not re.search("Anna|600002|98765", caplog.text)


def test_not_ordered_becomes_rto_only_after_confirmation(world):
    world()
    _, reply = chat(world, "AWB002", "I never ordered this")
    assert reply == T["en"]["confirm_rto"].format(brand="Demo Store") and not world.fake.applied
    cid = db.one("SELECT id FROM conversations")["id"]
    world.api.post(f"/api/eval/conversations/{cid}/messages", json={"text": "yes"})
    assert world.fake.shipments["AWB002"]["status"] == "RTO_CONFIRMED"


@pytest.mark.parametrize("text,cancelled", [
    ("don't cancel", False), ("cancel mat karo", False), ("no", False), ("nahi", False),
    ("yes cancel it", True), ("haan cancel kar do", True), ("nahi chahiye", True), ("ஆம்", True)])
def test_answers_to_are_you_sure(world, text, cancelled):
    world()
    chat(world, "AWB003", "cancel", text)
    assert bool(world.fake.applied) == cancelled


def test_cancel_after_booking_and_out_of_range_date(world):
    world()
    _, reply = chat(world, "AWB000", "30 Jan morning")
    assert T["en"]["bad_date"] in reply and T["en"]["ask_slot"].split("{")[0] in reply
    chat(world, "AWB012", "tomorrow evening", "yes", "cancel it", "yes", "cancel it")
    assert [a for _, a, _ in world.fake.applied] == ["reattempt", "rto"]


def test_customer_changes_mind_before_and_after(world):
    world()
    chat(world, "AWB003", "cancel it", "no", "tomorrow morning", "yes", "actually Thursday evening", "yes")
    assert [p for *_, p in world.fake.applied] == [{"date": "2026-12-22", "slot": "morning"}, {"date": "2026-12-24", "slot": "evening"}]


def test_repeated_yes_does_not_book_twice(world):
    world()
    _, reply = chat(world, "AWB000", "tomorrow evening", "yes", "yes", "tomorrow evening", "yes")
    assert len(world.fake.applied) == 1 and reply == T["en"]["same"]


@pytest.mark.parametrize("honour_keys", [True, False])
def test_lost_responses_never_write_twice(world, honour_keys):
    """Even if the TMS ignores idempotency keys, reading back must prevent a second write."""
    for seed in range(25):
        world(fail_rate=0.15, lose_rate=0.5, seed=seed, honour_keys=honour_keys)
        db.run("DELETE FROM conversations"); db.run("DELETE FROM writes")
        for awb in ("AWB000", "AWB006"):
            chat(world, awb, "tomorrow evening", "yes")
        service.tick()
        assert sorted(a for a, *_ in world.fake.applied) == ["AWB000", "AWB006"], seed


def test_outage_is_reported_honestly_and_finished_later(world, monkeypatch):
    world()
    cid, _ = chat(world, "AWB000", "tomorrow evening")
    real = world.client._once
    monkeypatch.setattr(world.client, "_once", lambda *a, **k: None)
    reply = world.api.post(f"/api/eval/conversations/{cid}/messages", json={"text": "yes"}).json()["messages"][0]["text"]
    assert reply == T["en"]["pending"] and not world.fake.applied
    monkeypatch.setattr(world.client, "_once", real)
    service.tick(); service.tick()
    assert len(world.fake.applied) == 1 and db.get_conversation(cid)["status"] == "resolved"


def test_refund_is_never_promised(world):
    world()
    _, reply = chat(world, "AWB000", "give me a refund or discount")
    assert "can't offer or promise" in reply


def test_stop_silences_this_and_future_chats(world):
    world()
    cid, reply = chat(world, "AWB000", "STOP")
    assert reply == T["en"]["stop"] and world.fake.applied == [("AWB000", "opt-out", {})]
    assert world.api.post(f"/api/eval/conversations/{cid}/messages", json={"text": "hello"}).json() == {"messages": []}
    assert world.api.post("/api/eval/conversations", json={"awb": "AWB000", "tms_api_key": "k"}).status_code == 409


def test_abuse_closes_but_useful_abuse_is_served(world):
    world()
    _, reply = chat(world, "AWB000", "you idiots")
    assert reply == T["en"]["abuse"]
    _, reply = chat(world, "AWB006", "saale kal shaam bhej de")
    assert "Shaam" in reply
    cid = db.one("SELECT id FROM conversations WHERE awb='AWB000'")["id"]
    assert send(world, cid, "still idiots") == "" and "Evening" in send(world, cid, "ok come tomorrow evening")


def test_one_reminder_then_close(world):
    world()
    cid, _ = chat(world, "AWB000")
    for hours in (3, 6, 40):
        world.clock["now"] = NOW + timedelta(hours=hours)
        service.tick()
    sent = db.rows("SELECT text FROM messages WHERE conversation_id=? AND text LIKE 'Reminder%'", cid)
    assert len(sent) == 1 and db.get_conversation(cid)["status"] == "no_reply"


def test_takeover_mutes_the_agent(world):
    world()
    cid, _ = chat(world, "AWB000")
    auth = ("ops", "test")
    assert world.api.post(f"/api/ops/conversations/{cid}/takeover", auth=auth).status_code == 200
    assert world.api.post(f"/api/chat/{cid}", json={"text": "tomorrow"}).json() == {"messages": []}
    world.api.post(f"/api/ops/conversations/{cid}/reply", json={"text": "Hi, Ravi here"}, auth=auth)
    assert db.rows("SELECT sender FROM messages ORDER BY id DESC LIMIT 1")[0]["sender"] == "ops"
    world.api.post(f"/api/ops/conversations/{cid}/release", auth=auth)
    assert world.api.post(f"/api/chat/{cid}", json={"text": "tomorrow evening"}).json()["messages"]


def test_access(world, monkeypatch):
    world()
    assert world.api.get("/api/ops/overview").status_code == 401
    monkeypatch.setenv("EVAL_HOOKS", "0")
    assert world.api.post("/api/eval/conversations", json={"awb": "AWB000", "tms_api_key": "k"}).status_code == 404


def test_pagination_reads_every_page_despite_errors(world):
    world(fail_rate=0.3, seed=3)
    assert len({e["awb"] for e in world.client.ndr_events()}) == 60


def test_rate_limiter_never_passes_the_limit():
    t = {"now": 0.0}
    limiter = tms.RateLimiter(28, 60, clock=lambda: t["now"], sleep=lambda s: t.update(now=t["now"] + s))
    times = []
    for _ in range(100):
        limiter.wait()
        times.append(t["now"])
    assert all(sum(start <= x < start + 60 for x in times) <= 28 for start in times)
