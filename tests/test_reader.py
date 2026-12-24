"""Understanding one message. Today is Monday 21 December 2026, 9 in the morning."""
import re
from datetime import datetime

import pytest

from app import settings
from app.phrases import SAID
from app.privacy import mask, phone_hash, phone_hint
from app.reader import read
from app.words import fold, same, split

MONDAY = datetime(2026, 12, 21, 9, 0, tzinfo=settings.IST)
SATURDAY = datetime(2026, 12, 26, 9, 0, tzinfo=settings.IST)


def facts(text, now=MONDAY, address=False):
    return read(text, now, address)


@pytest.mark.parametrize("text,day,slot", [
    ("tomorrow evening please", 22, "evening"), ("kal shaam ko bhej do", 22, "evening"), ("कल सुबह", 22, "morning"),
    ("நாளை மாலை வாங்க", 22, "evening"), ("naalaikku kaalaila", 22, "morning"), ("tomorow evning", 22, "evening"),
    ("day after tomorrow afternoon", 23, "afternoon"), ("परसों शाम", 23, "evening"), ("நாளை மறுநாள் மதியம்", 23, "afternoon"),
    ("in 2 days, morning", 23, "morning"), ("do din baad shaam ko", 23, "evening"), ("இரண்டு நாள் கழித்து காலை", 23, "morning"),
    ("24 Dec after 5", 24, "evening"), ("24/12 at 11 am", 24, "morning"), ("on the 23rd before noon", 23, "morning"),
    ("kal 6 baje", 22, "evening"), ("कल दो बजे", 22, "afternoon"), ("நாளை 10 மணிக்கு", 22, "morning"), ("wed 6:30 pm", 23, "evening"),
    ("today evening", 21, "evening"), ("thursday, any time", 24, "anytime"), ("jaldi bhejo", 22, None)])
def test_day_and_time(text, day, slot):
    f = facts(text)
    assert (f.date, f.slot) == (f"2026-12-{day}", slot)


@pytest.mark.parametrize("text,day,slot", [
    ("not tomorrow, come Wednesday morning", 23, "morning"), ("Tomorrow is not possible, Thursday evening", 24, "evening"),
    ("kal mat aana, parso subah", 23, "morning"), ("kal nahi parso", 23, None), ("kal subah nahi ho payega, parso", 23, None),
    ("kal subah nahi, shaam ko", 22, "evening"), ("நாளை முடியாது, புதன்கிழமை மாலை", 23, "evening"),
    ("kal office mein tha, aaj shaam ko bhej do", 21, "evening"), ("I was not home, come tomorrow 6 pm", 22, "evening"),
    ("Sunday or Tuesday morning", 22, "morning"), ("I got your call today, please come tomorrow", 22, None)])
def test_days_the_customer_rules_out(text, day, slot):
    f = facts(text)
    assert (f.date, f.slot) == (f"2026-12-{day}", slot)


@pytest.mark.parametrize("text,now", [("next week", MONDAY), ("25 Dec evening", MONDAY), ("after 10 days", MONDAY),
                                      ("Sunday morning", MONDAY), ("tomorrow evening", SATURDAY), ("kal shaam", SATURDAY)])
def test_days_we_cannot_deliver(text, now):
    f = facts(text, now)
    assert f.bad_day and not f.date


@pytest.mark.parametrize("text", ["Aaj match kaun jeeta?", "what is the score today", "aaj mausam kaisa hai", "இன்று மேட்ச் யார் ஜெயித்தார்?"])
def test_a_day_in_small_talk_is_not_a_booking(text):
    assert facts(text).unclear


@pytest.mark.parametrize("meaning,texts", {
    "give_back": ["I didn't order this", "please cancel", "maine order nahi kiya", "mujhe nahi chahiye", "मुझे नहीं चाहिए", "वापस ले जाइए",
                  "ஆர்டர் செய்யவில்லை", "வேண்டாம்", "enakku vendam", "cancle it", "Cancel it, I will be back tomorrow"],
    "keep": ["don't cancel", "cancel mat karo", "ரத்து செய்யாதீர்கள்", "still want it", "chahiye", "vendum"],
    "prepaid": ["can I pay by UPI", "online pay kar sakta hoon kya", "ऑनलाइन भुगतान", "ஆன்லைனில் செலுத்தலாமா", "send me a link", "gpay la anupren"],
    "money": ["give me a refund", "20% discount", "छूट दो", "தள்ளுபடி", "rate kam karo"],
    "stop": ["STOP", "stop.", "please stop", "stop messaging me", "mujhe message mat karo", "मुझे मैसेज मत भेजो", "மெசேஜ் அனுப்பாதீங்க"],
    "abuse": ["you are useless idiots", "bakwas service", "बेकार लोग", "முட்டாள்கள்"],
    "person": ["call me back", "wrong number", "HELP", "mujhe mil gaya", "பேச வேண்டும்"],
    "about": ["who are you?", "how much do I pay", "kaunsa order", "कौन बोल रहे हैं, कौन हैं", "எவ்வளவு", "is this a scam?"],
    "same_address": ["address is correct", "pata sahi hai", "அதே முகவரி"],
    "yes": ["ok", "Yes, correct", "Haan sahi hai", "हाँ, सही है", "ஆம், சரி", "aama", "👍", "koi problem nahi, theek hai", "that is fine", "sounds good", "all good", "arre bhai haan bhej do", "ஆமா சரிங்க"],
    "no": ["no", "nahi", "नहीं", "இல்லை", "that is wrong", "👎"]}.items())
