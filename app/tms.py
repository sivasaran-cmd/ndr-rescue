"""Everything we say to Dellivery's TMS, and how we stay safe when it fails.

What the sandbox taught us:
- About one call in five fails with a 500, and those count towards the limit of 30 a minute.
- A write can be saved while its answer is lost, so "it failed" really means "we don't know".
- Sending a write again with the SAME Idempotency-Key is safe: the TMS repeats its first answer.
  Sending it with a new key books the courier twice.
- After an opt-out it refuses every other change with 409 OPTED_OUT.
"""
import random
import threading
import time
from collections import deque
from urllib.parse import quote

import httpx

from . import settings

WINDOW = 60.0      # seconds
OURS = 28          # calls per window we allow ourselves, out of the TMS's 30
BACKGROUND = 16    # background work stops here, so a waiting customer always finds room

REASONS = {"CUSTOMER_NOT_REACHABLE": "unreachable", "ADDRESS_ISSUE": "address", "CUSTOMER_REFUSED": "refused",
           "FUTURE_DELIVERY_REQUESTED": "later", "COD_NOT_READY": "cash"}
# In all 2,000 pilot events the first two digits of the pincode give the city.
CITIES = {"11": "Delhi", "22": "Lucknow", "30": "Jaipur", "40": "Mumbai", "41": "Pune", "50": "Hyderabad",
          "56": "Bengaluru", "60": "Chennai", "64": "Coimbatore", "80": "Patna"}


class Refused(Exception):
    """The TMS understood and said no. Sending the same thing again cannot help."""

    def __init__(self, status: int, code: str):
        super().__init__(code)
        self.status, self.code = status, code


class Unreachable(Exception):
    """Still no clear answer when our patience ran out. A write may or may not have been saved."""


class Limiter:
    """Counts our calls in the last 60 seconds."""

    def __init__(self, clock=time.monotonic):
        self.clock, self.calls, self.lock = clock, deque(), threading.Lock()

    def take(self, background: bool) -> float:
        """0 when the call may go now, or the seconds to wait before asking again."""
        with self.lock:
            now = self.clock()
            while self.calls and now - self.calls[0] >= WINDOW:
                self.calls.popleft()
            limit = BACKGROUND if background else OURS
            if len(self.calls) < limit:
                self.calls.append(now)
                return 0
            return WINDOW - (now - self.calls[-limit])


class TMS:
    def __init__(self, key: str, transport=None, clock=time.monotonic, sleep=time.sleep):
        self.clock, self.sleep = clock, sleep
        self.limiter = Limiter(clock)
        self.pincodes: dict[str, bool] = {}
        self.http = httpx.Client(base_url=settings.get("TMS_BASE_URL"), transport=transport, timeout=12.0,
                                 headers={"Authorization": f"Bearer {key}"})

    def _call(self, method: str, path: str, *, body=None, params=None, headers=None, background=False) -> httpx.Response:
        """Try until there is a clear answer, for at most 80 seconds (10 minutes in the background)."""
        give_up = self.clock() + (600 if background else 80)
        tries = 0
        while True:
            wait = self.limiter.take(background)
            if not wait:
                wait = min(0.4 * 2 ** tries, 8) * random.uniform(0.6, 1)  # wait longer each time, never in step with others
                tries += 1
                try:
                    res = self.http.request(method, path, json=body, params=params, headers=headers)
                    if res.is_success:
                        res.json()  # an answer cut short is no answer
                        return res
                    if res.status_code == 429:
                        wait = float(res.headers.get("Retry-After", 5))
                    elif res.status_code < 500:
                        raise Refused(res.status_code, _error_code(res))
                except (httpx.TransportError, ValueError):
                    pass  # no answer, or not a readable one: we don't know what happened
            if self.clock() + wait > give_up:
                raise Unreachable(path)
            self.sleep(wait)

    # Reading

    def ndr(self, awb: str) -> dict:
        """The failed-delivery event for one parcel. Only this call has the customer and the reason."""
        found = self._call("GET", "/v1/ndr", params={"awb": awb}).json()["data"]
        if not found:
            raise Refused(404, "NOT_FOUND")
        return found[0]

    def open_ndrs(self):
        """Every open failed delivery, page by page."""
        page = 1
        while page:
            answer = self._call("GET", "/v1/ndr", params={"status": "open", "page": page, "per_page": 50}, background=True).json()
            yield from answer["data"]
            page = answer["next_page"]

    def shipment(self, awb: str) -> dict:
        return self._call("GET", f"/v1/shipments/{quote(awb, safe='')}").json()

    def delivers_to(self, pincode: str) -> bool:
        """Answers are remembered, because every call counts towards the limit."""
        if pincode not in self.pincodes:
            try:
                self.pincodes[pincode] = bool(self._call("GET", f"/v1/pincodes/{quote(pincode, safe='')}").json()["serviceable"])
            except Unreachable:
                return True  # don't stop the customer: the TMS checks again when we save the address
        return self.pincodes[pincode]

    # Writing

    def write(self, awb: str, action: str, details: dict, key: str) -> tuple[dict, bool]:
        """Send one change. Returns the parcel as the TMS now has it, and whether this answer was a repeat.

        `key` belongs to this one change for ever. Every retry uses it, so the change can only happen once.
        """
        path, body = _wire(action, details)
        res = self._call("POST", f"/v1/shipments/{quote(awb, safe='')}/{path}", body=body, headers={"Idempotency-Key": key})
        return res.json(), res.headers.get("Idempotent-Replay") == "true"

    # Sandbox only

    def new_test_parcel(self, reason: str, language: str, name: str) -> dict:
        body = {"reason_code": {v: k for k, v in REASONS.items()}[reason], "language": language, "customer_name": name}
        return self._call("POST", "/v1/sandbox/ndr", body=body).json()

    def register_webhook(self, url: str) -> None:
        self._call("POST", "/v1/webhooks", body={"url": url}, background=True)


