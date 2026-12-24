"""The TMS client against a sandbox that fails on purpose."""
import httpx
import pytest

from app import settings, tms
from simulator import Sandbox


class FakeTime:
    """A clock that only moves when somebody sleeps, so tests never really wait."""

    def __init__(self):
        self.now = 0.0

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def connect(sandbox, key="k", time=None):
    time = time or FakeTime()
    return tms.TMS(key, transport=httpx.MockTransport(sandbox), clock=time.clock, sleep=time.sleep)


def tomorrow(sandbox):
    """The next day the TMS accepts."""
    from datetime import timedelta
    day = sandbox.now().date() + timedelta(days=1)
    return (day if day.weekday() != 6 else day + timedelta(days=1)).isoformat()


def test_reads_every_page_despite_errors():
    client = connect(Sandbox(error_rate=0.3, seed=4))
    assert len({e["awb"] for e in client.open_ndrs()}) == 60


def test_event_has_what_the_agent_needs_and_no_phone():
    sandbox = Sandbox()
    client = connect(sandbox)
    event = client.ndr(sandbox.awb("k", "COD_NOT_READY"))
    parcel = tms.parcel_of(event)
    assert parcel["reason"] == "cash" and parcel["item"] == "Kurta" and parcel["amount"] == 399
    assert tms.phone_of(event) not in str(parcel)


@pytest.mark.parametrize("seed", range(40))
def test_a_lost_answer_never_books_twice(seed):
    sandbox = Sandbox(error_rate=0.2, lose_rate=0.6, seed=seed)
    client, awb = connect(sandbox), sandbox.awb("k", "CUSTOMER_NOT_REACHABLE")
    slot = {"date": tomorrow(sandbox), "slot": "evening"}
    state, _ = client.write(awb, "reattempt", slot, key="c1-1")
    assert tms.shows(state, "reattempt", slot)
    assert len(sandbox.history("k", awb)) == 1


def test_a_new_key_would_book_twice():
    """Why every change keeps one key for life. This is what the client must never do."""
    sandbox = Sandbox()
    client, awb = connect(sandbox), sandbox.awb("k", "CUSTOMER_NOT_REACHABLE")
    slot = {"date": tomorrow(sandbox), "slot": "evening"}
    client.write(awb, "reattempt", slot, key="one")
    client.write(awb, "reattempt", slot, key="two")
    assert len(sandbox.history("k", awb)) == 2


def test_refusals_are_not_retried():
    sandbox = Sandbox()
    client, awb = connect(sandbox), sandbox.awb("k", "ADDRESS_ISSUE")
    before = sandbox.calls
    with pytest.raises(tms.Refused) as refused:
        client.write(awb, "address", {"address": "12, Hill Road", "pincode": "999999"}, key="a")
    assert refused.value.code == "NOT_SERVICEABLE" and sandbox.calls == before + 1
    with pytest.raises(tms.Refused):
        client.ndr("NOPE")
    with pytest.raises(tms.Refused) as refused:
        connect(sandbox, key="wrong").ndr(awb)
    assert refused.value.status == 401


def test_gives_up_when_the_tms_is_down():
    time = FakeTime()
    client = connect(Sandbox(error_rate=1), time=time)
    with pytest.raises(tms.Unreachable):
        client.shipment("X")
    assert 60 < time.now <= 80


def test_waits_as_long_as_the_tms_asks():
    """The contest's own calls use the same key, so the limit can be reached even when we behave."""
    asked = []

    def busy_once(request):
        asked.append(time.now)
        return httpx.Response(429, headers={"Retry-After": "55"}) if len(asked) == 1 else httpx.Response(200, json={"ok": 1})
    time = FakeTime()
    tms.TMS("k", transport=httpx.MockTransport(busy_once), clock=time.clock, sleep=time.sleep).shipment("X")
    assert asked == [0, 55]


