"""The TMS wire format, all in one place.

Known from the pilot pack: the shape of an NDR event, 50 events a page, 30 requests a minute per key,
the Idempotency-Key header, and that pincode and opt-out endpoints exist.
ASSUMED, because the sandbox and its docs were offline: every path, the auth header, the write
field names, and how a shipment shows a finished write. Check these against the docs first.
"""
AUTH_HEADER = "X-API-Key"
NDR_LIST = "/v1/ndr-events"

WRITE_PATHS = {
    "address": "/v1/shipments/{awb}/address",
    "prepaid": "/v1/shipments/{awb}/payment-mode",
    "reattempt": "/v1/shipments/{awb}/reattempt",
    "rto": "/v1/shipments/{awb}/rto",
    "opt_out": "/v1/shipments/{awb}/opt-out",
}


def shipment_path(awb: str) -> str:
    return f"/v1/shipments/{awb}"


def pincode_path(pincode: str) -> str:
    return f"/v1/pincodes/{pincode}"


def is_serviceable(body: dict) -> bool:
    return bool(body.get("serviceable"))


def next_page(body: dict) -> str | None:
    return body.get("next_cursor")


def to_wire(action: str, payload: dict) -> dict:
    """Our payload in the TMS's field names."""
    if action == "address":
        return {"line1": payload["address"], "landmark": payload.get("landmark"), "pincode": payload["pincode"]}
    return payload


def already_applied(action: str, payload: dict, shipment: dict) -> bool:
    """Does the shipment, as the TMS reports it, already show this write?"""
    if action == "reattempt":
        return (shipment.get("reattempt") or {}) == payload
    if action == "rto":
        return shipment.get("status") == "RTO_CONFIRMED"
    if action == "opt_out":
        return shipment.get("opted_out") is True
    if action == "address":
        address = shipment.get("address") or {}
        return all(address.get(k) == v for k, v in to_wire(action, payload).items())
    return shipment.get("payment_mode") == payload["payment_mode"]


def reason_of(event: dict) -> str:
    """Map the TMS reason to one of our conversation flows."""
    code = event.get("reason_code", "")
    if code == "CUSTOMER_REFUSED":
        return "not_ordered" if "not ordered" in event.get("courier_remark", "").lower() else "refused"
    return {"ADDRESS_ISSUE": "address", "FUTURE_DELIVERY_REQUESTED": "future", "COD_NOT_READY": "cod"}.get(code, "unreachable")


def phone_of(event: dict) -> str:
    return (event.get("customer") or {}).get("phone") or ""


def name_of(event: dict) -> str:
    return (event.get("customer") or {}).get("name") or ""


def order_of(event: dict) -> str:
    """The parcel in words, such as "AWB123 (Kurta, ₹749)"."""
    items = event.get("items") or []
    parts = [items[0].get("name", "") + (f" +{len(items) - 1}" if len(items) > 1 else "")] if items else []
    if event.get("payment_mode") == "COD" and event.get("cod_amount"):
        parts.append(f"₹{event['cod_amount']}")
    details = ", ".join(p for p in parts if p)
    return f"{event['awb']} ({details})" if details else event["awb"]


def language_of(event: dict) -> str:
    return (event.get("customer") or {}).get("preferred_language") or "en"
