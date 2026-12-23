"""Voice calls: started after an unanswered reminder, answered with a keypad."""
from datetime import timedelta

import pytest

from app import config, db, service, voice
from app.texts import T
from tests.test_app import NOW, chat, world  # noqa: F401  (world is a fixture)

AUTH = ("ops", "test")


def press(world, cid, *keys):
    for key in keys:
        res = world.api.post(f"/api/call/{cid}", json={"key": key})
        assert res.status_code == 200, res.text
    return res.json()


def called(world, awb, *messages):
    cid, _ = chat(world, awb, *messages)
    assert world.api.post(f"/api/ops/conversations/{cid}/call", auth=AUTH).status_code == 200
    return cid


def silence(world, *hours):
    for h in hours:
        world.clock["now"] = NOW + timedelta(hours=h)
        service.tick()


def types(cid):
    return [e["type"] for e in db.rows("SELECT type FROM events WHERE conversation_id=? ORDER BY id", cid)]


def test_silent_customer_gets_one_reminder_one_call_then_ops(world, monkeypatch):
    monkeypatch.setenv("VOICE_CALLS", "1")
    world()
    cid, _ = chat(world, "AWB000")
    silence(world, 2)
    assert service.latest_call(cid) is None
    silence(world, 4)
    assert world.api.get(f"/api/chat/{cid}").json()["ringing"]
    silence(world, 4.05, 6, 8)
    assert db.get_conversation(cid)["status"] == "no_reply"
    assert types(cid).count("call_started") == 1 and "call_missed" in types(cid)


def test_no_calls_at_night_or_when_off(world, monkeypatch):
    world()
    cid, _ = chat(world, "AWB000")
    silence(world, 2, 4)
    assert service.latest_call(cid) is None and db.get_conversation(cid)["status"] == "no_reply"
    monkeypatch.setenv("VOICE_CALLS", "1")
    world.clock["now"] = NOW
    cid, _ = chat(world, "AWB006")
    silence(world, 9, 11)  # 20:00 reminder, 22:00 too late to call
    assert service.latest_call(cid) is None and db.get_conversation(cid)["status"] == "no_reply"
    assert world.api.post(f"/api/ops/conversations/{cid}/call", auth=AUTH).status_code == 409


@pytest.mark.parametrize("awb,lang", [("AWB000", "en"), ("AWB006", "hi"), ("AWB012", "ta")])
def test_booking_by_keypad(world, awb, lang):
    world()
    cid = called(world, awb)
    first = press(world, cid, "answer")
    assert first["lang"] == lang and first["keys"] == ["0", "1", "2", "3", "9"]
    asked = press(world, cid, "1", "3")
    assert asked["keys"] == ["1", "2"] and not world.fake.applied, "nothing is written before the customer confirms"
    end = press(world, cid, "1")
    assert end["ended"] and end["say"] == voice.V[lang]["done"]
    assert world.fake.applied == [(awb, "reattempt", {"date": "2026-12-22", "slot": "evening"})]
    assert T[lang]["evening"] in db.rows("SELECT text FROM messages WHERE conversation_id=? ORDER BY id DESC", cid)[0]["text"]


def test_hinglish_is_spoken_as_hindi(world):
    world()
    cid = called(world, "AWB000", "kaun bol raha hai bhai")
    assert db.get_conversation(cid)["lang"] == "hinglish" and press(world, cid, "answer")["lang"] == "hi"


def test_tomorrow_is_sunday(world):
    world()
    world.clock["now"] = NOW + timedelta(days=5)  # Saturday
    cid = called(world, "AWB000")
    assert "Monday" in press(world, cid, "answer")["say"]


def test_saying_no_starts_again(world):
    world()
    cid = called(world, "AWB000")
    assert press(world, cid, "answer", "1", "3", "2")["keys"] == ["0", "1", "2", "3", "9"]
    press(world, cid, "1", "1", "1")
    assert world.fake.applied == [("AWB000", "reattempt", {"date": "2026-12-22", "slot": "morning"})]


@pytest.mark.parametrize("awb,keys,action,status", [
    ("AWB005", "21", "payment-mode", "resolved"), ("AWB003", "31", "rto", "rto"),
    ("AWB000", "0", "opt-out", "opted_out"), ("AWB000", "9", None, "human")])
