"""Finds the address, landmark and pincode in a message."""
import re
from typing import NamedTuple

from .phrases import COMMON_WORDS, DELIVERY_WORDS
from .privacy import PHONE
from .words import KNOWN, Word, match, split

PIN = re.compile(r"(?<![\d/-])([1-9]\d{2})\s?(\d{3})(?![\d/-])")
PIN_WORD = r"(?:pin\s*-?\s*code|\bpin\b|पिन\s?कोड|पिन|பின்\s?கோடு)"
SAID_PIN = re.compile(PIN_WORD + r"\W{0,3}(?:is|hai|no|number|है)?\W{0,3}(\d{3,8})(?!\d)", re.I)
WRONG_LENGTH = re.compile(r"(?<![\d/-])(?:\d{5}|\d{7})(?![\d/-])")

STREET = re.compile(
    r"\b(?:flat|h\.?\s?no|door|plot|street|st|road|rd|nagar|colony|sector|block|floor|lane|gali|apartments?|apts?|society|layout|"
    r"main|cross|phase|tower|building|bldg|marg|salai|theru|enclave|residency|villas?|complex|chowk|bazaar|mohalla|ward|vihar|"
    r"puram|park|extension|extn|gardens?|heights|quarters|lines|circle|stage|avenue)\b|"
    r"मकान|गली|रोड|नगर|फ्लैट|कॉलोनी|सेक्टर|ब्लॉक|मोहल्ला|मार्ग|चौक|बाजार|लाइंस|अपार्टमेंट|मंजिल|"
    r"தெரு|சாலை|நகர்|காலனி|குறுக்கு|ரோடு|புரம்|அடுக்கு", re.I)
COMPLAINT = re.compile(r"\b(?:wrong|missing|incomplete|incorrect|mistake|galat|adhura)\b|गलत|अधूरा|छूट|தவறு|தப்பு", re.I)
LABEL = re.compile(
    r"^\W*(?:(?:(?:my|the|new|correct|right|full|complete|actual|mera|sahi|naya|poora|pura)\s+)*(?:address|adress|pata)\b"
    r"(?:\s+(?:is|hai|should be|yeh hai|ye hai)\b)?|(?:it is|its|it's|that is|it should be|please use|use|(?:deliver|send|change|update)"
    r"(?:\s+it)?\s+to|(?:i|we)\s+(?:live|stay)\s+at)\b|(?:(?:मेरा|सही|नया|पूरा)\s+)*पता(?:\s+(?:यह |ये )?है)?|"
    r"(?:(?:எனது|என்|சரியான|புதிய|முழு)\s+)*(?:முகவரி|அட்ரஸ்))[\s:,-]*", re.I)

# "near X" and "X ke paas" both give X. "Opposite" and "behind" are kept, because the courier needs them.
NEAR = re.compile(r"\b(?:land\s?mark(?:\s+(?:is|hai))?|near(?:\s+(?:to|by))?|beside|next to|close to|adjacent to)\b[\s:,-]*"
                  r"(?:the\s+)?([^,.;\n]{2,60})", re.I)
FACING = re.compile(r"\b((?:opposite|opp\.?|behind|in front of)(?:\s+to)?\s+(?:the\s+)?[^,.;\n]{2,60})", re.I)
CLOSE_TO = re.compile(r"([^,.;:\n।]{2,50}?)\s+(?:ke\s+(?:paas|pass|pas)\b|pakkathula\b|pakkathil\b|kitta\b|arugil\b|के पास|அருகில்|"
                      r"அருகே|பக்கத்தில்|பக்கத்துல)", re.I)
FACES = re.compile(r"([^,.;:\n।]{2,50}?\s+(?:ke\s+(?:saamne|samne|peeche|piche)\b|edhirla\b|ethiril\b|के सामने|के पीछे|எதிரில்|எதிரே|"
                   r"பின்னால்))", re.I)
CHATTY = {word for language in COMMON_WORDS.values() for word in language} | {
    word.key for word in split("call phone mobile number me yes मैं मेरा मुझे है हूं था थी थे को से नहीं कर दो और यह वह आप நான் என் எனக்கு இது நீங்க இருக்கு இருந்தேன் இல்லை வேண்டும்")}


