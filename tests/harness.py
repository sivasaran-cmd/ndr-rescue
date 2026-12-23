"""Wires the real app code to the fake TMS, with no network and no real waiting."""
import httpx
from fastapi.testclient import TestClient

from app import tms


def client_for(fake) -> tms.TMSClient:
    web = TestClient(fake)

    def forward(request):
        res = web.request(request.method, str(request.url.raw_path, "ascii"), content=request.content,
                          headers=dict(request.headers))
        return httpx.Response(res.status_code, content=res.content, headers={"content-type": "application/json"})

    client = tms.TMSClient("k", transport=httpx.MockTransport(forward), sleep=lambda s: None)
    client.limiter.limit = 10 ** 6  # the limiter has its own test
    return client
