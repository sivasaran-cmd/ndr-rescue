"""Claude is replaced by a stand-in here, so these tests are free and need no key."""
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from app import claude, store
from app.claude import Form
from app.wording import CHAT

EN = {key: by["en"] for key, by in CHAT.items()}
NOTHING = dict(language="unclear", stop_messages=False, abusive=False, asks_money_off=False, needs_person=False, asks_about_order=False,
               gives_parcel_back=False, wants_to_keep_it=False, pay_online=False, answer="neither", days_from_today=None, slot=None)
USAGE = SimpleNamespace(input_tokens=1000, output_tokens=100, cache_read_input_tokens=0, cache_creation_input_tokens=0)


@pytest.fixture
def ai(monkeypatch, world):
    """ai.says(...) sets the answer. ai.asked holds everything that was sent."""
    fake = SimpleNamespace(asked=[], answer=None)

    def parse(**request):
        fake.asked.append(request["messages"][0]["content"])
        if isinstance(fake.answer, Exception):
            raise fake.answer
        return fake.answer

    def says(**form):
        fake.answer = SimpleNamespace(stop_reason="end_turn", usage=USAGE, parsed_output=Form(**(NOTHING | form)))
    fake.says = says
    says()
    monkeypatch.setenv("LLM_PROVIDER", "claude")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-a-real-key")
    monkeypatch.setattr(claude, "_client", SimpleNamespace(messages=SimpleNamespace(parse=parse)))
    monkeypatch.setattr(claude, "_failures", 0)
    monkeypatch.setattr(claude, "_pause_until", 0.0)
    return fake


def test_claude_reads_what_the_rules_miss(world, ai):
    ai.says(language="en", gives_parcel_back=True)
    chat_id, awb = world.chat("refused", "my cousin gifted me the very same one")
    assert world.last == [EN["ask_confirm_return"].format(brand="Wakefit")] and world.history(awb) == []


@pytest.mark.parametrize("days,ok", [(1, True), (3, True), (4, False), (6, False), (-3, False), (10 ** 9, False)])
def test_which_days_we_deliver_on_stays_in_code(world, ai, days, ok):
    ai.says(language="en", days_from_today=days, slot="morning")  # today is a Monday, so 6 days on is a Sunday
    world.chat("unreachable", "some day soonish")
    assert (EN["bad_day"] in " ".join(world.last)) == (not ok)


@pytest.mark.parametrize("text", ["12, Hill Road, Bandra 400050", "Lakshmi Nivas, Thiruvanmiyur", "opposite Murugan temple", "pin is 60000",
                                  "I live in Gandhi Nagar now", "பாரதியார் தெரு", "गली 5", "Lakshmi Nivas"])
def test_anything_like_an_address_is_never_sent(world, ai, text):
    world.chat("address", text)
    assert ai.asked == []


def test_a_landmark_is_never_sent(world, ai):
    world.chat("address", "12, Hill Road, Bandra 400050", "Lilavati Hospital")
    assert ai.asked == [] and "Lilavati Hospital" in world.last[0]


def test_personal_details_are_masked(world, ai):
    _, awb = world.chat("unreachable", "Kavya here, reach me at 98765 43210 or a.b@x.in whenever you like")
    assert len(ai.asked) == 1
    for secret in ("Kavya", "98765", "43210", "a.b@x.in", awb):
        assert secret not in ai.asked[0]


def test_stop_and_a_plain_yes_need_no_claude(world, ai):
    world.chat("unreachable", "STOP")
    ai.says(days_from_today=1, slot="evening")
    _, awb = world.chat("unreachable", "get it here late tmrw", "yes")
    assert len(ai.asked) == 1 and len(world.history(awb)) == 1


REQUEST = httpx2.Request("POST", "https://x")
FAILURES = [
    anthropic.APITimeoutError(request=REQUEST),
    anthropic.InternalServerError("down", response=httpx2.Response(500, request=REQUEST), body=None),
    anthropic.AuthenticationError("bad key", response=httpx2.Response(401, request=REQUEST), body=None),
    TypeError("no key at all"),
    SimpleNamespace(stop_reason="refusal", usage=USAGE, parsed_output=None),
    SimpleNamespace(stop_reason="schema_enforcement_failed", usage=USAGE, parsed_output=None),
]


@pytest.mark.parametrize("failure", FAILURES, ids=lambda f: getattr(f, "stop_reason", type(f).__name__))
def test_the_rules_take_over_when_claude_fails(world, ai, failure):
    ai.answer = failure
    _, awb = world.chat("unreachable", "please come tomorrow evening", "yes")
    assert world.history(awb) == ["REATTEMPT_SCHEDULED 2026-12-22 evening: Agreed with the customer in chat"]


def test_an_outage_does_not_slow_every_message(world, ai):
    ai.answer = FAILURES[0]
    for _ in range(5):
        world.chat("unreachable", "please come tomorrow evening")
    assert len(ai.asked) == 3


def test_the_cost_is_counted(world, ai):
    ai.says(language="en", days_from_today=1, slot="evening")
    world.chat("unreachable", "get it here late tmrw", "yes")
    with store.transaction() as db:
        assert db.execute(store.select(store.llm_calls.c.usd)).scalars().all() == [pytest.approx(0.006)]  # 1000 in at $4, 100 out at $20


def test_off_unless_chosen_and_given_a_key(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    assert not claude.enabled()
    monkeypatch.setenv("LLM_PROVIDER", "claude")
    assert claude.enabled()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    assert not claude.enabled()
