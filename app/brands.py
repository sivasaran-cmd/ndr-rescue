"""What each brand allows. Brands not listed use DEFAULT. The overrides are examples, to be agreed with each brand."""

DEFAULT = {
    "languages": ["en", "hinglish", "hi", "ta"],
    "actions": ["reattempt", "address", "prepaid", "return"],  # anything else goes to a person
    "tone": "friendly",                                        # "formal" drops emoji and exclamation marks
}
OVERRIDES = {
    "Lenskart Lite": {"tone": "formal"},
    "Bombay Shaving Co": {"languages": ["en", "hinglish", "hi"]},
}


def rules(brand: str) -> dict:
    return DEFAULT | OVERRIDES.get(brand, {})


def language(brand: str, wanted: str) -> str:
    allowed = rules(brand)["languages"]
    return wanted if wanted in allowed else allowed[0]


def in_tone(brand: str, text: str) -> str:
    return text.replace("✅ ", "").replace("!", ".") if rules(brand)["tone"] == "formal" else text


def first_language(brand: str, preferred: str | None, city: str) -> str:
    """The TMS often has no language. Then we go by what the desk told us customers write in each region."""
    if preferred in ("en", "hinglish", "hi", "ta"):
        return language(brand, preferred)
    if city in ("Chennai", "Coimbatore"):
        return language(brand, "ta")
    if city in ("Delhi", "Jaipur", "Lucknow", "Patna"):
        return language(brand, "hinglish")
    return language(brand, "en")