def _error_code(res: httpx.Response) -> str:
    try:
        return res.json()["error"]["code"]
    except (ValueError, KeyError, TypeError):
        return f"HTTP_{res.status_code}"


def _wire(action: str, details: dict) -> tuple[str, dict]:
    """Our change in the TMS's words: the end of the path, and the body."""
    if action == "reattempt":
        return "reattempt", {"date": details["date"], "slot": details["slot"], "note": "Agreed with the customer in chat"}
    if action == "address":
        body = {"line1": details["address"], "landmark": details.get("landmark") or None, "pincode": details["pincode"]}
        city = CITIES.get(details["pincode"][:2])  # keeps the city in step with a corrected pincode
        return "address", body | ({"city": city} if city else {})
    if action == "prepaid":
        return "payment-mode", {"mode": "prepaid"}
    if action == "return":
        return "rto", {"reason": "Customer confirmed the return in chat"}
    return "opt-out", {}


def shows(shipment: dict, action: str, details: dict) -> bool:
    """Does the TMS already show this change?"""
    if action == "reattempt":
        # The status matters too: after a return the old slot is still listed.
        return shipment["status"] == "REATTEMPT_SCHEDULED" and shipment["next_attempt"] == {k: details[k] for k in ("date", "slot")}
    if action == "address":
        _, body = _wire(action, details)
        return all(shipment["address"].get(k) == v for k, v in body.items())
    if action == "prepaid":
        return shipment["payment_mode"].startswith("PREPAID")
    if action == "return":
        return shipment["status"] == "RTO_CONFIRMED"
    return shipment["opted_out"]


def parcel_of(event: dict) -> dict:
    """A failed-delivery event in our own words. The phone number is left out on purpose: see phone_of()."""
    customer, address, items = event["customer"], event["address"], event.get("items") or [{"name": "Parcel"}]
    return {
        "awb": event["awb"], "ndr_id": event["ndr_id"], "brand": event["brand"],
        "reason": REASONS.get(event["reason_code"], "unreachable"), "remark": event.get("courier_remark") or "",
        "attempt": event.get("attempt_no"), "failed_at": event.get("attempted_at"),
        "name": customer.get("name") or "", "language": customer.get("preferred_language"),
        "item": items[0]["name"] + (f" + {len(items) - 1}" if len(items) > 1 else ""),
        "amount": event.get("cod_amount"), "cash": event.get("payment_mode") == "COD",
        "address": address["line1"], "landmark": address.get("landmark") or "", "city": address.get("city") or "",
        "pincode": address["pincode"],
    }


def phone_of(event: dict) -> str:
    return event["customer"].get("phone") or ""


_clients: dict[str, TMS] = {}
_clients_lock = threading.Lock()


def client(key: str) -> TMS:
    """One client per key, because the TMS counts calls per key."""
    with _clients_lock:
        if key not in _clients:
            _clients[key] = TMS(key)
        return _clients[key]