def test_meanings(meaning, texts):
    for text in texts:
        assert getattr(facts(text), meaning), (meaning, text)


@pytest.mark.parametrize("meaning,texts", {
    "give_back": ["don't cancel", "cancel mat karo", "I will return home by 6", "don't want it tomorrow, come Wednesday", "kal mat bhejna",
                  "vendum", "kal bhej do nahi to cancel", "refund milega?"],
    "stop": ["stop wasting my time", "baar baar message kyun", "bus stop ke paas", "don't forget to message me"],
    "abuse": ["Full address: 12 MG Road", "is this a scam?", "parcel damaged hai"],
    "no": ["no problem", "I had no cash", "cash nahi tha", "ghar pe nahi tha", "right now"],
    "yes": ["yesterday", "right now", "can you recommend a good phone", "Ek accha phone batao", "any correct person there?"], "prepaid": ["can't pay online", "upi nahi hai", "maine online order nahi kiya"],
    "money": ["I am free tomorrow"]}.items())
def test_lookalikes(meaning, texts):
    for text in texts:
        assert not getattr(facts(text), meaning), (meaning, text)


FULL = ("Flat 302, Shanti Apartments, Sector 21", "SBI ATM")


@pytest.mark.parametrize("text,address,landmark,pincode", [
    ("The address is wrong. It is Flat 302, Shanti Apartments, Sector 21, near SBI ATM, pincode 560038", *FULL, "560038"),
    ("House no is missing. Full address: Flat 302, Shanti Apartments, Sector 21, landmark SBI ATM, 560 038", *FULL, "560038"),
    ("Address galat hai. Flat 302, Shanti Apartments, Sector 21, SBI ATM ke paas, pincode 560038", *FULL, "560038"),
    ("पता गलत है। Flat 302, Shanti Apartments, Sector 21, SBI ATM के पास, पिनकोड 560038", *FULL, "560038"),
    ("முகவரி தவறு. Flat 302, Shanti Apartments, Sector 21, SBI ATM அருகில், பின்கோடு 560038", *FULL, "560038"),
    ("12/4 MG Road, opposite City Mall, 411001, call 98765 43210", "12/4 MG Road", "opposite City Mall", "411001"),
    ("H.No. 7, 4th Cross, Gandhi Nagar", "H.No. 7, 4th Cross, Gandhi Nagar", None, None),
    ("Lakshmi Nivas, Thiruvanmiyur", "Lakshmi Nivas, Thiruvanmiyur", None, None),
    ("it is 14 Hill Road, Bandra 400050, come tomorrow evening", "14 Hill Road, Bandra", None, "400050"),
    ("411021", None, None, "411021"), ("near Ganesh temple", None, "Ganesh temple", None)])
def test_addresses(text, address, landmark, pincode):
    f = facts(text, address=True)
    assert (f.address, f.landmark, f.pincode) == (address, landmark, pincode)


def test_pincode_typos():
    assert facts("pincode 41102", address=True).pincode_typo and facts("Flat 3, MG Road 4110211", address=True).pincode_typo
    assert not facts("my number is 98765 43210", address=True).pincode_typo


@pytest.mark.parametrize("text", ["I was out of the house", "No, I don't have that", "मैं घर पर नहीं था, बाद में बताऊंगा", "I have 2 orders, which one?", "हाँ, सही है", "ஆம், சரி", "Haan, sahi hai", "Yes, correct"])
def test_chat_is_not_an_address(text):
    assert not facts(text, address=True).address


@pytest.mark.parametrize("text,language", [
    ("I want to pay online", "en"), ("refund do pehle", "hinglish"), ("kal evening", "hinglish"), ("ok", None), ("tomorrow evening", None),
    ("MG Road Pune", None), ("naalaikku vaanga", "ta"), ("मुझे कल चाहिए", "hi"), ("நாளை", "ta")])
def test_language(text, language):
    assert facts(text).language == language


def test_spelling():
    assert fold("Nahii") == fold("naahi") == fold("nahee") and fold("ज़रूरत") == fold("जरूरत") and fold("हाँ") == fold("हां")
    assert same(fold("tomorow"), fold("tomorrow")) and same(fold("subha"), fold("subah")) and same(fold("cancle"), "cancel*")
    assert not same(fold("vendum"), fold("vendam")), "want and don't want are one letter apart"
    assert not same(fold("right"), fold("night"))
    assert [w.key for w in split("don't, २ 👍")] == ["dont", "2", "yes"]


def test_every_meaning_covers_every_language():
    assert all(set(by) == {"en", "hinglish", "hi", "ta", "tanglish"} for by in SAID.values())


def test_privacy():
    masked = mask("Asha here, 98765 43210, +919876543210, a.b@x.in, pin 641001, 123456789012", "Asha Rao")
    assert not re.search(r"\d|Asha|@", masked)
    assert phone_hash("+91 98765 43210") == phone_hash("9876543210") != phone_hash("9876543211")
    assert phone_hint("9876543210") == "98••••••10"
