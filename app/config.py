"""Settings from environment variables, and the one clock the app uses."""
import os
from datetime import datetime
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def eval_hooks_enabled() -> bool:
    return env("EVAL_HOOKS", "0").lower() in ("1", "true", "yes")


def now() -> datetime:
    return datetime.now(IST)
