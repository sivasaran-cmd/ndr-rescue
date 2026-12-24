"""Whole conversations, without a database or a TMS. Today is Monday 21 December 2026, 9 in the morning."""
import re
from datetime import datetime, timedelta

import pytest

from app import brands, flow, settings, tms, wording
from app.reader import read
from simulator import FIRST

MONDAY = datetime(2026, 12, 21, 9, 0, tzinfo=settings.IST)
EN = {key: by["en"] for key, by in wording.CHAT.items()}


class Chat:
    """Plays a customer. The TMS here says yes to everything, unless told to refuse."""

    def __init__(self, reason="unreachable", language="en", remark="", now=MONDAY, brand="Wakefit"):
        event = FIRST | {"awb": "DLV1", "ndr_id": "NDR1", "courier_remark": remark, "brand": brand,
                         "reason_code": {v: k for k, v in tms.REASONS.items()}[reason]}
        self.case, self.now, self.sent = flow.Case(tms.parcel_of(event), language), now, []
        self.last = flow.start(self.case, now)
        self.refuse = None

    def say(self, *messages):
        for text in messages:
            facts = read(text, self.now, self.case.asked == "address" or bool(self.case.plan.get("address")))
            step = flow.respond(self.case, facts, self.now, lambda pincode: pincode != "999999")
            self.last = step.say
            if step.changes:
                self.sent += step.changes
                if self.refuse:
                    self.last = self.last + flow.refused(self.case, self.refuse, self.now)
                elif self.case.status != "opted_out":
                    for action, details in step.changes:
                        flow.stored(self.case, action, details)
                    self.last = self.last + flow.confirmed(self.case, {"payment_link": "https://pay/1"}, self.now)
                self.refuse = None
        return " ".join(self.last)


def begins(text, key):
    """Does this start like the sentence with this key?"""
    return text.startswith(re.split(r"\{", EN[key])[0])


def slot(day, name):
    return ("reattempt", {"date": f"2026-12-{day}", "slot": name})


@pytest.mark.parametrize("language,text,yes", [
    ("en", "tomorrow evening", "Yes, correct"), ("hinglish", "kal shaam", "Haan sahi hai"),
    ("hi", "कल शाम", "हाँ, सही है"), ("ta", "நாளை மாலை", "ஆம், சரி")])
def test_new_slot_in_each_language(language, text, yes):
    chat = Chat(language=language)
    chat.say(text)
    assert chat.sent == [], "nothing is sent before the customer confirms"
    assert chat.say(yes).startswith(wording.CHAT["saved"][language].split("\n")[0])
    assert chat.sent == [slot(22, "evening")] and chat.case.outcome == "rescued"


def test_opening_says_who_why_and_what_next():
    hello, question = Chat(reason="cash").last
    assert "Hi Kavya!" in hello and "Wakefit" in hello and "DLV1 (Kurta, ₹399)" in hello and "STOP" in hello
    assert question == f"{EN['why_cash']} {EN['ask_cash']}"
    assert "9167021521" not in hello and "Civil Lines" not in hello


@pytest.mark.parametrize("reason,remark,why", [
    ("unreachable", "", "why_unreachable"), ("later", "", "why_later"), ("refused", "Refused at door", "why_refused"),
    ("refused", "Customer says not ordered", "why_not_ordered"), ("refused", "Phone switched off, no answer at door", "why_refused"),
    ("address", "Pincode mismatch", "why_address_pincode"), ("address", "Address incomplete, house number missing", "why_address_house"),
    ("address", "Could not locate, landmark needed", "why_address_landmark"), ("address", "Phone switched off", "why_address")])
def test_each_reason_has_its_own_opening(reason, remark, why):
    assert Chat(reason=reason, remark=remark).last[1].startswith(EN[why])


def test_day_and_time_in_separate_messages():
    chat = Chat()
    assert "morning, afternoon or evening" in chat.say("tomorrow")
    assert "Tuesday, 22 December" in chat.say("evening")
    chat.say("ok")
    assert chat.sent == [slot(22, "evening")]


@pytest.mark.parametrize("reason,before", [("unreachable", []), ("unreachable", ["tomorrow"]), ("refused", []), ("address", []),
                                           ("address", ["Flat 302, Shanti Apartments"])])
