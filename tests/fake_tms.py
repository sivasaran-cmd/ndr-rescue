"""A stand-in TMS for tests and local demos. Events have the pilot pack's shape; paths are assumed.
It fails on purpose: random 500s, and writes that succeed but whose response is lost.
Run it alone: uv run uvicorn tests.fake_tms:app --port 9000
"""
import random

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

KINDS = [("CUSTOMER_NOT_REACHABLE", "Phone switched off, no answer at door"), ("ADDRESS_ISSUE", "Pincode mismatch"),
         ("CUSTOMER_REFUSED", "Customer says not ordered"), ("CUSTOMER_REFUSED", "Refused at door"),
         ("FUTURE_DELIVERY_REQUESTED", "Customer asked to come later"), ("COD_NOT_READY", "Customer did not have cash")]
WRITES = {"address", "payment-mode", "reattempt", "rto", "opt-out"}
NOT_SERVED = {"999999", "799999"}


def make(fail_rate=0.0, lose_rate=0.0, seed=1, honour_keys=True, count=60, page=50):
    app, rng = FastAPI(), random.Random(seed)
    app.state.shipments = {f"AWB{i:03}": {
        "ndr_id": f"NDR{i:03}", "awb": f"AWB{i:03}", "brand": "Demo Store", "status": "NDR",
        "reason_code": KINDS[i % 6][0], "courier_remark": KINDS[i % 6][1], "attempt_no": 1, "payment_mode": "COD",
        "cod_amount": 299 + 50 * (i % 9), "items": [{"name": ["Kurta", "Trimmer", "Face wash"][i % 3], "qty": 1}],
        "customer": {"name": "Test Customer", "phone": f"98765{i:05}", "preferred_language": [None, "hi", "ta", "en"][i // 6 % 4]},
        "address": {"line1": "1, Old Road", "city": "Pune", "pincode": "411001"}} for i in range(count)}
    app.state.applied = []  # every write that really changed something
    seen = set()

    @app.middleware("http")
    async def failures(request: Request, call_next):
        if rng.random() < fail_rate:
            return JSONResponse({"error": "random"}, 500)
        response = await call_next(request)
        if request.method == "POST" and rng.random() < lose_rate:
            return JSONResponse({"error": "response lost"}, 500)
        return response

    @app.get("/v1/ndr-events")
    def events(cursor: int = 0):
        items = list(app.state.shipments.values())[cursor:cursor + page]
        more = cursor + page < len(app.state.shipments)
        return {"items": items, "next_cursor": cursor + page if more else None}

    @app.get("/v1/pincodes/{pincode}")
    def pincode(pincode: str):
        return {"serviceable": pincode not in NOT_SERVED}

    @app.get("/v1/shipments/{awb}")
    def shipment(awb: str):
        return app.state.shipments.get(awb) or JSONResponse({"error": "unknown awb"}, 404)

    @app.post("/v1/shipments/{awb}/{action}")
    async def write(awb: str, action: str, request: Request):
        s, body = app.state.shipments[awb], await request.json()
        key = request.headers.get("Idempotency-Key")
        if honour_keys and key in seen:
            return s
        if action not in WRITES or (s["status"] == "RTO_CONFIRMED" and action != "opt-out"):
            return JSONResponse({"error": "not allowed"}, 409)
        if action == "address" and body["pincode"] in NOT_SERVED:
            return JSONResponse({"error": "pincode not served"}, 422)
        seen.add(key)
        app.state.applied.append((awb, action, body))
        if action == "reattempt":
            s.update(status="REATTEMPT_SCHEDULED", reattempt=body)
        elif action == "rto":
            s.update(status="RTO_CONFIRMED")
        elif action == "opt-out":
            s.update(opted_out=True)
        elif action == "address":
            s["address"] = s["address"] | body
        else:
            s.update(body)
        return s

    return app


app = make(fail_rate=0.1, lose_rate=0.2)
