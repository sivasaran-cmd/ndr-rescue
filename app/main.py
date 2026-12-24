"""The web layer: the contest's test hooks, the customer's chat, the TMS webhook and the team's console."""
import json
import logging
import queue
import re
import secrets
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.sessions import SessionMiddleware

from . import claude, desk, flow, jobs, settings, store, tms
from .privacy import describe_error
from .when import delivery_days
from .wording import day_text

log = logging.getLogger("ndr")
PAGES = Path(__file__).parent / "pages"


@asynccontextmanager
async def lifespan(_: FastAPI):
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)  # its lines would show every address we call
    store.engine()
    if settings.get("LLM_PROVIDER") == "claude" and not claude.enabled():
        log.warning("ANTHROPIC_API_KEY is empty, so messages are read by the rules only")
    jobs.start()
    yield
    jobs.stopping.set()


app = FastAPI(title="NDR Rescue", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(SessionMiddleware, secret_key=settings.get("SECRET_KEY") or secrets.token_hex(32), max_age=7 * 24 * 3600,
                   same_site="lax", https_only=settings.public_url().startswith("https"))
app.mount("/static", StaticFiles(directory=PAGES), name="static")


@app.middleware("http")
async def safe_answers(request: Request, call_next):
    try:
        response = await call_next(request)
    except Exception as problem:
        route = request.scope.get("route")  # the pattern, not the address: that would hold the chat's id
        log.error("%s %s: %s", request.method, getattr(route, "path", "unknown"), describe_error(problem))
        response = JSONResponse({"detail": "Something went wrong on our side. Please try again."}, 500)
    response.headers.update({
        "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",  # a chat's address is the customer's key, so it must not leak through links
        "Cache-Control": "no-cache",       # ask each time, so nobody runs an old page against a new server
    })
    return response


class Text(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


def as_messages(texts: list[str]) -> list[dict]:
    return [{"text": text} for text in texts]


@app.exception_handler(tms.Refused)
def tms_refused(_, problem: tms.Refused):
    status = problem.status if problem.status in (401, 404) else 422
    return JSONResponse({"detail": f"The TMS said no: {problem.code}"}, status)


@app.exception_handler(tms.Unreachable)
def tms_unreachable(_, __):
    return JSONResponse({"detail": "The TMS is not answering. Please try again in a minute."}, 503)


@app.exception_handler(desk.NotFound)
def not_found(_, __):
    return JSONResponse({"detail": "Not found"}, 404)


@app.exception_handler(desk.NotNow)
def not_now(_, problem: desk.NotNow):
    return JSONResponse({"detail": str(problem)}, 409)


@app.get("/health")
def health():
    return {"ok": True, "webhook_tips": jobs.tips}  # leaves the database alone, so an uptime checker does not keep it awake


# The contest's test hooks. Paths and shapes are fixed by the brief.

class HookStart(BaseModel):
    awb: str = Field(min_length=1, max_length=64)
    tms_api_key: str = Field(min_length=1, max_length=256)


def hooks_on():
    if not settings.on("EVAL_HOOKS"):
        raise HTTPException(404)


hooks = APIRouter(prefix="/api/eval", dependencies=[Depends(hooks_on)])


@hooks.post("/conversations")
def hook_start(body: HookStart):
    chat_id, texts = desk.start(body.tms_api_key, body.awb, "hook")
    return {"conversation_id": chat_id, "messages": as_messages(texts)}


@hooks.post("/conversations/{chat_id}/messages")
def hook_message(chat_id: str, body: Text):
    return {"messages": as_messages(desk.receive(chat_id, body.text))}


# The customer's chat. The long random id in the link is what lets them in.

@app.get("/chat/{chat_id}")
def chat_page(chat_id: str):
    return FileResponse(PAGES / "chat.html")


@app.get("/api/chat/{chat_id}")
def chat_state(chat_id: str):
    chat = store.get(chat_id)
    if not chat:
        raise HTTPException(404)
    return {"brand": chat.case.brand, "language": chat.case.language, "messages": store.messages_of(chat_id), "ringing": chat.call == "ringing",
            "suggestions": [] if chat.held else flow.suggestions(chat.case, settings.now())}


@app.post("/api/chat/{chat_id}")
def chat_send(chat_id: str, body: Text):
    return {"messages": as_messages(desk.receive(chat_id, body.text))}


class Key(BaseModel):
    key: str = Field(pattern=r"^(answer|decline|hangup|[0-9])$")


@app.post("/api/call/{chat_id}")
def call_key(chat_id: str, body: Key):
    return desk.press(chat_id, body.key)


# The TMS's webhook. The body is only a hint: we read the event from the TMS ourselves.

@app.post("/api/tms/webhook")
async def tms_webhook(request: Request):
    body = (await request.body())[:20_000]
    try:
        found = re.search(r'"awb"\s*:\s*"([A-Za-z0-9]{4,32})"', json.dumps(json.loads(body)))
        if found and settings.get("TMS_API_KEY"):
            jobs.tips += 1
            jobs.nudges.put_nowait(found[1])
    except (ValueError, queue.Full):
        pass  # polling will find it
    return {"ok": True}


# Signing in

class Login(BaseModel):
    user: str = Field(max_length=100)
    password: str = Field(max_length=200)


@app.get("/login")
def login_page():
    return FileResponse(PAGES / "login.html")


@app.get("/api/login")
def login_hint():
    show = settings.on("SHOW_LOGIN") and settings.get("OPS_PASSWORD")
    return {"hint": f"Demo login: name {settings.get('OPS_USER')}, password {settings.get('OPS_PASSWORD')}" if show else ""}


@app.post("/api/login")
def login(body: Login, request: Request):
    if not settings.get("OPS_PASSWORD"):
        raise HTTPException(503, "The console is locked: OPS_PASSWORD is not set.")
    name_ok = secrets.compare_digest(body.user.strip().encode(), settings.get("OPS_USER").encode())
    if not (secrets.compare_digest(body.password.encode(), settings.get("OPS_PASSWORD").encode()) and name_ok):
        time.sleep(1)  # makes guessing slow
        raise HTTPException(401, "Wrong name or password.")
    request.session["user"] = settings.get("OPS_USER")
    return {"ok": True}


@app.post("/api/logout")
def logout(request: Request):
    request.session.clear()
    return {"ok": True}


def signed_in(request: Request):
    if request.session.get("user") != settings.get("OPS_USER"):
        raise HTTPException(401, "Please sign in.")


# The console

@app.get("/")
def console(request: Request):
    if request.session.get("user") != settings.get("OPS_USER"):
        return RedirectResponse("/login", 303)
    return FileResponse(PAGES / "console.html")


ops = APIRouter(prefix="/api/ops", dependencies=[Depends(signed_in)])


@ops.get("/overview")
def overview(view: str = "", source: str = "", reason: str = "", language: str = "", brand: str = "", search: str = ""):
    return {"metrics": store.metrics(source), "brands": store.brands_seen(),
            "chats": store.list_chats(view, source, reason, language, brand, search)}


@ops.get("/chats/{chat_id}")
def chat_detail(chat_id: str):
    chat = store.get(chat_id)
    if not chat:
        raise HTTPException(404)
    case = chat.case
    return {"id": chat.id, "source": chat.source, "phone": chat.phone_hint, "held": chat.held, "call": chat.call,
            "next_step": chat.next_step, "due_at": chat.due_at, "parcel": case.parcel, "language": case.language, "status": case.status,
            "outcome": case.outcome, "note": case.note, "plan": case.plan, "saved": case.saved, "messages": store.messages_of(chat_id),
            "timeline": store.timeline_of(chat),
            "days": [{"date": d.isoformat(), "label": day_text("en", d)} for d in delivery_days(settings.now().date())]}


@ops.get("/chats/{chat_id}/tms")
def chat_in_tms(chat_id: str):
    return desk.tms_view(chat_id)


class TestParcel(BaseModel):
    reason: Literal["unreachable", "address", "refused", "later", "cash"]
    language: Literal["en", "hinglish", "hi", "ta"]
    name: str = Field(default="Test Customer", min_length=1, max_length=40)


@ops.post("/test-parcel")
def test_parcel(body: TestParcel):
    if not settings.get("TMS_API_KEY"):
        raise HTTPException(503, "TMS_API_KEY is not set.")
    return {"id": desk.new_test_parcel(body.reason, body.language, body.name.strip() or "Test Customer")}


class Slot(BaseModel):
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    slot: Literal["morning", "afternoon", "evening"]


@ops.post("/chats/{chat_id}/book")
def book(chat_id: str, body: Slot):
    desk.settle(chat_id, {"date": body.date, "slot": body.slot})
    return {"ok": True}


@ops.post("/chats/{chat_id}/return")
def give_back(chat_id: str):
    desk.settle(chat_id, {"give_back": True})
    return {"ok": True}


@ops.post("/chats/{chat_id}/reply")
def team_reply(chat_id: str, body: Text):
    desk.reply(chat_id, body.text)
    return {"ok": True}


@ops.post("/chats/{chat_id}/{action}")
def team_action(chat_id: str, action: Literal["takeover", "release", "finish", "call"]):
    {"takeover": desk.take_over, "release": desk.release, "finish": desk.finish, "call": desk.call}[action](chat_id)
    return {"ok": True}


app.include_router(hooks)
app.include_router(ops)