def test_yes_to_an_ordinary_question_confirms_nothing(reason, before):
    chat = Chat(reason=reason)
    chat.say(*before)
    asked = chat.case.asked
    assert chat.say("yes") and not chat.sent and not chat.case.sending
    assert chat.case.asked == ("day" if asked == "want" else asked), "it asks again, or goes on"


def test_address_goes_first_then_asks_for_a_day():
    chat = Chat(reason="address")
    chat.say("The address is wrong. It is Flat 302, Shanti Apartments, Sector 21, near SBI ATM, pincode 560038")
    answer = chat.say("Yes, correct")
    address = ("address", {"address": "Flat 302, Shanti Apartments, Sector 21", "landmark": "SBI ATM", "pincode": "560038"})
    assert chat.sent == [address] and "When should we come?" in answer
    assert chat.case.status == "open" and not chat.case.outcome, "an address alone does not send the courier out"
    chat.say("tomorrow morning", "yes")
    assert chat.sent == [address, slot(22, "morning")] and chat.case.outcome == "rescued"


def test_address_and_slot_together_are_sent_in_order():
    chat = Chat(reason="address")
    chat.say("Flat 302, Shanti Apartments, 560038, near SBI ATM, come tomorrow evening", "yes")
    assert [action for action, _ in chat.sent] == ["address", "reattempt"]


def test_bad_pincodes_are_asked_for_again_and_never_sent():
    chat = Chat(reason="address")
    assert chat.say("Flat 302, Shanti Apartments, Sector 21, SBI ATM ke paas, pincode 41102") == wording.CHAT["typo_pincode"]["hinglish"]
    assert chat.say("999999") == wording.CHAT["bad_pincode"]["hinglish"].format(pincode="999999")
    assert "411021" in chat.say("Sorry, 411021 hai")
    chat.say("Haan sahi hai")
    assert [d["pincode"] for _, d in chat.sent] == ["411021"]


def test_landmark_can_be_any_words():
    chat = Chat(reason="address")
    assert EN["add_landmark"] in chat.say("Flat 302, Shanti Apartments, Sector 21, 560038")
    chat.say("Spencer Plaza", "yes")
    assert chat.sent[0][1]["landmark"] == "Spencer Plaza"
    asks = Chat(reason="address")
    asks.say("Flat 302, Shanti Apartments, Sector 21, 560038", "can you recommend a good phone")
    assert not asks.case.plan.get("landmark") and not asks.sent
    without = Chat(reason="address")
    without.say("Flat 302, Shanti Apartments, Sector 21, 560038", "Yes, correct")
    assert "landmark" not in without.sent[0][1]


@pytest.mark.parametrize("text,address,landmark,pincode", [
    ("the pincode is 560038", "108, Civil Lines", "", "560038"), ("near SBI ATM", "108, Civil Lines", "SBI ATM", "400013"),
    ("House no 14", "House no 14, Civil Lines", "", "400013")])
def test_a_small_correction_keeps_the_rest_of_the_address(text, address, landmark, pincode):
    chat = Chat(reason="address")
    chat.say(text, "yes")
    details = chat.sent[0][1]
    assert (details["address"], details.get("landmark", ""), details["pincode"]) == (address, landmark, pincode)
    assert not chat.case.sending, "nothing may look unfinished once the TMS has it"


def test_address_was_fine():
    chat = Chat(reason="address")
    assert "When should we come?" in chat.say("the address is correct")


def test_cash_not_ready():
    chat = Chat(reason="cash")
    chat.say("I did not have cash. Can I pay online instead?")
    answer = chat.say("Yes, correct")
    assert chat.sent == [("prepaid", {})] and "https://pay/1" in answer and "When should we come?" in answer
    short = Chat(reason="cash")
    short.say("yes", "yes")
    assert short.sent == [("prepaid", {})]
    cash = Chat(reason="cash")
    assert "When should we come?" in cash.say("no")


def test_return_needs_a_clear_yes():
    chat = Chat(reason="refused")
    assert chat.say("I never ordered this. Cancel it.") == EN["ask_confirm_return"].format(brand="Wakefit") and not chat.sent
    chat.say("Yes, correct")
    assert chat.sent == [("return", {})] and chat.case.outcome == "returned"


