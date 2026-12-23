"""HTTP layer: eval hooks, customer chat, ops console."""
import logging
import secrets
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, Field

from . import agent, config, db, service
from .tms import TMSRejected, TMSUnavailable

STATIC = Path(__file__).parent / "static"
log = logging.getLogger("ndr")
stopping = threading.Event()


def background() -> None:
    jobs, rounds = [service.tick], 0
    while not stopping.wait(30):
        # New NDRs every 5 minutes: well inside the 30-minute target, and light on the rate limit.
        due = jobs + ([service.poll_ndrs] if config.env("AUTO_POLL") == "1" and rounds % 10 == 0 else [])
        rounds += 1
        for job in due:
            try:
                job()
            except Exception as e:  # keep the loop alive; log the type only, never customer data
                log.error("%s failed: %s", job.__name__, type(e).__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    db.init()
    stopping.clear()
    threading.Thread(target=background, daemon=True).start()
    yield
    stopping.set()


app = FastAPI(title="NDR Rescue", lifespan=lifespan)


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class EvalStart(BaseModel):
    awb: str = Field(min_length=1, max_length=64)
    tms_api_key: str = Field(min_length=1, max_length=256)


class Start(BaseModel):
    awb: str = Field(min_length=1, max_length=64)


def as_messages(texts: list[str]) -> list[dict]:
    return [{"text": t} for t in texts]


@app.exception_handler(TMSRejected)
def tms_rejected(_, e):
    return JSONResponse({"detail": f"TMS rejected the request: {e}"}, 422)


@app.exception_handler(TMSUnavailable)
def tms_unavailable(_, __):
    return JSONResponse({"detail": "TMS unavailable, try again"}, 503)


@app.exception_handler(service.OptedOut)
def opted_out(_, __):
    return JSONResponse({"detail": "customer has opted out"}, 409)


@app.exception_handler(KeyError)
def not_found(_, __):
    return JSONResponse({"detail": "not found"}, 404)


@app.exception_handler(ValueError)
def conflict(_, e):
    return JSONResponse({"detail": str(e)}, 409)


@app.get("/health")
def health():
    return {"ok": True}


# --- Contest test hooks. Paths and shapes are fixed by the brief. ---

def eval_only():
    if not config.eval_hooks_enabled():
        raise HTTPException(404)


hooks = APIRouter(prefix="/api/eval", dependencies=[Depends(eval_only)])


@hooks.post("/conversations")
def eval_start(body: EvalStart):
    cid, replies = service.start(body.awb, body.tms_api_key)
    return {"conversation_id": cid, "messages": as_messages(replies)}


@hooks.post("/conversations/{cid}/messages")
def eval_message(cid: str, body: Message):
    return {"messages": as_messages(service.receive(cid, body.text))}


# --- Customer chat. The random conversation id in the link is the customer's key. ---

@app.get("/chat/{cid}")
def chat_page(cid: str):
    return FileResponse(STATIC / "chat.html")


@app.get("/api/chat/{cid}")
def chat_history(cid: str):
    conv = db.get_conversation(cid)
    if not conv:
        raise HTTPException(404)
    call = service.latest_call(cid)
    return {"messages": db.rows("SELECT sender, text, at FROM messages WHERE conversation_id=? ORDER BY id", cid),
            "brand": conv["brand"], "suggestions": agent.suggestions(conv, config.now()),
            "ringing": bool(call and call["status"] == "ringing")}


@app.post("/api/chat/{cid}")
def chat_send(cid: str, body: Message):
    return {"messages": as_messages(service.receive(cid, body.text))}


class Key(BaseModel):
    key: str = Field(pattern=r"^(answer|decline|hangup|[0-9])$")


@app.post("/api/call/{cid}")
def call_key(cid: str, body: Key):
    return service.press(cid, body.key)


# --- Ops console ---

basic = HTTPBasic()


def ops_only(cred: HTTPBasicCredentials = Depends(basic)):
    password = config.env("OPS_PASSWORD")
    if not password:
        raise HTTPException(503, "set OPS_PASSWORD to open the console")
    user_ok = secrets.compare_digest(cred.username.encode(), config.env("OPS_USER", "ops").encode())
    if not (secrets.compare_digest(cred.password.encode(), password.encode()) and user_ok):
        raise HTTPException(401, headers={"WWW-Authenticate": "Basic"})


ops = APIRouter(dependencies=[Depends(ops_only)])


@ops.get("/")
def console():
    return FileResponse(STATIC / "console.html")


@ops.get("/api/ops/overview")
def overview(status: str = "", reason: str = "", q: str = ""):
    found = db.rows("""SELECT id, awb, brand, reason, lang, status, updated_at FROM conversations
        WHERE (?1='' OR status=?1) AND (?2='' OR reason=?2) AND (?3='' OR instr(lower(awb), lower(?3)))
        ORDER BY updated_at DESC LIMIT 200""", status, reason, q)
    return {"metrics": service.metrics(), "conversations": found}


@ops.get("/api/ops/conversations/{cid}")
def detail(cid: str):
    conv = db.get_conversation(cid)
    if not conv:
        raise HTTPException(404)
    return {"id": cid, "awb": conv["awb"], "brand": conv["brand"], "reason": conv["reason"], "status": conv["status"],
            "messages": db.rows("SELECT sender, text, at FROM messages WHERE conversation_id=? ORDER BY id", cid),
            "timeline": db.rows("SELECT type, detail, at FROM events WHERE awb=? ORDER BY id", conv["awb"])}


@ops.post("/api/ops/start")
def ops_start(body: Start):
    cid, _ = service.start(body.awb, config.env("TMS_API_KEY"))
    return {"id": cid}


@ops.post("/api/ops/conversations/{cid}/takeover")
def takeover(cid: str):
    service.set_human(cid, True)
    return {"ok": True}


@ops.post("/api/ops/conversations/{cid}/release")
def release(cid: str):
    service.set_human(cid, False)
    return {"ok": True}


@ops.post("/api/ops/conversations/{cid}/reply")
def reply(cid: str, body: Message):
    service.human_reply(cid, body.text)
    return {"ok": True}


@ops.post("/api/ops/conversations/{cid}/call")
def call(cid: str):
    service.call_customer(cid)
    return {"ok": True}


app.include_router(hooks)
app.include_router(ops)
