"""Turns a message into words we can compare, however they are spelled.

Customers write "nahi", "nahii" and "naahi", or "tomorow" and "tomorrow". So every word, theirs and ours,
is first folded to one simple spelling. After that, one typo is still allowed in longer words.
"""
import re
import unicodedata
from functools import lru_cache
from typing import NamedTuple

WORD = re.compile(r"[0-9०-९௦-௯]+|[a-z]+(?:['’][a-z]+)*|[\u0900-\u0963\u0970-\u097F\u200c\u200d]+|"
                  r"[\u0B80-\u0BE5\u200c\u200d]+|[👍👌👎]", re.I)
BREAK = re.compile(r"[.,!?;:\n।()]")
DIGITS = str.maketrans("०१२३४५६७८९௦௧௨௩௪௫௬௭௮௯", "01234567890123456789")
EMOJI = {"👍": "yes", "👌": "yes", "👎": "no"}
KNOWN: set[str] = set()  # every word in our own lists


class Word(NamedTuple):
    key: str     # the folded spelling
    raw: str     # as typed, in lower case
    start: int   # where it is in the message
    end: int
    clause: int  # which part of the sentence, counted by commas and full stops


def fold(word: str) -> str:
    word = EMOJI.get(word, word).lower().translate(DIGITS)
    if not word.isascii():
        # Hindi: drop the dot in ज़ and फ़, and write ँ as ं, because people use either.
        word = unicodedata.normalize("NFD", word).replace("\u093c", "").replace("\u0901", "\u0902")
        word = unicodedata.normalize("NFC", re.sub("[\u200c\u200d]", "", word))
    if not word.isascii():
        return word
    word = re.sub(r"['’]", "", word).replace("aa", "a").replace("ee", "i").replace("oo", "u")
    word = re.sub(r"([a-z])\1+", r"\1", word)
    return word.replace("w", "v").replace("z", "j").replace("ph", "f")


def split(text: str) -> list[Word]:
    words, clause, last = [], 0, 0
    for m in WORD.finditer(text):
        clause += bool(BREAK.search(text, last, m.start()))
        words.append(Word(fold(m[0]), m[0].lower(), m.start(), m.end(), clause))
        last = m.end()
    return words


def phrases(text: str) -> list[list[str]]:
    """Our lists: phrases separated by "|". "cancel*" also means cancelled. ".." skips up to three words."""
    def part(p):
        if p == "..":
            return p
        # A Tamil ending replaces the dot on the last letter: ஆன்லைன் becomes ஆன்லைனில். So a stem goes without it.
        return fold(p.rstrip("*")).rstrip("\u0BCD") + "*" if p.endswith("*") else fold(p)
    out = []
    for phrase in re.split(r"[|\n]", text):
        parts = [part(p) for p in phrase.split()]
        if parts:
            out.append(parts)
            KNOWN.update(p.rstrip("*") for p in parts)
    return out


def one_typo(a: str, b: str) -> bool:
    """At most one letter added, missing, wrong, or swapped with its neighbour."""
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    return (a[i + 1:] == b[i + 1:] or a[i + 1:] == b[i:] or a[i:] == b[i + 1:]
            or (a[i:i + 2] == b[i:i + 2][::-1] and a[i + 2:] == b[i + 2:]))


@lru_cache(maxsize=100_000)
def same(typed: str, ours: str) -> bool:
    stem = ours.rstrip("*")
    if typed == stem or (ours.endswith("*") and typed.startswith(stem)):
        return True
    # A word that is in our lists is never read as a typo of another one: "vendum" (want), "vendam" (don't want).
    if len(stem) < 5 or not stem.isascii() or typed[:1] != stem[0] or typed in KNOWN:
        return False
    return one_typo(typed[:len(stem)] if ours.endswith("*") else typed, stem)


def match(phrase: list[str], words: list[Word], at: int) -> int | None:
    """The position of the phrase's last word, if the phrase starts at this word."""
    first, skip = at, 0
    for part in phrase:
        if part == "..":
            skip = 3
            continue
        while skip and at < len(words) and not same(words[at].key, part):
            at, skip = at + 1, skip - 1
        if at >= len(words) or not same(words[at].key, part) or (skip and words[at].clause != words[first].clause):
            return None
        at, skip = at + 1, 0
    return at - 1


def mentions(words: list[Word], table: list[tuple]) -> list[tuple]:
    """Every listed phrase, as (first word, last word, value). The longest phrase wins at each place."""
    found, at = [], 0
    while at < len(words):
        ends = [(end, value) for value, listed in table for phrase in listed
                if (end := match(phrase, words, at)) is not None]
        if ends:
            end, value = max(ends, key=lambda e: e[0])
            found.append((at, end, value))
            at = end
        at += 1
    return found
