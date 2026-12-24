"""Voice calls: rung after an unanswered reminder or by the team, and answered with a keypad."""
import pytest

from app import store
from app.wording import CALL

TUESDAY = "2026-12-22"


def press(world, chat_id, *keys):
    for key in keys:
        answer = world.api.post(f"/api/call/{chat_id}", json={"key": key})
        assert answer.status_code == 200, answer.text
    return answer.json()


@pytest.fixture
def rung(world):
    """Start a chat, let the team ring the customer, and return the chat id and the AWB."""
    world.sign_in()

    def ring(reason, *texts, language="en"):
        chat_id, awb = world.chat(reason, *texts, language=language)
        world.ops(chat_id, "call")
        assert world.api.get(f"/api/chat/{chat_id}").json()["ringing"]
        return chat_id, awb
    return ring


def kinds(chat_id):
    return [e["kind"] for e in store.timeline_of(store.get(chat_id))]


def test_silence_leads_to_one_reminder_one_call_then_the_team(world, monkeypatch):
    monkeypatch.setenv("VOICE_CALLS", "1")
    chat_id, _ = world.chat("unreachable")
    world.wait(minutes=61)
    assert store.get(chat_id).call == ""
    world.wait(minutes=61)
    assert store.get(chat_id).call == "ringing"
    world.wait(minutes=2)
    world.wait(hours=5)
    assert store.get(chat_id).case.status == "ops" and store.get(chat_id).case.note == "no reply"
    assert (kinds(chat_id).count("reminder"), kinds(chat_id).count("call_started"), kinds(chat_id).count("call_missed")) == (1, 1, 1)


def test_the_agent_does_not_call_at_night_but_the_team_may(world, monkeypatch):
    monkeypatch.setenv("VOICE_CALLS", "1")
    chat_id, _ = world.chat("unreachable")
    world.wait(hours=9)   # 20:00, the reminder
    world.wait(hours=2)   # 22:00, too late to call
    assert store.get(chat_id).case.status == "ops" and store.get(chat_id).call == ""
    world.sign_in()
    world.ops(chat_id, "call")
    assert store.get(chat_id).call == "ringing"


@pytest.mark.parametrize("language,spoken", [("en", "en"), ("hinglish", "hi"), ("hi", "hi"), ("ta", "ta")])
def test_booking_by_keypad(world, rung, language, spoken):
    chat_id, awb = rung("unreachable", language=language)
    first = press(world, chat_id, "answer")
    assert first["language"] == spoken and first["keys"] == ["0", "1", "2", "3", "9"]
    asked = press(world, chat_id, "1", "3")
    assert asked["keys"] == ["1", "2"] and world.history(awb) == [], "nothing is sent before the customer confirms"
    end = press(world, chat_id, "1")
    assert end["over"] and end["say"] == CALL["bye_done"][spoken]
    assert world.history(awb) == [f"REATTEMPT_SCHEDULED {TUESDAY} evening: Agreed with the customer in chat"]
    assert store.messages_of(chat_id)[-1]["text"].startswith("✅"), "the chat keeps a written record"
    assert len(store.messages_of(chat_id)) == 3, "but not every question of the call"


def test_no_starts_the_choices_again(world, rung):
    chat_id, awb = rung("unreachable")
    assert press(world, chat_id, "answer", "1", "3", "2")["keys"] == ["0", "1", "2", "3", "9"]
    press(world, chat_id, "1", "1", "1")
    assert world.history(awb)[0].startswith(f"REATTEMPT_SCHEDULED {TUESDAY} morning")


def test_paying_online_goes_on_to_ask_for_a_day(world, rung):
    chat_id, awb = rung("cash")
    after = press(world, chat_id, "answer", "2", "1")
    assert after["say"].startswith(CALL["saved"]["en"]) and "2" not in after["keys"] and not after["over"]
    press(world, chat_id, "1", "2", "1")
    assert [h.split()[0] for h in world.history(awb)] == ["PAYMENT_LINK_SENT", "REATTEMPT_SCHEDULED"]


@pytest.mark.parametrize("keys,event,status", [("31", "RTO_CONFIRMED", "done"), ("0", "CUSTOMER_OPTED_OUT", "opted_out"), ("9", None, "ops")])
def test_other_choices(world, rung, keys, event, status):
    chat_id, awb = rung("refused")
    assert press(world, chat_id, "answer", *keys)["over"]
    assert [h.split()[0] for h in world.history(awb)] == ([event] if event else []) and store.get(chat_id).case.status == status


def test_an_address_is_asked_for_in_chat_and_never_read_out(world, rung):
    chat_id, awb = rung("address")
    first = press(world, chat_id, "answer")
    assert CALL["address"]["en"] in first["say"] and first["keys"] == ["0", "3", "9"]
    press(world, chat_id, "hangup")
    world.say(chat_id, "12, Hill Road, Bandra 400050 near Lilavati")
    world.ops(chat_id, "call")
    said = press(world, chat_id, "answer")["say"]
    assert CALL["got_address"]["en"] in said and "Hill Road" not in said
    assert not press(world, chat_id, "1")["over"], "the address is saved, and a day is still needed"
    assert world.history(awb) == ["ADDRESS_UPDATED 12, Hill Road, Bandra, 400050"]


def test_a_declined_call_goes_to_the_team_and_the_chat_still_works(world, rung):
    chat_id, _ = rung("unreachable")
    press(world, chat_id, "decline")
    assert store.get(chat_id).case.status == "ops"
    assert "Evening" in world.say(chat_id, "come tomorrow evening") and store.get(chat_id).case.status == "open"


def test_wrong_keys_and_calls_that_go_dead(world, rung):
    chat_id, _ = rung("unreachable")
    assert world.api.post(f"/api/call/{chat_id}", json={"key": "1"}).status_code == 409, "not answered yet"
    assert press(world, chat_id, "answer", "7")["say"].startswith(CALL["wrong_key"]["en"])
    world.ops(chat_id, "call", status=409)
    world.wait(minutes=6)
    assert store.get(chat_id).call == "over" and store.get(chat_id).case.status == "ops"
    assert world.api.post(f"/api/call/{chat_id}", json={"key": "x"}).status_code == 422


def test_taking_over_ends_the_call(world, rung):
    chat_id, _ = rung("unreachable")
    press(world, chat_id, "answer")
    world.ops(chat_id, "takeover")
    end = press(world, chat_id, "1")
    assert end["over"] and end["say"] == CALL["bye_person"]["en"]


@pytest.mark.parametrize("seed", range(8))
def test_lost_answers_never_book_twice_by_phone(world, rung, seed):
    world.new_tms(error_rate=0.15, lose_rate=0.6, seed=seed)
    chat_id, awb = rung("unreachable")
    press(world, chat_id, "answer", "1", "3", "1")
    assert len(world.history(awb)) == 1


def test_when_the_tms_is_down_the_caller_says_so(world, rung):
    chat_id, awb = rung("unreachable")
    press(world, chat_id, "answer", "1", "3")
    world.sandbox.error_rate = 1
    assert press(world, chat_id, "1")["say"] == CALL["bye_pending"]["en"]
    world.sandbox.error_rate = 0
    world.wait(minutes=20)
    assert len(world.history(awb)) == 1 and store.messages_of(chat_id)[-1]["text"].startswith("✅")
