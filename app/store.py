"""The database: SQLite on a laptop, Postgres when hosted. The same code runs on both."""
import hashlib
import statistics
import threading
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta

from sqlalchemy import (JSON, Boolean, Column, Engine, Float, Integer, MetaData, Table, Text, create_engine, event, func, or_,
                        select)
from sqlalchemy.exc import IntegrityError

from . import settings
from .flow import Case

meta = MetaData()
tenants = Table("tenants", meta, Column("id", Text, primary_key=True), Column("api_key", Text, nullable=False))
chats = Table(
    "chats", meta,
    Column("id", Text, primary_key=True),
    Column("tenant", Text, nullable=False, index=True),  # which TMS key it belongs to. Tenants never mix.
    Column("source", Text, nullable=False),              # poll (real outreach), test (console button) or hook (contest tests)
    Column("awb", Text, nullable=False, index=True),
    Column("ndr_id", Text),
    Column("phone_hash", Text, index=True),
    Column("phone_hint", Text),
    Column("brand", Text), Column("reason", Text), Column("language", Text),  # copies of what is in the case, for filtering
    Column("status", Text, index=True), Column("outcome", Text), Column("note", Text),
    Column("held", Boolean, nullable=False),             # a person has taken over
    Column("call", Text, nullable=False),                # ringing, live, over, or nothing
    Column("next_step", Text, nullable=False),           # the one timer of this chat: what happens next...
    Column("due_at", Text, index=True),                  # ...and when
    Column("case", JSON, nullable=False),
    Column("created_at", Text, nullable=False), Column("updated_at", Text, nullable=False), Column("resolved_at", Text))
messages = Table("messages", meta, Column("id", Integer, primary_key=True), Column("chat_id", Text, nullable=False, index=True),
                 Column("sender", Text, nullable=False), Column("text", Text, nullable=False), Column("at", Text, nullable=False))
events = Table("events", meta, Column("id", Integer, primary_key=True), Column("tenant", Text, nullable=False),
               Column("awb", Text, nullable=False, index=True), Column("chat_id", Text), Column("kind", Text, nullable=False),
               Column("detail", Text, nullable=False), Column("at", Text, nullable=False))
# Every change is written here before it is sent. Its id is also its idempotency key, for ever.
changes = Table("changes", meta, Column("id", Text, primary_key=True), Column("chat_id", Text, nullable=False, index=True),
                Column("number", Integer, nullable=False), Column("action", Text, nullable=False), Column("details", JSON, nullable=False),
                Column("status", Text, nullable=False), Column("tries", Integer, nullable=False), Column("result", Text, nullable=False),
                Column("at", Text, nullable=False))
opt_outs = Table("opt_outs", meta, Column("tenant", Text, primary_key=True), Column("awb", Text, primary_key=True),
                 Column("phone_hash", Text, index=True), Column("at", Text, nullable=False))
llm_calls = Table("llm_calls", meta, Column("id", Integer, primary_key=True), Column("chat_id", Text, nullable=False),
                  Column("model", Text, nullable=False), Column("usd", Float, nullable=False), Column("at", Text, nullable=False))


@dataclass
class Chat:
    id: str
    tenant: str
    source: str
    case: Case
    phone_hash: str = ""
    phone_hint: str = ""
    held: bool = False
    call: str = ""
    next_step: str = ""
    due_at: str | None = None
    created_at: str = ""
    updated_at: str = ""
    resolved_at: str | None = None

    @property
    def awb(self) -> str:
        return self.case.parcel["awb"]


# Connecting

_engines: dict[str, Engine] = {}
_lock = threading.Lock()


def engine() -> Engine:
    url = settings.get("DATABASE_URL")
    with _lock:
        if url not in _engines:
            _engines[url] = _open(url)
            meta.create_all(_engines[url])
        return _engines[url]


def _open(url: str) -> Engine:
    if not url.startswith("sqlite"):
        # Hosted Postgres closes idle connections, so each one is checked before it is used.
        return create_engine("postgresql+psycopg://" + url.split("://", 1)[1], pool_pre_ping=True, pool_size=5, hide_parameters=True)
    made = create_engine(url, connect_args={"timeout": 30}, hide_parameters=True)  # an error must not log messages or keys

    @event.listens_for(made, "connect")
    def prepare(connection, _):
        connection.isolation_level = None  # SQLAlchemy decides when a transaction starts, see below
        connection.execute("PRAGMA journal_mode=WAL")

    @event.listens_for(made, "begin")
    def begin(connection):
        connection.exec_driver_sql("BEGIN IMMEDIATE")  # wait for the lock now, instead of failing halfway through
    return made


def transaction():
    """Everything inside happens, or none of it."""
    return engine().begin()


def _add_once(db, table: Table, **values) -> None:
    """Add a row unless it is there already, even when two chats try at the same moment."""
    try:
        with db.begin_nested():
            db.execute(table.insert().values(**values))
    except IntegrityError:
        pass


def iso(at: datetime | None = None) -> str:
    return (at or settings.now()).astimezone(settings.IST).isoformat(timespec="seconds")


# Tenants

