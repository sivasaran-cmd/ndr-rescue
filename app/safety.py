"""PII masking. Use mask() on any customer text before it goes to a log or an LLM."""
import hashlib
import re

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
PHONE = re.compile(r"(?<!\d)(?:\+?91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")
PINCODE = re.compile(r"(?<!\d)[1-9]\d{2}\s?\d{3}(?!\d)")
LONG_NUMBER = re.compile(r"(?<!\d)\d{7,}(?!\d)")


def mask(text: str, known: tuple[str, ...] = ()) -> str:
    """Hide emails, phones, pincodes and long numbers, plus known values such as the name."""
    for value in sorted(filter(None, known), key=len, reverse=True):
        text = re.sub(re.escape(value), "[PII]", text, flags=re.IGNORECASE)
    text = EMAIL.sub("[EMAIL]", text)
    text = PHONE.sub("[PHONE]", text)
    text = LONG_NUMBER.sub("[NUMBER]", text)
    return PINCODE.sub("[PINCODE]", text)


def phone_hash(phone: str) -> str:
    """Stable id for the opt-out list, from the last 10 digits, so no number is stored."""
    digits = re.sub(r"\D", "", phone or "")[-10:]
    return hashlib.sha256(digits.encode()).hexdigest() if digits else ""