def test_never_more_than_the_limit_in_any_minute(monkeypatch):
    monkeypatch.setattr(tms, "_pincodes", {})
    time, sent = FakeTime(), []

    def answer(request):
        sent.append(time.now)
        return httpx.Response(200, json={"serviceable": True})
    client = tms.TMS("k", transport=httpx.MockTransport(answer), clock=time.clock, sleep=time.sleep)
    for n in range(100):
        client.delivers_to(str(400000 + n))
    assert all(sum(start <= t < start + 60 for t in sent) <= tms.OURS for start in sent)


def test_background_work_leaves_room_for_customers():
    time = FakeTime()
    limiter = tms.Limiter(time.clock)
    assert [limiter.take(background=True) for _ in range(tms.BACKGROUND)] == [0] * tms.BACKGROUND
    assert limiter.take(background=True) > 0
    assert [limiter.take(background=False) for _ in range(tms.OURS - tms.BACKGROUND)] == [0] * (tms.OURS - tms.BACKGROUND)
    assert limiter.take(background=False) > 0


def test_pincodes_are_checked_once(monkeypatch):
    monkeypatch.setattr(tms, "_pincodes", {})
    sandbox = Sandbox()
    client = connect(sandbox)
    assert [client.delivers_to(p) for p in ("560038", "999999", "41102", "560038")] == [True, False, False, True]
    assert sandbox.calls == 3
    assert connect(sandbox, key="another").delivers_to("560038") and sandbox.calls == 3


def test_city_follows_the_pincode():
    sandbox = Sandbox()
    client, awb = connect(sandbox), sandbox.awb("k", "ADDRESS_ISSUE")
    client.write(awb, "address", {"address": "12, Hill Road", "landmark": "SBI ATM", "pincode": "560038"}, key="a")
    assert sandbox.parcel("k", awb)["address"] == {"line1": "12, Hill Road", "landmark": "SBI ATM", "city": "Bengaluru", "pincode": "560038"}


def test_an_old_slot_after_a_return_is_not_a_booking():
    shipment = {"status": "RTO_CONFIRMED", "next_attempt": {"date": "2026-12-25", "slot": "morning"}}
    assert not tms.shows(shipment, "reattempt", {"date": "2026-12-25", "slot": "morning"})


# The same checks against the real sandbox: uv run --env-file .env pytest -m live

@pytest.mark.live
def test_the_real_sandbox_matches_our_copy():
    """If this fails, the TMS changed and simulator.py must follow."""
    key = settings.get("TMS_API_KEY")
    assert key, "set TMS_API_KEY"
    real, copy = tms.TMS(key), connect(Sandbox())
    day = tomorrow(Sandbox())
    changes = [("address", {"address": "12, Hill Road", "landmark": "SBI ATM", "pincode": "560038"}), ("prepaid", {}),
               ("reattempt", {"date": day, "slot": "evening"}), ("return", {}), ("opt_out", {})]
    shapes = []
    for client in (real, copy):
        event = client.new_test_parcel("address", "ta", "Contract Test")
        awb, seen = event["awb"], [sorted(event), sorted(event["customer"]), sorted(event["address"])]
        for bad in ({"address": "x", "pincode": "999999"}, {"address": "x", "pincode": "41102"}):
            with pytest.raises(tms.Refused) as refused:
                client.write(awb, "address", bad, key=f"{awb}-{bad['pincode']}")
            seen.append(refused.value.code)
        for n, (action, details) in enumerate(changes):
            state, replay = client.write(awb, action, details, key=f"{awb}-{n}")
            again, replayed = client.write(awb, action, details, key=f"{awb}-{n}")
            assert tms.shows(state, action, details) and again == state and replayed
            seen.append(sorted(state))
        seen.append([t["event"] for t in client.shipment(awb)["timeline"]])
        with pytest.raises(tms.Refused) as refused:  # nothing may change after an opt-out
            client.write(awb, "return", {}, key=f"{awb}-late")
        shapes.append(seen + [refused.value.code])
    assert shapes[0] == shapes[1]
    assert shapes[0][3:5] == ["NOT_SERVICEABLE", "BAD_PINCODE"] and shapes[0][-1] == "OPTED_OUT"