def test_other_choices(world, awb, keys, action, status):
    world()
    cid = called(world, awb)
    assert press(world, cid, "answer", *keys)["ended"]
    assert [a for _, a, _ in world.fake.applied] == ([action] if action else [])
    assert db.get_conversation(cid)["status"] == status


def test_cancel_then_no_writes_nothing(world):
    world()
    cid = called(world, "AWB003")
    press(world, cid, "answer", "3", "2", "hangup")
    assert not world.fake.applied and db.get_conversation(cid)["status"] == "no_reply"


def test_address_is_asked_for_in_chat_and_never_spoken(world):
    world()
    cid = called(world, "AWB001")
    first = press(world, cid, "answer")
    assert voice.V["en"]["address"] in first["say"] and first["keys"] == ["0", "3", "9"]
    press(world, cid, "hangup")
    for text in ("12, Anna Salai, Chennai 600002 near Spencer Plaza",):
        world.api.post(f"/api/chat/{cid}", json={"text": text})
    world.api.post(f"/api/ops/conversations/{cid}/call", auth=AUTH)
    said = press(world, cid, "answer")["say"]
    assert voice.V["en"]["got_address"] in said and "Salai" not in said
    press(world, cid, "1")
    assert [a for _, a, _ in world.fake.applied] == ["address"]


def test_declined_call_goes_to_ops_and_chat_still_works(world):
    world()
    cid = called(world, "AWB000")
    press(world, cid, "decline")
    assert db.get_conversation(cid)["status"] == "no_reply"
    world.api.post(f"/api/chat/{cid}", json={"text": "come tomorrow evening"})
    assert db.get_conversation(cid)["status"] == "open"


def test_wrong_keys_and_dead_calls(world):
    world()
    cid = called(world, "AWB000")
    assert world.api.post(f"/api/call/{cid}", json={"key": "1"}).status_code == 409  # not answered yet
    assert press(world, cid, "answer", "7")["say"].startswith(voice.V["en"]["invalid"])
    assert world.api.post(f"/api/call/{cid}", json={"key": "answer"}).status_code == 409
    assert world.api.post(f"/api/ops/conversations/{cid}/call", auth=AUTH).status_code == 409  # already on a call
    world.clock["now"] = NOW + timedelta(minutes=10)
    service.tick()
    assert service.latest_call(cid)["status"] == "ended"
    assert world.api.post(f"/api/call/{cid}", json={"key": "x"}).status_code == 422


def test_lost_responses_never_book_twice_by_phone(world):
    for seed in range(8):
        world(fail_rate=0.15, lose_rate=0.5, seed=seed, honour_keys=False)
        for table in ("conversations", "writes", "calls"):
            db.run(f"DELETE FROM {table}")
        cid = called(world, "AWB000")
        press(world, cid, "answer", "1", "3", "1")
        service.tick()
        assert len(world.fake.applied) == 1, seed


def test_ops_takeover_ends_the_call(world):
    world()
    cid = called(world, "AWB000")
    press(world, cid, "answer")
    world.api.post(f"/api/ops/conversations/{cid}/takeover", auth=AUTH)
    assert press(world, cid, "1") == {"say": voice.V["en"]["human"], "keys": [], "lang": "en", "ended": True}


def test_stop_covers_the_customers_other_parcels(world):
    world()
    world.fake.shipments["AWB006"]["customer"]["phone"] = world.fake.shipments["AWB000"]["customer"]["phone"]
    other, _ = chat(world, "AWB006")
    chat(world, "AWB000", "STOP")
    before = len(db.rows("SELECT id FROM messages WHERE conversation_id=?", other))
    silence(world, 2, 4)
    assert len(db.rows("SELECT id FROM messages WHERE conversation_id=?", other)) == before
    assert db.get_conversation(other)["status"] == "opted_out"


def test_voice_texts_match_in_every_language():
    assert all(voice.V[l].keys() == voice.V["en"].keys() for l in voice.V) and {"en", "hi", "ta"} == set(voice.V)
    assert set(T) - {"hinglish"} == set(voice.V) and config.IST
