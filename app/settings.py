"""Settings from environment variables, and the one clock the app reads."""
import os
from datetime import datetime
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

DEFAULTS = {
    "DATABASE_URL": "sqlite:///ndr.db",
    "TMS_BASE_URL": "https://d2fx6o52qv8n2b.cloudfront.net",
    "TMS_API_KEY": "",           # our own TMS key, for the pilot and for test parcels
    "EVAL_HOOKS": "0",           # 1 turns on /api/eval/*
    "AUTO_POLL": "0",            # 1 starts a chat for every new failed delivery
    "PILOT_BRANDS": "",          # names separated by commas; empty means every brand
    "VOICE_CALLS": "1",          # 1 calls a silent customer once before the desk gets the parcel
    "REMIND_AFTER_MIN": "60",    # silence before each automatic step: reminder, call, desk
    "OPS_USER": "ops",
    "OPS_PASSWORD": "",          # the console stays locked while this is empty
    "LOGIN_HINT": "",            # shown on the login page, such as a demo login
    "SECRET_KEY": "",            # signs the login cookie
    "PUBLIC_URL": "",            # this app's address, to register the TMS webhook. Render sets its own, see below
    "KEEP_AWAKE": "0",           # 1 calls our own address every 10 minutes, because free hosting sleeps after 15 idle ones
    "LLM_PROVIDER": "",          # "claude" lets Claude read messages
    "CLAUDE_MODEL": "claude-opus-5-6",
    "INR_PER_USD": "90",         # assumed exchange rate
    "COST_PER_MESSAGE_INR": "0.145",  # the higher of two published WhatsApp utility rates for India
}


def get(name: str) -> str:
    return os.environ.get(name) or DEFAULTS[name]


def on(name: str) -> bool:
    return get(name).lower() in ("1", "true", "yes", "on")


def public_url() -> str:
    return (get("PUBLIC_URL") or os.environ.get("RENDER_EXTERNAL_URL", "")).rstrip("/")


def now() -> datetime:
    return datetime.now(IST)
