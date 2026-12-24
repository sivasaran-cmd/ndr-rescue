"""Work nobody is waiting for: the chats' timers, and finding new failed deliveries.

The timers look at the database only when something changed or something is due. An idle app leaves the
database asleep, which keeps a free hosted database inside its monthly allowance.
"""
import logging
import queue
import threading
from datetime import datetime, timedelta

import httpx

from . import desk, settings, store, tms
from .privacy import describe_error

log = logging.getLogger("ndr")
POLL_EVERY = timedelta(minutes=10)  # the client wants every customer reached within 30 minutes

stopping = threading.Event()
nudges: queue.Queue[str] = queue.Queue(maxsize=500)  # parcels the TMS told us about through its webhook
tips = 0  # how many it has sent since the app started. /health shows it, so a dead webhook gets noticed


def start() -> None:
    stopping.clear()
    threading.Thread(target=_timers, daemon=True, name="timers").start()
    threading.Thread(target=_intake, daemon=True, name="intake").start()


def _safely(work, *args) -> None:
    """One bad parcel must not stop the others."""
    try:
        work(*args)
    except Exception as problem:
        log.error("%s failed: %s", work.__name__, describe_error(problem))


def _timers() -> None:
    next_due = settings.now()  # look once at the start, to pick up what a restart interrupted
    while not stopping.wait(2):
        now = settings.now()
        if desk.touched.is_set() or (next_due and now >= next_due):
            desk.touched.clear()
            next_due = run_due(now)


def run_due(now: datetime) -> datetime | None:
    """Run every timer that is due. Returns when to look again."""
    for chat_id in store.due(now):
        _safely(desk.run_timer, chat_id)
    following = store.next_due()
    return max(following, now + timedelta(seconds=30)) if following else None  # never a busy loop, even if one keeps failing


def _intake() -> None:
    if settings.public_url() and settings.get("TMS_API_KEY"):
        _safely(tms.client(settings.get("TMS_API_KEY")).register_webhook, settings.public_url() + "/api/tms/webhook")
    next_poll = settings.now()
    while not stopping.is_set():
        try:
            _safely(look_at, nudges.get(timeout=2))
        except queue.Empty:
            pass
        if settings.now() >= next_poll:
            next_poll = settings.now() + POLL_EVERY
            if settings.on("KEEP_AWAKE") and settings.public_url():
                _safely(httpx.get, settings.public_url() + "/health")
            if settings.on("AUTO_POLL"):
                _safely(poll)


_seen: dict[str, set[str]] = {}  # kept in memory, so that looking for news does not wake the database
_started: dict[str, int] = {}


def _has_room(key: str) -> bool:
    """Can the pilot take more parcels? If not, we don't call the TMS: one round is 43 calls, and it allows 30 a minute."""
    tenant = store.tenant_of(key)
    if tenant not in _seen:
        _seen[tenant], _started[tenant] = store.known_ndrs(tenant), store.count_polled(tenant)
    size = int(settings.get("PILOT_SIZE"))
    return not size or _started[tenant] < size


def _is_new(key: str, event: dict) -> bool:
    """A failed delivery that belongs to the pilot, and that we have not started on."""
    brands = {b.strip() for b in settings.get("PILOT_BRANDS").split(",") if b.strip()}
    return _has_room(key) and event["ndr_id"] not in _seen[store.tenant_of(key)] and (not brands or event["brand"] in brands)


def _contact(key: str, event: dict) -> None:
    desk.start(key, event["awb"], "poll", event)
    _seen[store.tenant_of(key)].add(event["ndr_id"])
    _started[store.tenant_of(key)] += 1


def poll() -> None:
    """The webhook sometimes drops events, so go through all open failed deliveries as well."""
    key = settings.get("TMS_API_KEY")
    if not _has_room(key):
        return
    for event in tms.client(key).open_ndrs():
        if _is_new(key, event):
            _safely(_contact, key, event)
        if stopping.is_set() or not _has_room(key):
            return  # before the next page is fetched


def look_at(awb: str) -> None:
    """The webhook only gives us a tip. The event itself is read from the TMS, so nobody can feed us a fake one."""
    key = settings.get("TMS_API_KEY")
    if not _has_room(key):
        return
    event = tms.client(key).ndr(awb)
    if event.get("status") != "closed" and _is_new(key, event):
        _contact(key, event)
