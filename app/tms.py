"""TMS client: rate limit, retries with backoff, pagination, and safe writes."""
import random
import threading
import time
from collections import deque
from urllib.parse import quote

import httpx

from . import config, tms_contract as contract

LIMIT, WINDOW = 28, 60.0  # the TMS allows 30 a minute; stay a little under
ATTEMPTS = 5


class TMSRejected(Exception):
    """The TMS understood the request and said no (4xx). Retrying cannot help."""


class TMSUnavailable(Exception):
    """Still failing after every retry. The write may or may not have happened."""


class RateLimiter:
    """Sliding window: at most LIMIT calls in any WINDOW seconds."""

    def __init__(self, limit=LIMIT, window=WINDOW, clock=time.monotonic, sleep=time.sleep):
        self.limit, self.window, self.clock, self.sleep = limit, window, clock, sleep
        self.calls, self.lock = deque(), threading.Lock()

    def wait(self) -> None:
        with self.lock:
            while True:
                now = self.clock()
                while self.calls and now - self.calls[0] >= self.window:
                    self.calls.popleft()
                if len(self.calls) < self.limit:
                    self.calls.append(now)
                    return
                self.sleep(self.window - (now - self.calls[0]))


class TMSClient:
    def __init__(self, api_key: str, transport=None, sleep=time.sleep):
        self.sleep = sleep
        self.limiter = RateLimiter(sleep=sleep)
        self.pincodes: dict[str, bool] = {}
        self.http = httpx.Client(
            base_url=config.env("TMS_BASE_URL", "http://localhost:9000"),
            headers={contract.AUTH_HEADER: api_key}, timeout=8.0, transport=transport)

    def _once(self, method: str, path: str, **kw) -> httpx.Response | None:
        """One call. Returns None when the outcome is unknown or worth retrying."""
        self.limiter.wait()
        try:
            res = self.http.request(method, path, **kw)
        except httpx.TransportError:
            return None
        if res.status_code == 429:
            try:
                self.sleep(min(float(res.headers.get("Retry-After", 2)), 30))
            except ValueError:
                self.sleep(2)
            return None
        if res.status_code >= 500:
            return None
        if res.status_code >= 400:
            raise TMSRejected(f"HTTP {res.status_code}")
        return res

    def _backoff(self, attempt: int) -> None:
        self.sleep(min(0.4 * 2 ** attempt, 5) * random.uniform(0.5, 1))

    def get(self, path: str, **params) -> dict:
        for attempt in range(ATTEMPTS):
            res = self._once("GET", path, params=params)
            if res is not None:
                return res.json()
            self._backoff(attempt)
        raise TMSUnavailable(path)

    def shipment(self, awb: str) -> dict:
        return self.get(contract.shipment_path(quote(awb, safe="")))

    def ndr_events(self):
        """Yield every NDR event, following pages until there are none left."""
        cursor = None
        while True:
            body = self.get(contract.NDR_LIST, **({"cursor": cursor} if cursor else {}))
            yield from body["items"]
            cursor = contract.next_page(body)
            if not cursor:
                return

    def serviceable(self, pincode: str) -> bool:
        """Do we deliver there? Answers are remembered, to spare the rate limit."""
        if pincode not in self.pincodes:
            try:
                self.pincodes[pincode] = contract.is_serviceable(self.get(contract.pincode_path(pincode)))
            except TMSRejected:
                self.pincodes[pincode] = False
            except TMSUnavailable:
                return True  # don't block the customer; the TMS checks again when we write
        return self.pincodes[pincode]

    def write(self, awb: str, action: str, payload: dict, key: str, maybe_sent: bool = False) -> str:
        """Apply a write at most once. Returns how we know that it is in place.

        A 500 or a timeout does not mean the write failed: the TMS sometimes commits it and
        loses the response. So after any unclear answer, read the shipment back, and send
        again only when the change is not there. The same key goes with every try.
        Pass maybe_sent=True when an earlier run may have sent it, to check before sending.
        """
        if maybe_sent and contract.already_applied(action, payload, self.shipment(awb)):
            return "verified before resending"
        path = contract.WRITE_PATHS[action].format(awb=quote(awb, safe=""))
        for attempt in range(ATTEMPTS):
            if self._once("POST", path, json=contract.to_wire(action, payload), headers={"Idempotency-Key": key}) is not None:
                return "accepted"
            self._backoff(attempt)
            if contract.already_applied(action, payload, self.shipment(awb)):
                return "verified after a lost response"
        raise TMSUnavailable(path)


_clients: dict[str, TMSClient] = {}
_clients_lock = threading.Lock()


def client_for(api_key: str) -> TMSClient:
    """One client per key, because the rate limit is counted per key."""
    with _clients_lock:
        if api_key not in _clients:
            _clients[api_key] = TMSClient(api_key)
        return _clients[api_key]
