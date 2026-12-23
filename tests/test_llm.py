"""Claude is replaced by a stand-in here, so these tests are free and need no key."""
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from app import db, llm
from app.llm import Reading
from app.texts import T
from tests.test_app import chat, world  # noqa: F401  (world is a fixture)

NOTHING = dict(language="unclear", stop_messages=False, abusive=False, asks_money_off=False, wants_person=False,
               cancels_order=False, refuses_to_cancel=False, pay_online=False, answer="neither", days_from_today=None, slot=None)
USAGE = SimpleNamespace(input_tokens=1000, output_tokens=100, cache_read_input_tokens=0, cache_creation_input_tokens=0)


@pytest.fixture
def claude(monkeypatch):
    """claude.says(...) sets the answer. claude.prompts holds everything that was sent."""
    fake = SimpleNamespace(prompts=[], result=None)

    def parse(**request):
        fake.prompts.append(request["messages"][0]["content"])
        if isinstance(fake.result, Exception):
            raise fake.result
        return fake.result

    def says(stop_reason="end_turn", **facts):
        fake.result = SimpleNamespace(stop_reason=stop_reason, usage=USAGE, parsed_output=Reading(**(NOTHING | facts)))

    fake.says = says
    says()
    monkeypatch.setenv("LLM_PROVIDER", "claude")
    monkeypatch.setattr(llm, "_client", SimpleNamespace(messages=SimpleNamespace(parse=parse)))
    monkeypatch.setattr(llm, "_failures", 0)
    monkeypatch.setattr(llm, "_paused_until", 0.0)
    return fake


def test_claude_reads_what_the_rules_miss(world, claude):
    world()
    claude.says(language="en", cancels_order=True)
    _, reply = chat(world, "AWB003", "Changed my mind, keep it")
    assert reply == T["en"]["confirm_rto"].format(brand="Demo Store") and not world.fake.applied


@pytest.mark.parametrize("days,booked", [(2, True), (4, False), (6, False), (-3, False), (10 ** 9, False)])
def test_booking_rules_stay_in_code(world, claude, days, booked):
    world()  # Monday, so 6 days ahead is a Sunday
    claude.says(language="en", days_from_today=days, slot="morning")
    _, reply = chat(world, "AWB000", "some day soonish")
    assert (T["en"]["bad_date"] not in reply) == booked


@pytest.mark.parametrize("text", [
    "12, Anna Salai, Chennai 600002", "Lakshmi Nivas, Thiruvanmiyur", "opposite Murugan temple", "pin is 60000",
    "I live in Gandhi Nagar now", "மகாத்மா தெரு", "गली 5"])
def test_addresses_are_never_sent(world, claude, text):
    world()
    chat(world, "AWB001", text)
    assert claude.prompts == []


def test_landmark_answer_is_never_sent(world, claude):
    world()
    chat(world, "AWB001", "12, Anna Salai, Chennai 600002", "Spencer Plaza")
    assert claude.prompts == []


def test_personal_details_are_masked(world, claude):
    world()
    chat(world, "AWB000", "This is Customer, reach me at 98765 43210 or a.b@x.in whenever")
    assert len(claude.prompts) == 1
    for secret in ("Customer", "98765", "43210", "a.b@x.in", "AWB000"):
        assert secret not in claude.prompts[0]


def test_stop_and_plain_yes_skip_claude(world, claude):
    world()
    chat(world, "AWB000", "STOP")
    claude.says(days_from_today=1, slot="evening")
    chat(world, "AWB006", "get it here tmrw late", "yes")
    assert len(claude.prompts) == 1 and len(world.fake.applied) == 2


ERRORS = [
    anthropic.APITimeoutError(request=httpx2.Request("POST", "https://x")),
    anthropic.InternalServerError("down", response=httpx2.Response(500, request=httpx2.Request("POST", "https://x")), body=None),
    anthropic.AuthenticationError("bad key", response=httpx2.Response(401, request=httpx2.Request("POST", "https://x")), body=None),
    TypeError("no credentials"),
    SimpleNamespace(stop_reason="refusal", usage=USAGE, parsed_output=None),
    SimpleNamespace(stop_reason="schema_enforcement_failed", usage=USAGE, parsed_output=None),
]


@pytest.mark.parametrize("failure", ERRORS, ids=lambda e: getattr(e, "stop_reason", type(e).__name__))
def test_rules_take_over_when_claude_fails(world, claude, failure):
    world()
    claude.result = failure
    chat(world, "AWB000", "please come tomorrow evening", "yes")
    assert world.fake.applied == [("AWB000", "reattempt", {"date": "2026-12-22", "slot": "evening"})]


def test_an_outage_does_not_slow_every_message(world, claude):
    world()
    claude.result = ERRORS[0]
    for awb in ("AWB000", "AWB006", "AWB012", "AWB018", "AWB024"):
        chat(world, awb, "please come tomorrow evening")
    assert len(claude.prompts) == 3


def test_cost_is_counted(world, claude):
    world()
    claude.says(language="en", days_from_today=1, slot="evening")
    chat(world, "AWB000", "get it here tmrw late", "yes")
    assert db.one("SELECT usd FROM llm_calls")["usd"] == pytest.approx(0.006)  # 1000 in at $4, 100 out at $20


def test_off_by_default(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    assert not llm.enabled()
