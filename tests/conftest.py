"""The real app, wired to the local copy of the TMS. No network, and no real waiting."""
from datetime import datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from app import jobs, main, settings, store, tms
from simulator import Sandbox

MONDAY = datetime(2026, 12, 21, 11, 0, tzinfo=settings.IST)


class World:
    def __init__(self, monkeypatch, database):
        for name, value in {"DATABASE_URL": database, "EVAL_HOOKS": "1", "OPS_PASSWORD": "let-me-in", "TMS_API_KEY": "ours",
                            "LLM_PROVIDER": "", "VOICE_CALLS": "0", "AUTO_POLL": "0", "PILOT_BRANDS": "", "PUBLIC_URL": ""}.items():
            monkeypatch.setenv(name, value)
        self.now, self.clients, self._patch = MONDAY, {}, monkeypatch
        monkeypatch.setattr(settings, "now", lambda: self.now)
        monkeypatch.setattr(tms, "client", self.client)
        monkeypatch.setattr(jobs, "start", lambda: None)  # tests run the jobs themselves
        monkeypatch.setattr(jobs, "_seen", {})
        jobs.stopping.clear()
        self.new_tms()

    def new_tms(self, **faults) -> Sandbox:
        """A new TMS, failing as badly as asked."""
        self.sandbox, self.clients = Sandbox(now=lambda: self.now, **faults), {}
        return self.sandbox

    def client(self, key: str) -> tms.TMS:
        if key not in self.clients:
            clock = [0.0]
            self.clients[key] = tms.TMS(key, transport=httpx.MockTransport(self.sandbox), clock=lambda: clock[0],
                                        sleep=lambda s: clock.__setitem__(0, clock[0] + s))
        return self.clients[key]

    # The contest's hooks

    def start(self, awb: str, key: str = "ours") -> str:
        answer = self.api.post("/api/eval/conversations", json={"awb": awb, "tms_api_key": key})
        assert answer.status_code == 200, answer.text
        self.last = [m["text"] for m in answer.json()["messages"]]
        return answer.json()["conversation_id"]

    def say(self, chat_id: str, *texts: str) -> str:
        for text in texts:
            answer = self.api.post(f"/api/eval/conversations/{chat_id}/messages", json={"text": text})
            assert answer.status_code == 200, answer.text
            self.last = [m["text"] for m in answer.json()["messages"]]
        return " ".join(self.last)

    def chat(self, reason: str, *texts: str, language: str = "en", key: str = "ours", skip: int = 0) -> tuple[str, str]:
        """A whole chat about a fresh test parcel, the way the contest would do it. Returns the chat id and the AWB."""
        awb = self.client(key).new_test_parcel(reason, language, "Kavya Sharma")["awb"]
        chat_id = self.start(awb, key)
        self.say(chat_id, *texts)
        return chat_id, awb

    def history(self, awb: str, key: str = "ours") -> list[str]:
        return self.sandbox.history(key, awb)

    # Time and the team

    def wait(self, **time) -> None:
        self.now += timedelta(**time)
        jobs.run_due(self.now)

    def sign_in(self) -> None:
        assert self.api.post("/api/login", json={"user": "ops", "password": "let-me-in"}).status_code == 200

    def ops(self, chat_id: str, action: str, body: dict | None = None, status: int = 200):
        answer = self.api.post(f"/api/ops/chats/{chat_id}/{action}", json=body)
        assert answer.status_code == status, answer.text
        return answer.json()

    def detail(self, chat_id: str) -> dict:
        return self.api.get(f"/api/ops/chats/{chat_id}").json()


@pytest.fixture
def world(monkeypatch, tmp_path, request):
    database = request.config.getoption("--database") or f"sqlite:///{tmp_path}/test.db"
    made = World(monkeypatch, database)
    if request.config.getoption("--database"):  # one shared database, so start each test empty
        with store.transaction() as db:
            for table in reversed(store.meta.sorted_tables):
                db.execute(table.delete())
    with TestClient(main.app) as made.api:
        yield made


def pytest_addoption(parser):
    parser.addoption("--database", default="", help="run on this Postgres database instead of SQLite")