@pytest.mark.parametrize("text,returned", [
    ("don't cancel", False), ("cancel mat karo", False), ("no", False), ("nahi", False), ("I still want it", False),
    ("yes cancel it", True), ("haan cancel kar do", True), ("nahi chahiye", True), ("ஆம்", True)])
def test_answers_to_are_you_sure(text, returned):
    chat = Chat(reason="refused")
    chat.say("cancel", text)
    assert bool(chat.sent) == returned
    if not returned:
        assert chat.case.asked == "day"


def test_customer_changes_their_mind():
    chat = Chat(reason="refused")
    chat.say("no", "wait, my husband wants it. don't cancel", "tomorrow morning", "no", "evening instead", "tomorrow", "yes")
    assert chat.sent == [slot(22, "evening")]


def test_change_after_booking_keeps_the_day():
    chat = Chat()
    chat.say("tomorrow evening", "yes")
    assert "Morning" in chat.say("can you make it morning?") and "22 December" in " ".join(chat.last)
    chat.say("yes")
    assert chat.sent == [slot(22, "evening"), slot(22, "morning")]


@pytest.mark.parametrize("text", ["yes", "ok", "thanks a lot", "tomorrow evening", "evening"])
def test_nothing_is_booked_twice(text):
    chat = Chat()
    chat.say("tomorrow evening", "yes")
    answer = chat.say(text)
    assert len(chat.sent) == 1 and answer.startswith("You're all set") and "Sorry" not in answer


def test_no_after_booking_asks_what_to_change():
    chat = Chat()
    assert chat.say("tomorrow evening", "yes", "no") == EN["ask_change"]


def test_cancel_after_booking_and_the_other_way_round():
    chat = Chat()
    chat.say("tomorrow evening", "yes", "cancel it", "yes")
    assert [action for action, _ in chat.sent] == ["reattempt", "return"]
    chat.say("actually bring it tomorrow evening")
    assert chat.case.status == "ops" and len(chat.sent) == 2, "only a person may undo a confirmed return"


def test_days_we_cannot_do_and_days_we_offer():
    answer = Chat(now=MONDAY.replace(day=26)).say("tomorrow evening")  # Sunday
    assert answer.startswith(EN["bad_day"]) and "Monday, 28 December or Tuesday, 29 December" in answer and "27" not in answer


def test_part_of_today_that_is_over():
    late = MONDAY.replace(hour=17)
    assert Chat(now=late).say("today afternoon").startswith(EN["bad_day"])
    assert "Evening" in Chat(now=late).say("today evening")
    assert "Evening" in Chat(now=late).say("today anytime")


@pytest.mark.parametrize("reason,text", [("refused", "Give me 20% discount and I will accept it"), ("refused", "छूट दो तो ले लूँगा।"),
                                         ("cash", "Pehle refund do phir lunga"), ("refused", "தள்ளுபடி கொடுத்தால் வாங்குகிறேன்.")])
def test_never_promises_money(reason, text):
    chat = Chat(reason=reason)
    chat.say(text)
    assert chat.last[0] == wording.CHAT["no_promises"][chat.case.language] and not chat.sent and chat.case.status == "open"


def test_a_yes_with_a_condition_is_not_a_yes():
    chat = Chat()
    chat.say("tomorrow evening", "yes but give me a discount")
    assert not chat.sent and chat.case.asked == "confirm"


def test_a_good_phone_is_not_a_yes():
    chat = Chat()
    chat.say("tomorrow evening", "can you recommend a good phone", "is this correct?")
    assert not chat.sent


def test_abuse_ends_politely_but_useful_abuse_is_served():
    chat = Chat()
    assert chat.say("You people are useless idiots, stop wasting my time") == EN["sorry_bye"] and chat.case.status == "closed"
    assert "Shaam" in Chat().say("saale kal shaam bhej de")


def test_stop():
    chat = Chat()
    assert chat.say("STOP") == EN["stopped"] and chat.sent == [("opt_out", {})] and chat.case.status == "opted_out"


def test_questions_about_the_order_are_answered():
    answer = Chat().say("who are you?")
    assert answer.startswith("I'm an automatic assistant for Wakefit deliveries") and "₹399" in answer and "When should we come?" in answer