class Where(NamedTuple):
    address: str | None
    landmark: str | None
    pincode: str | None
    pincode_typo: bool  # a pincode with too few or too many digits


def read(text: str, words: list[Word], time_words: set[int], expected: bool) -> Where:
    """`expected` is true when we asked for an address, so less proof is needed."""
    # Everything already understood is blanked out, so what is left can be the address.
    text = PHONE.sub(_blank, text)
    for i in time_words:
        text = text[:words[i].start] + " " * (words[i].end - words[i].start) + text[words[i].end:]

    pincode = typo = None
    if m := PIN.search(text):
        pincode = m[1] + m[2]
    elif m := SAID_PIN.search(text) or (WRONG_LENGTH.search(text) if expected else None):
        typo = True
    if m:
        text = PIN.sub(_blank, text) if pincode else text[:m.start()] + _blank(m) + text[m.end():]
        text = WRONG_LENGTH.sub(_blank, text)

    landmark, rest = _landmark(text)
    address = _address(rest)
    if landmark and not _looks_real(address, expected, bool(pincode or typo)) and _looks_real(whole := _address(text), expected, True):
        landmark, address = None, whole  # no commas, so the "landmark" had swallowed the street
    if not _looks_real(address, expected, bool(pincode or typo)):
        address = None
    if not (address or pincode or typo or expected):
        landmark = None
    return Where(address, landmark, pincode, bool(typo))


def _blank(m: re.Match) -> str:
    return " " * len(m[0])


def _landmark(text: str) -> tuple[str | None, str]:
    for pattern in (NEAR, FACING, FACES, CLOSE_TO):
        if m := pattern.search(text):
            name = re.sub(r"\s+", " ", m[1]).strip(" .-")
            name = re.sub(r"\s+(?:hai|है)$", "", LABEL.sub("", name))
            if len(name) >= 2:
                return name, text[:m.start()] + _blank(m) + text[m.end():]
    return None, text


def _address(text: str) -> str:
    """The street part, without openers such as "The address is wrong. It is"."""
    start = 0
    for part in re.finditer(r"[^.:।!?\n,]+(?:[.:।!?\n,]+\s*|$)", text):
        piece, digits = part[0].strip(), re.search(r"\d", part[0])
        if len(piece.strip(" .,:")) < 3:
            continue  # the "H." of "H.No 12" belongs to what follows
        useless = not digits and not STREET.search(piece) and not piece.endswith(",") and part.end() < len(text)
        if not useless and (digits or not COMPLAINT.search(piece)):
            break
        start = part.end()
    text = text[start:]
    for _ in range(2):
        text = LABEL.sub("", text)
    text = re.sub(PIN_WORD + r"(?:\s+(?:is|no|number|hai|है)\b)?", " ", text, flags=re.I)
    text = re.sub(r"\s*,(?:\s*,)*\s*", ", ", re.sub(r"\s+", " ", text))
    text = re.sub(r"[\s,]+(?:hai|है|please|pls|thanks|thank you)\W*$", "", text, flags=re.I)
    # What is left of "..., come tomorrow" or "call 98765 43210" is not part of the address.
    parts = [part for part in text.strip(" ,.;:-–।").split(", ") if not all(_is_talk(word) for word in split(part))]
    return ", ".join(parts)[:200]


def _is_talk(word: Word) -> bool:
    return word.key in CHATTY or any(match(p, [word], 0) is not None for p in DELIVERY_WORDS)


def _looks_real(address: str, expected: bool, has_pincode: bool) -> bool:
    """Counts the signs of an address: a number, a word like "street", a comma. Chatty text needs more of them."""
    words = split(address)
    street = bool(STREET.search(address))
    signs = bool(re.search(r"\d", address)) + street + ("," in address)
    chatty = sum(word.key in CHATTY for word in words) >= 2
    if not words or (chatty and not street):
        return False
    if signs == 1 and "," in address and any(word.key in KNOWN for word in words):
        return False  # a comma alone proves little: "yes, that's right" has one too
    if expected or has_pincode:
        return signs >= 2 or (signs == 1 and not chatty)
    return signs == 3 and not chatty
