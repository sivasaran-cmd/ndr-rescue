"""The voice call: what the caller says, and what each key means.

A key becomes the same Facts a chat message would, so calls follow the same rules, confirmation
and TMS writes as chat. Nothing spoken here holds an address or a phone number.
"""
from datetime import date, datetime

from . import agent, brands
from .texts import T
from .understand import Facts, delivery_days

FIRST_HOUR, LAST_HOUR = 9, 21  # we only call between 09:00 and 21:00 IST
SLOTS = {"1": "morning", "2": "afternoon", "3": "evening"}

V = {
 "en": {
  "hello": "Hello. This is the delivery assistant for your {brand} order.",
  "day": "For delivery on {day}, press 1.",
  "pay": "To pay online instead of cash, press 2.",
  "cancel": "To cancel the order, press 3.",
  "person": "To get help from a person, press 9.",
  "stop": "To stop all calls and messages, press 0.",
  "address": "We need your full address. Please send it in the chat after this call.",
  "slot": "For morning, press 1. For afternoon, press 2. For evening, press 3.",
  "got_address": "You sent us a new address in the chat.",
  "got_pay": "You want to pay online.",
  "got_day": "You want delivery on {day}, in the {slot}.",
  "got_rto": "You want to cancel this order and send it back.",
  "yes_no": "If this is correct, press 1. If not, press 2.",
  "invalid": "That key does not work here.",
  "done": "Thank you. It is done, and the details are in the chat. Goodbye.",
  "pending": "Thank you. We have noted it, but it is not confirmed yet. Our team will make sure it is handled. Goodbye.",
  "human": "A person from our team will reply to you in the chat. Goodbye.",
  "opted_out": "We will not call or message you again. Goodbye.",
  "morning": "morning", "afternoon": "afternoon", "evening": "evening"},
 "hi": {
  "hello": "नमस्ते। मैं आपके {brand} ऑर्डर का डिलीवरी असिस्टेंट हूँ।",
  "day": "{day} को डिलीवरी के लिए 1 दबाएँ।",
  "pay": "नकद की जगह ऑनलाइन भुगतान के लिए 2 दबाएँ।",
  "cancel": "ऑर्डर रद्द करने के लिए 3 दबाएँ।",
  "person": "हमारी टीम से मदद के लिए 9 दबाएँ।",
  "stop": "सभी कॉल और मैसेज बंद करने के लिए 0 दबाएँ।",
  "address": "हमें आपका पूरा पता चाहिए। कृपया इस कॉल के बाद उसे चैट में भेजें।",
  "slot": "सुबह के लिए 1, दोपहर के लिए 2, शाम के लिए 3 दबाएँ।",
  "got_address": "आपने चैट में नया पता भेजा है।",
  "got_pay": "आप ऑनलाइन भुगतान करना चाहते हैं।",
  "got_day": "आप {day} को {slot} में डिलीवरी चाहते हैं।",
  "got_rto": "आप यह ऑर्डर रद्द करके वापस भेजना चाहते हैं।",
  "yes_no": "सही है तो 1 दबाएँ। नहीं तो 2 दबाएँ।",
  "invalid": "यह बटन यहाँ काम नहीं करता।",
  "done": "धन्यवाद। काम हो गया है, और जानकारी चैट में है। नमस्ते।",
  "pending": "धन्यवाद। हमने नोट कर लिया है, पर अभी पुष्टि नहीं हुई है। हमारी टीम इसे देख लेगी। नमस्ते।",
  "human": "हमारी टीम से कोई आपको चैट में जवाब देगा। नमस्ते।",
  "opted_out": "हम आपको दोबारा कॉल या मैसेज नहीं करेंगे। नमस्ते।",
  "morning": "सुबह", "afternoon": "दोपहर", "evening": "शाम"},
 "ta": {
  "hello": "வணக்கம். உங்கள் {brand} ஆர்டருக்கான டெலிவரி உதவியாளர் பேசுகிறேன்.",
  "day": "{day} அன்று டெலிவரிக்கு 1 அழுத்தவும்.",
  "pay": "பணத்திற்கு பதிலாக ஆன்லைனில் செலுத்த 2 அழுத்தவும்.",
  "cancel": "ஆர்டரை ரத்து செய்ய 3 அழுத்தவும்.",
  "person": "எங்கள் குழுவின் உதவிக்கு 9 அழுத்தவும்.",
  "stop": "எல்லா அழைப்புகளையும் மெசேஜ்களையும் நிறுத்த 0 அழுத்தவும்.",
  "address": "உங்கள் முழு முகவரி தேவை. இந்த அழைப்பிற்கு பிறகு அதை சாட்டில் அனுப்பவும்.",
  "slot": "காலைக்கு 1, மதியத்திற்கு 2, மாலைக்கு 3 அழுத்தவும்.",
  "got_address": "சாட்டில் புதிய முகவரி அனுப்பியுள்ளீர்கள்.",
  "got_pay": "ஆன்லைனில் செலுத்த விரும்புகிறீர்கள்.",
  "got_day": "{day} {slot} டெலிவரி வேண்டும் என்று கேட்டுள்ளீர்கள்.",
  "got_rto": "இந்த ஆர்டரை ரத்து செய்து திருப்பி அனுப்ப விரும்புகிறீர்கள்.",
  "yes_no": "சரி என்றால் 1 அழுத்தவும். இல்லையென்றால் 2 அழுத்தவும்.",
  "invalid": "அந்த எண் இங்கே வேலை செய்யாது.",
  "done": "நன்றி. முடிந்தது, விவரங்கள் சாட்டில் உள்ளன. வணக்கம்.",
  "pending": "நன்றி. குறித்துக்கொண்டோம், ஆனால் இன்னும் உறுதியாகவில்லை. எங்கள் குழு கவனித்துக்கொள்ளும். வணக்கம்.",
  "human": "எங்கள் குழுவில் ஒருவர் சாட்டில் பதில் அளிப்பார். வணக்கம்.",
  "opted_out": "இனி உங்களை அழைக்கவோ மெசேஜ் அனுப்பவோ மாட்டோம். வணக்கம்.",
  "morning": "காலை", "afternoon": "மதியம்", "evening": "மாலை"},
}


