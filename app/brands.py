"""What each brand allows. Brands not listed use DEFAULT. The two overrides are examples, to be agreed with the brands."""

DEFAULT = {
    "languages": ["en", "hinglish", "hi", "ta"],
    "actions": ["reattempt", "address", "prepaid", "rto"],  # anything else goes to a person
    "tone": "friendly",  # "formal" leaves out the greeting line's exclamation mark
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
