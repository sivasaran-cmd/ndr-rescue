"""SQLite storage. One short-lived connection per call, so threads never share one."""
import json
import sqlite3
from contextlib import contextmanager

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
  id TEXT PRIMARY KEY, awb TEXT NOT NULL, ndr_id TEXT, name TEXT, tms_key TEXT NOT NULL, phone_hash TEXT,
  brand TEXT, reason TEXT NOT NULL, lang TEXT NOT NULL, stage TEXT NOT NULL,
  status TEXT NOT NULL, draft TEXT NOT NULL DEFAULT '{}', confused INTEGER NOT NULL DEFAULT 0,
  reminded INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  resolved_at TEXT);
CREATE TABLE IF NOT EXISTS messages (
  id INTEGER PRIMARY KEY, conversation_id TEXT NOT NULL, sender TEXT NOT NULL,
  text TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY, awb TEXT NOT NULL, conversation_id TEXT, type TEXT NOT NULL,
  detail TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS writes (
  key TEXT PRIMARY KEY, conversation_id TEXT NOT NULL, seq INTEGER NOT NULL, action TEXT NOT NULL,
  payload TEXT NOT NULL, status TEXT NOT NULL, note TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS llm_calls (
  id INTEGER PRIMARY KEY, conversation_id TEXT NOT NULL, model TEXT NOT NULL, usd REAL NOT NULL, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS calls (
  id INTEGER PRIMARY KEY, conversation_id TEXT NOT NULL, status TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS opt_outs (phone_hash TEXT PRIMARY KEY, at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS conversations_ndr ON conversations(ndr_id);
CREATE INDEX IF NOT EXISTS messages_conv ON messages(conversation_id);
CREATE INDEX IF NOT EXISTS events_awb ON events(awb);
CREATE INDEX IF NOT EXISTS conversations_awb ON conversations(awb);
"""


@contextmanager
def connect():
    con = sqlite3.connect(config.env("DB_PATH", "ndr.db"), timeout=10)
    con.row_factory = sqlite3.Row
    try:
        with con:  # commit on success, roll back on error
            yield con
    finally:
        con.close()


def init() -> None:
    with connect() as con:
        con.execute("PRAGMA journal_mode=WAL")
        con.executescript(SCHEMA)


def rows(sql: str, *args) -> list[dict]:
    with connect() as con:
        return [dict(r) for r in con.execute(sql, args)]


def one(sql: str, *args) -> dict | None:
    found = rows(sql, *args)
    return found[0] if found else None


def run(sql: str, *args) -> int:
    with connect() as con:
        return con.execute(sql, args).rowcount


def stamp() -> str:
    return config.now().isoformat(timespec="seconds")


def get_conversation(cid: str) -> dict | None:
    conv = one("SELECT * FROM conversations WHERE id=?", cid)
    if conv:
        conv["draft"] = json.loads(conv["draft"])
    return conv


def save_conversation(conv: dict) -> None:
    run("""UPDATE conversations SET lang=?, stage=?, status=?, draft=?, confused=?, reminded=?,
           updated_at=?, resolved_at=? WHERE id=?""",
        conv["lang"], conv["stage"], conv["status"], json.dumps(conv["draft"], ensure_ascii=False),
        conv["confused"], conv["reminded"], stamp(), conv["resolved_at"], conv["id"])


def add_message(cid: str, sender: str, text: str) -> None:
    run("INSERT INTO messages(conversation_id, sender, text, at) VALUES (?,?,?,?)", cid, sender, text, stamp())


def add_event(awb: str, cid: str | None, kind: str, detail: str = "") -> None:
    """Timeline entry. Callers pass details that hold no customer PII."""
    run("INSERT INTO events(awb, conversation_id, type, detail, at) VALUES (?,?,?,?,?)", awb, cid, kind, detail, stamp())