def spoken_language(lang: str) -> str:
    return "hi" if lang == "hinglish" else lang  # Hinglish is a way of writing; spoken, it is Hindi


def say(conv: dict, key: str, **values) -> str:
    return V[spoken_language(conv["lang"])][key].format(**values)


def can_call_at(now: datetime) -> bool:
    return FIRST_HOUR <= now.hour < LAST_HOUR


def day_name(conv: dict, day: date) -> str:
    return T[spoken_language(conv["lang"])]["days"][day.weekday()]


def menu(conv: dict, now: datetime) -> tuple[str, dict[str, Facts]]:
    """What to say now, and what each key would mean."""
    draft = conv["draft"]
    if conv["stage"] == "confirm":
        parts = []
        if draft.get("rto"):
            parts.append(say(conv, "got_rto"))
        else:
            if draft.get("address"):
                parts.append(say(conv, "got_address"))
            if draft.get("prepaid"):
                parts.append(say(conv, "got_pay"))
            if draft.get("date"):
                parts.append(say(conv, "got_day", day=day_name(conv, date.fromisoformat(draft["date"])),
                                 slot=say(conv, draft["slot"])))
        return " ".join(parts + [say(conv, "yes_no")]), {"1": Facts(yes=True), "2": Facts(no=True)}

    if draft.get("date") and not draft.get("slot") and not agent.changing_address(conv):
        return say(conv, "slot"), {key: Facts(slot=slot) for key, slot in SLOTS.items()}

    parts, keys = [], {"3": Facts(cancel=True), "9": Facts(human=True), "0": Facts(stop=True)}
    if agent.changing_address(conv):
        parts.append(say(conv, "address"))  # an address cannot be typed on a keypad
    else:
        day = delivery_days(now.date())[0]  # tomorrow, or Monday when tomorrow is a Sunday
        parts.append(say(conv, "day", day=day_name(conv, day)))
        keys["1"] = Facts(date=day.isoformat())
        if "prepaid" in brands.rules(conv["brand"])["actions"]:
            parts.append(say(conv, "pay"))
            keys["2"] = Facts(prepaid=True)
    return " ".join(parts + [say(conv, k) for k in ("cancel", "person", "stop")]), keys


def goodbye(conv: dict) -> str:
    if conv["status"] in ("human", "opted_out"):
        return say(conv, conv["status"])
    return say(conv, "done" if conv["status"] in ("resolved", "rto") else "pending")
