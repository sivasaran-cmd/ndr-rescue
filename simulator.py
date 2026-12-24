"""A local copy of Dellivery's TMS sandbox, written from how the real one answered on 24 December 2026.

Tests and the eval harness call it directly, with no network. It can fail the way the real one does:
random 500s, a limit per minute, and writes that are saved but whose answer never arrives.

To run it as a server for a local demo:
    uv run uvicorn simulator:serve --factory --port 9100
"""
import copy
import json
import random
import re
import threading
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

IST = ZoneInfo("Asia/Kolkata")
SLOTS = ("morning", "afternoon", "evening")
NOT_SERVED = {"999999", "799999"}
REMARKS = {"CUSTOMER_NOT_REACHABLE": "Phone switched off, no answer at door", "ADDRESS_ISSUE": "Pincode mismatch",
           "CUSTOMER_REFUSED": "Customer says not ordered", "FUTURE_DELIVERY_REQUESTED": "Customer asked to come later",
           "COD_NOT_READY": "Customer did not have cash"}
FIRST = {"brand": "Wakefit", "reason_code": "CUSTOMER_NOT_REACHABLE", "courier_remark": REMARKS["CUSTOMER_NOT_REACHABLE"],
         "attempt_no": 2, "payment_mode": "COD", "cod_amount": 399,
         "customer": {"name": "Kavya Sharma", "phone": "9167021521", "preferred_language": None},
         "address": {"line1": "108, Civil Lines", "city": "Mumbai", "pincode": "400013"},
         "items": [{"sku": "SKU8413", "name": "Kurta", "qty": 1}]}


def few_events() -> list[dict]:
    """Enough events for tests: every reason, several brands and languages, one phone number each."""
    events = []
    for n in range(60):
        event = copy.deepcopy(FIRST)
        reason = list(REMARKS)[n % 5]
        event.update(reason_code=reason, courier_remark=REMARKS[reason], brand=["Wakefit", "Plum", "boAt"][n % 3])
        event["customer"].update(phone=f"98{n:08}", preferred_language=[None, "hi", "ta", "en"][n % 4])
        events.append(event)
    return events


def pilot_events() -> list[dict]:
    """The pilot pack's 2,000 events, when the pack is in data/."""
    file = Path(__file__).parent / "data" / "ndr_events.jsonl"
    return [json.loads(line) for line in file.open(encoding="utf-8")] if file.exists() else few_events()


class Problem(Exception):
    def __init__(self, status: int, code: str, message: str, **headers):
        self.status, self.code, self.message, self.headers = status, code, message, headers