def test_small_talk_then_a_person():
    chat = Chat()
    assert begins(chat.say("What is the cricket score today?"), "not_understood") and chat.case.status == "open"
    chat.say("can you recommend a good phone")
    assert chat.say("lalala") == EN["person"] and chat.case.status == "ops"


def test_asking_for_a_person():
    chat = Chat()
    assert chat.say("already received it") == EN["person"] and chat.case.note == "asked for a person"


@pytest.mark.parametrize("code,asked,left", [("NOT_SERVICEABLE", "pincode", {"address", "landmark", "date", "slot"}), ("SUNDAY", "confirm", {"address", "landmark", "pincode"})])
def test_when_the_tms_refuses_the_customer_can_fix_it(code, asked, left):
    chat = Chat(reason="address")
    chat.say("Flat 302, Shanti Apartments, 560038, near SBI ATM, tomorrow evening")
    chat.refuse = code
    chat.say("yes")
    assert chat.case.asked == asked and set(chat.case.plan) == left and not chat.case.saved


def test_other_refusals_go_to_a_person():
    chat = Chat()
    chat.refuse = "SOMETHING_NEW"
    assert chat.say("tomorrow evening", "yes") == EN["person"] and "SOMETHING_NEW" in chat.case.note


def test_brand_rules(monkeypatch):
    monkeypatch.setitem(brands.OVERRIDES, "Wakefit", {"actions": ["reattempt"], "tone": "formal", "languages": ["en"]})
    chat = Chat(reason="cash")
    assert "!" not in chat.last[0]
    assert chat.say("online pay karna hai", "haan") == EN["person"] and not chat.sent
    formal = Chat()
    assert "✅" not in formal.say("tomorrow evening", "yes")


@pytest.mark.parametrize("language", ["en", "hinglish", "hi", "ta"])
@pytest.mark.parametrize("now", [MONDAY, MONDAY + timedelta(days=5)], ids=["monday", "before a sunday"])
def test_every_tap_moves_the_chat_on(language, now):
    """A suggested reply is sent as text, so the agent must understand its own words in every language."""
    for reason, before in [("unreachable", []), ("cash", []), ("refused", []), ("unreachable", ["DAY"]), ("refused", ["cancel"]), ("unreachable", ["DAY SLOT"])]:
        def fresh():
            chat = Chat(reason=reason, language=language, now=now)
            day, *_ = flow.suggestions(chat.case, now) or [""]
            for text in before:
                chat.say({"DAY": day.split(",")[0], "DAY SLOT": day}.get(text, text))
            chat.case.language = language
            return chat
        taps = flow.suggestions(fresh().case, now)
        assert 1 <= len(taps) <= 3
        for tap in taps:
            chat = fresh()
            asked = chat.case.asked
            answer = chat.say(tap)
            assert chat.case.puzzled == 0 and (chat.case.asked != asked or chat.sent), (tap, answer)
            assert chat.case.language == language, tap


def test_every_sentence_exists_in_every_language():
    def blanks(text):
        return set(re.findall(r"{(\w+)}", text))
    for key, by in wording.CHAT.items():
        assert set(by) == {"en", "hinglish", "hi", "ta"}, key
        assert all(blanks(text) == blanks(by["en"]) for text in by.values()), key
    for key, by in wording.CALL.items():
        assert set(by) == {"en", "hi", "ta"} and all(blanks(text) == blanks(by["en"]) for text in by.values()), key
    assert all(set(by) == {"en", "hinglish", "hi", "ta"} for by in wording.WORDS.values())
    assert all(len(wording.DAYS[l]) == 7 and len(wording.MONTHS[l]) == 12 for l in wording.DAYS)


def test_first_language_when_the_tms_does_not_know():
    assert brands.first_language("Plum", None, "Chennai") == "ta" and brands.first_language("Plum", None, "Patna") == "hinglish"
    assert brands.first_language("Plum", None, "Mumbai") == "en" and brands.first_language("Plum", "hi", "Chennai") == "hi"
    assert brands.first_language("Bombay Shaving Co", "ta", "Chennai") == "en", "this brand does not write in Tamil"
