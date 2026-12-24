"""Hiding personal details."""
import hashlib
import re
import traceback

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
PHONE = re.compile(r"(?<!\d)(?:\+?91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")
LONG_NUMBER = re.compile(r"(?<!\d)\d{7,}(?!\d)")
PINCODE = re.compile(r"(?<!\d)[1-9]\d{2}\s?\d{3}(?!\d)")


def mask(text: str, name: str = "") -> str:
    """Safe to send to a language model: no email, phone, long number or pincode, and not this customer's name."""
    for part in name.split():
        if len(part) > 2:
            text = re.sub(rf"(?<!\w){re.escape(part)}(?!\w)", "[NAME]", text, flags=re.I)
    text = EMAIL.sub("[EMAIL]", text)
    text = PHONE.sub("[PHONE]", text)
    text = LONG_NUMBER.sub("[NUMBER]", text)
    return PINCODE.sub("[PINCODE]", text)


def describe_error(problem: BaseException) -> str:
    """What went wrong and where, for the log. Never its text: a database error can repeat a customer's message."""
    ours = [f for f in traceback.extract_tb(problem.__traceback__) if "/app/" in f.filename]
    return type(problem).__name__ + (f" in {ours[-1].filename.rsplit('/', 1)[1]} line {ours[-1].lineno}" if ours else "")


def phone_hash(phone: str) -> str:
    """The same phone always gives the same code. This keeps numbers out of sight, but it is no strong secret:
    somebody who has the database could try every possible number."""
    digits = re.sub(r"\D", "", phone)[-10:]
    return hashlib.sha256(digits.encode()).hexdigest() if digits else ""


def phone_hint(phone: str) -> str:
    """What the console may show, such as "98••••••21"."""
    digits = re.sub(r"\D", "", phone)[-10:]
    return digits[:2] + "•" * 6 + digits[-2:] if len(digits) == 10 else ""