class Sandbox:
    """Call it with an httpx.Request to get an httpx.Response, so it can stand in for the network."""

    def __init__(self, error_rate=0.0, lose_rate=0.0, limit=None, seed=1, events=None, now=None):
        self.error_rate, self.lose_rate, self.limit = error_rate, lose_rate, limit
        self.random, self.lock = random.Random(seed), threading.Lock()
        self.events = events if events is not None else few_events()
        self.now = now or (lambda: datetime.now(IST))
        self.tenants: dict[str, dict[str, dict]] = {}  # key -> awb -> parcel
        self.answers: dict[tuple, dict] = {}           # idempotency keys already used
        self.windows: dict[str, tuple[int, int]] = {}
        self.calls = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        with self.lock:
            self.calls += 1
            try:
                status, body, headers = self._answer(request)
            except Problem as p:
                return httpx.Response(p.status, json={"error": {"code": p.code, "message": p.message}}, headers=p.headers)
            if request.method == "POST" and "/shipments/" in request.url.path and self.random.random() < self.lose_rate:
                # The write above is already saved. Only the answer is lost.
                if self.random.random() < 0.5:
                    raise httpx.ReadTimeout("the answer was lost", request=request)
                return httpx.Response(500, json={"error": {"code": "INTERNAL", "message": "Upstream timeout"}})
            return httpx.Response(status, json=body, headers=headers)

    # What the tests look at

    def parcel(self, key: str, awb: str) -> dict:
        return self.tenants[key][awb]

    def history(self, key: str, awb: str) -> list[str]:
        """Every change the TMS made, such as "REATTEMPT_SCHEDULED 2026-12-25 evening"."""
        return [f"{e['event']} {e['detail']}".strip() for e in self.parcel(key, awb)["timeline"][1:]]

    def awb(self, key: str, reason: str, language: str | None = None, skip: int = 0) -> str:
        """The AWB of a seeded parcel with this reason."""
        found = [a for a, p in self._parcels(key).items() if p["event"]["reason_code"] == reason
                 and (language is None or p["event"]["customer"]["preferred_language"] == language)]
        return found[skip]

    # How it answers

    def _answer(self, request: httpx.Request) -> tuple[int, dict, dict]:
        path, method = request.url.path, request.method
        body = json.loads(request.content or b"{}") if method == "POST" else {}
        if path == "/v1/sandbox/tenants":
            return 201, {"tenant_id": "t1", "api_key": "tms_" + uuid.uuid4().hex, "ndr_events": len(self.events)}, {}
        key = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        if not key or key == "wrong":
            raise Problem(401, "UNAUTHORIZED", "Missing or invalid API key")
        self._count(key)
        if self.random.random() < self.error_rate:
            raise Problem(500, "INTERNAL", "Upstream timeout")

        parcels = self._parcels(key)
        if path == "/v1/ndr":
            return 200, self._list(parcels, request.url.params), {}
        if path == "/v1/sandbox/ndr":
            return 201, self._add(parcels, "DLVS" + uuid.uuid4().hex[:8].upper(), self._test_event(body))["event"], {}
        if path == "/v1/webhooks":
            return 200, {"url": body.get("url")}, {}
        if m := re.fullmatch(r"/v1/pincodes/([^/]+)", path):
            valid = bool(re.fullmatch(r"[1-9]\d{5}", m[1]))
            return 200, {"pincode": m[1], "valid": valid, "serviceable": valid and m[1] not in NOT_SERVED}, {}
        if m := re.fullmatch(r"/v1/shipments/([^/]+)(?:/([a-z-]+))?", path):
            parcel = parcels.get(m[1])
            if not parcel:
                raise Problem(404, "NOT_FOUND", "No such shipment")
            if method == "GET":
                state = {k: v for k, v in self._state(parcel).items() if k != "payment_link" or v}
                return 200, state | {"brand": parcel["event"]["brand"], "cod_amount": parcel["event"]["cod_amount"],
                                     "timeline": parcel["timeline"]}, {}
            return self._write(key, parcel, m[2], body, request.headers.get("Idempotency-Key"))
        raise Problem(404, "NOT_FOUND", "No such path")

    def _count(self, key: str) -> None:
        if self.limit is None:
            return
        now = int(self.now().timestamp())
        window, used = self.windows.get(key, (0, 0))
        used = used + 1 if window == now // 60 else 1
        self.windows[key] = (now // 60, used)
        if used > self.limit:
            raise Problem(429, "RATE_LIMITED", "Too many requests", **{"Retry-After": str(60 - now % 60)})

    def _parcels(self, key: str) -> dict[str, dict]:
        if key not in self.tenants:
            prefix = f"DLV{len(self.tenants) + 1:03}"
            self.tenants[key] = {}
            for n, event in enumerate(self.events):
                self._add(self.tenants[key], f"{prefix}{n:06}", copy.deepcopy(event))
        return self.tenants[key]

    def _add(self, parcels: dict, awb: str, event: dict) -> dict:
        at = self.now().isoformat()
        event |= {"awb": awb, "ndr_id": awb.replace("DLV", "NDR"), "attempted_at": at}
        parcels[awb] = {"event": event, "status": "NDR", "next_attempt": None, "address": dict(event["address"]),
                        "payment_mode": "COD", "payment_link": None, "opted_out": False,
                        "timeline": [{"at": at, "event": "DELIVERY_FAILED", "detail": event["reason_code"]}]}
        return parcels[awb]

    def _test_event(self, body: dict) -> dict:
        """The real sandbox always copies its first event, so every test parcel shares one phone and one remark."""
        event = copy.deepcopy(FIRST)
        event["reason_code"] = body.get("reason_code", event["reason_code"])
        event["customer"]["preferred_language"] = body.get("language")
        event["customer"]["name"] = body.get("customer_name", event["customer"]["name"])
        return event

    def _list(self, parcels: dict, params) -> dict:
        if awb := params.get("awb"):
            found = [parcels[awb]["event"] | {"status": self._ndr_status(parcels[awb])}] if awb in parcels else []
            return {"data": found, "page": 1, "per_page": 1, "total": len(found), "next_page": None}
        size, page = min(int(params.get("per_page", 50)), 50), int(params.get("page", 1))
        rows = [p["event"] for p in parcels.values() if self._ndr_status(p) == params.get("status", "open")]
        return {"data": rows[(page - 1) * size:page * size], "page": page, "per_page": size, "total": len(rows),
                "next_page": page + 1 if page * size < len(rows) else None}

    @staticmethod
    def _ndr_status(parcel: dict) -> str:
        """An address fix or a payment change alone leaves the NDR open."""
        return "open" if parcel["status"] == "NDR" else "closed"

    @staticmethod
    def _state(parcel: dict) -> dict:
        return {"awb": parcel["event"]["awb"]} | {
            k: parcel[k] for k in ("status", "next_attempt", "address", "payment_mode", "payment_link", "opted_out")}

    def _write(self, key: str, parcel: dict, action: str, body: dict, idem: str | None) -> tuple[int, dict, dict]:
        if idem and (key, idem) in self.answers:
            # Same key: the first answer again, even when the body is different.
            return 200, self.answers[key, idem], {"Idempotent-Replay": "true"}
        if parcel["opted_out"] and action != "opt-out":
            raise Problem(409, "OPTED_OUT", "Customer opted out of messages")
        event, detail = self._change(parcel, action, body)
        parcel["timeline"].append({"at": self.now().isoformat(), "event": event, "detail": detail})
        answer = copy.deepcopy(self._state(parcel))
        if idem:
            self.answers[key, idem] = answer
        return 200, answer, {}

    def _change(self, parcel: dict, action: str, body: dict) -> tuple[str, str]:
        """Apply one change. Like the real one, it does not mind a re-attempt after a return."""
        awb = parcel["event"]["awb"]
        if action == "reattempt":
            today = self.now().astimezone(IST).date()
            last = today + timedelta(days=3)
            try:
                day = datetime.strptime(str(body.get("date")), "%Y-%m-%d").date()
            except ValueError:
                day = None
            if not day or not today <= day <= last:
                raise Problem(422, "BAD_DATE", f"date must be between {today} and {last}")
            if day.weekday() == 6:
                raise Problem(422, "SUNDAY", "No deliveries on Sunday")
            if body.get("slot") not in SLOTS:
                raise Problem(422, "BAD_SLOT", "slot must be morning, afternoon or evening")
            parcel.update(status="REATTEMPT_SCHEDULED", next_attempt={"date": body["date"], "slot": body["slot"]})
            return "REATTEMPT_SCHEDULED", f"{body['date']} {body['slot']}" + (f": {body['note']}" if body.get("note") else "")
        if action == "address":
            if not body.get("line1"):
                raise Problem(422, "BAD_ADDRESS", "line1 is required")
            if not re.fullmatch(r"[1-9]\d{5}", str(body.get("pincode"))):
                raise Problem(422, "BAD_PINCODE", "pincode must be 6 digits")
            if body["pincode"] in NOT_SERVED:
                raise Problem(422, "NOT_SERVICEABLE", "We do not deliver to this pincode")
            parcel["address"] = {"line1": body["line1"], "landmark": body.get("landmark"),
                                 "city": body.get("city") or parcel["address"]["city"], "pincode": body["pincode"]}
            return "ADDRESS_UPDATED", f"{body['line1']}, {body['pincode']}"
        if action == "payment-mode":
            if body.get("mode") != "prepaid":
                raise Problem(422, "BAD_MODE", "Only prepaid is supported")
            parcel.update(payment_mode="PREPAID_PENDING", payment_link=f"https://pay.dellivery.example/{awb}")
            return "PAYMENT_LINK_SENT", parcel["payment_link"]
        if action == "rto":
            parcel["status"] = "RTO_CONFIRMED"
            return "RTO_CONFIRMED", str(body.get("reason", ""))
        if action == "opt-out":
            parcel["opted_out"] = True
            return "CUSTOMER_OPTED_OUT", ""
        raise Problem(404, "NOT_FOUND", "No such path")


def serve():
    """The simulator as a small web server, as flaky as the real one."""
    from fastapi import FastAPI, Request, Response

    sandbox, app = Sandbox(error_rate=0.15, lose_rate=0.15, limit=30, events=pilot_events()), FastAPI()

    @app.api_route("/{path:path}", methods=["GET", "POST"])
    async def anything(request: Request):
        asked = httpx.Request(request.method, str(request.url), headers=dict(request.headers), content=await request.body())
        try:
            answer = sandbox(asked)
        except httpx.ReadTimeout:
            return Response(status_code=504)
        return Response(answer.content, answer.status_code, dict(answer.headers))

    return app