def tenant_of(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def remember_key(db, key: str) -> None:
    """Kept so that a change can still be finished after a restart."""
    if not db.execute(select(tenants.c.id).where(tenants.c.id == tenant_of(key))).first():
        _add_once(db, tenants, id=tenant_of(key), api_key=key)


def key_of(tenant: str) -> str:
    with transaction() as db:
        return db.execute(select(tenants.c.api_key).where(tenants.c.id == tenant)).scalar_one()


# Chats

def _row(chat: Chat) -> dict:
    case = chat.case
    return {"tenant": chat.tenant, "source": chat.source, "awb": chat.awb, "ndr_id": case.parcel["ndr_id"],
            "phone_hash": chat.phone_hash, "phone_hint": chat.phone_hint, "brand": case.brand, "reason": case.parcel["reason"],
            "language": case.language, "status": case.status, "outcome": case.outcome, "note": case.note, "held": chat.held,
            "call": chat.call, "next_step": chat.next_step, "due_at": chat.due_at, "case": asdict(case),
            "created_at": chat.created_at, "updated_at": chat.updated_at, "resolved_at": chat.resolved_at}


def _chat(row) -> Chat:
    return Chat(id=row.id, tenant=row.tenant, source=row.source, case=Case(**row.case), phone_hash=row.phone_hash,
                phone_hint=row.phone_hint, held=row.held, call=row.call, next_step=row.next_step, due_at=row.due_at,
                created_at=row.created_at, updated_at=row.updated_at, resolved_at=row.resolved_at)


def add(db, chat: Chat) -> None:
    chat.created_at = chat.updated_at = iso()
    db.execute(chats.insert().values(id=chat.id, **_row(chat)))


def save(db, chat: Chat) -> None:
    chat.updated_at = iso()
    if chat.case.outcome and not chat.resolved_at:
        chat.resolved_at = chat.updated_at
    db.execute(chats.update().where(chats.c.id == chat.id).values(**_row(chat)))


def get(chat_id: str) -> Chat | None:
    with transaction() as db:
        row = db.execute(select(chats).where(chats.c.id == chat_id)).first()
    return _chat(row) if row else None


def open_chats(tenant: str, awb: str) -> list[Chat]:
    with transaction() as db:
        rows = db.execute(select(chats).where(chats.c.tenant == tenant, chats.c.awb == awb, chats.c.status == "open")).all()
    return [_chat(row) for row in rows]


def known_ndrs(tenant: str) -> set[str]:
    with transaction() as db:
        return set(db.execute(select(chats.c.ndr_id).where(chats.c.tenant == tenant)).scalars())


def count_polled(tenant: str) -> int:
    with transaction() as db:
        return db.execute(select(func.count()).select_from(chats).where(chats.c.tenant == tenant, chats.c.source == "poll")).scalar_one()


# Messages and the timeline

def say(db, chat: Chat, sender: str, texts: list[str]) -> None:
    for text in texts:
        db.execute(messages.insert().values(chat_id=chat.id, sender=sender, text=text, at=iso()))
    if texts:
        log(db, chat, "message_in" if sender == "customer" else "message_out", {"agent": "from the agent", "ops": "from the team"}.get(sender, ""))


def log(db, chat: Chat, kind: str, detail: str = "") -> None:
    """One line on the parcel's timeline. Never holds what the customer wrote."""
    db.execute(events.insert().values(tenant=chat.tenant, awb=chat.awb, chat_id=chat.id, kind=kind, detail=detail, at=iso()))


def messages_of(chat_id: str) -> list[dict]:
    with transaction() as db:
        rows = db.execute(select(messages.c.sender, messages.c.text, messages.c.at).where(messages.c.chat_id == chat_id).order_by(messages.c.id))
        return [dict(r._mapping) for r in rows]


def timeline_of(chat: Chat) -> list[dict]:
    with transaction() as db:
        rows = db.execute(select(events.c.kind, events.c.detail, events.c.at)
                          .where(events.c.tenant == chat.tenant, events.c.awb == chat.awb).order_by(events.c.id))
        return [dict(r._mapping) for r in rows]


# Changes for the TMS

def queue(db, chat: Chat, wanted: list[tuple[str, dict]]) -> None:
    number = db.execute(select(func.count()).where(changes.c.chat_id == chat.id)).scalar_one()
    for action, details in wanted:
        number += 1
        db.execute(changes.insert().values(id=f"{chat.id}-{number}", chat_id=chat.id, number=number, action=action, details=details,
                                           status="waiting", tries=0, result="", at=iso()))


def waiting(chat_id: str) -> list:
    with transaction() as db:
        return db.execute(select(changes).where(changes.c.chat_id == chat_id, changes.c.status == "waiting").order_by(changes.c.number)).all()


def count_try(change_id: str) -> None:
    with transaction() as db:
        db.execute(changes.update().where(changes.c.id == change_id).values(tries=changes.c.tries + 1))


def settle(db, change_id: str, status: str, result: str) -> None:
    db.execute(changes.update().where(changes.c.id == change_id).values(status=status, result=result, at=iso()))


# Opting out

def opt_out(db, chat: Chat) -> None:
    _add_once(db, opt_outs, tenant=chat.tenant, awb=chat.awb, phone_hash=chat.phone_hash if chat.source == "poll" else "", at=iso())
    if chat.source == "poll" and chat.phone_hash:
        # The same person may be waiting for other parcels. STOP covers those chats too.
        others = db.execute(select(chats).where(chats.c.tenant == chat.tenant, chats.c.phone_hash == chat.phone_hash, chats.c.source == "poll",
                                                chats.c.id != chat.id, chats.c.status.in_(["open", "ops", "closed"]))).all()
        for other in map(_chat, others):
            other.case.status, other.case.note, other.next_step, other.due_at = "opted_out", "opted out in another chat", "", None
            other.held = False  # the team may not write either
            save(db, other)


def has_opted_out(chat: Chat) -> bool:
    """Outreach we start ourselves is blocked by phone number. Test parcels all share one number in the sandbox,
    so for those only the parcel itself counts, as in the TMS."""
    same = opt_outs.c.awb == chat.awb
    if chat.source == "poll" and chat.phone_hash:
        same = or_(same, opt_outs.c.phone_hash == chat.phone_hash)
    with transaction() as db:
        return db.execute(select(opt_outs.c.awb).where(opt_outs.c.tenant == chat.tenant, same)).first() is not None


# Timers

def due(now: datetime) -> list[str]:
    with transaction() as db:
        return list(db.execute(select(chats.c.id).where(chats.c.due_at <= iso(now)).order_by(chats.c.due_at)).scalars())


def next_due() -> datetime | None:
    with transaction() as db:
        first = db.execute(select(func.min(chats.c.due_at))).scalar()
    return datetime.fromisoformat(first) if first else None


# For the console

VIEWS = {"ops": chats.c.status == "ops", "open": chats.c.status == "open", "rescued": chats.c.outcome == "rescued",
         "returned": chats.c.outcome == "returned", "ended": chats.c.status.in_(["closed", "opted_out"])}


def _scope(source: str):
    return chats.c.source.in_(["poll", "test"]) if source == "pilot" else chats.c.source == "hook" if source == "hook" else chats.c.id != ""


def list_chats(view: str = "", source: str = "", reason: str = "", language: str = "", brand: str = "", search: str = "") -> list[dict]:
    query = select(chats).where(_scope(source))
    if view in VIEWS:
        query = query.where(VIEWS[view])
    for column, value in ((chats.c.reason, reason), (chats.c.language, language), (chats.c.brand, brand)):
        if value:
            query = query.where(column == value)
    if search:
        query = query.where(chats.c.awb.ilike(f"%{search.replace('%', '')}%"))
    # Whoever has waited longest for the team comes first. Everything else: the latest first.
    order = chats.c.updated_at.asc() if view == "ops" else chats.c.updated_at.desc()
    with transaction() as db:
        rows = db.execute(query.order_by(order).limit(100)).all()
    return [{"id": r.id, "awb": r.awb, "brand": r.brand, "reason": r.reason, "language": r.language, "status": r.status,
             "outcome": r.outcome, "note": r.note, "held": r.held, "source": r.source, "updated_at": r.updated_at,
             "name": r.case["parcel"]["name"], "item": r.case["parcel"]["item"]} for r in rows]


def brands_seen() -> list[str]:
    with transaction() as db:
        return sorted(db.execute(select(chats.c.brand).distinct()).scalars())


def metrics(source: str = "") -> dict:
    scope = _scope(source)
    with transaction() as db:
        def count(*where) -> int:
            return db.execute(select(func.count()).select_from(chats).where(scope, *where)).scalar_one()
        views, total = {name: count(where) for name, where in VIEWS.items()}, count()
        contacted = count(or_(chats.c.status != "opted_out", chats.c.note != "had already opted out"))
        times = db.execute(select(chats.c.created_at, chats.c.resolved_at).where(scope, chats.c.resolved_at.is_not(None))).all()
        ours = select(chats.c.id).where(scope)
        sent = db.execute(select(func.count()).select_from(messages).where(messages.c.sender != "customer", messages.c.chat_id.in_(ours))).scalar_one()
        usd = db.execute(select(func.sum(llm_calls.c.usd)).where(llm_calls.c.chat_id.in_(ours))).scalar() or 0
    minutes = [(datetime.fromisoformat(end) - datetime.fromisoformat(start)) / timedelta(minutes=1) for start, end in times]
    rescued, returned = views["rescued"], views["returned"]
    cost = sent * float(settings.get("COST_PER_MESSAGE_INR")) + usd * float(settings.get("INR_PER_USD"))
    return {"contacted": contacted, "resolved": rescued + returned, "rescued": rescued,
            "rescued_pct": round(100 * rescued / contacted, 1) if contacted else None,
            "median_minutes": round(statistics.median(minutes), 1) if minutes else None,
            "cost_per_rescue": round(cost / rescued, 2) if rescued else None, "views": views | {"": total}}


def count_llm_call(chat_id: str, model: str, usd: float) -> None:
    with transaction() as db:
        db.execute(llm_calls.insert().values(chat_id=chat_id, model=model, usd=usd, at=iso()))
