"""Deliver saved Hello New Home enquiries to the brand's CRM, with replay-safe receipts."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import time
from datetime import timezone

import httpx
from sqlalchemy import String, cast, exists, literal, select, text

from .. import config
from ..db import SessionLocal
from ..models import Lead, Outbox, now

KIND = "growth_hq.lead"
PATH = "/api/integrations/hnh/lead-intake/v1"
BATCH = 10
RETRY_SECONDS = 120
log = logging.getLogger(__name__)


def configured() -> bool:
    return config.GROWTH_HQ_CRM_ORIGIN.startswith("https://") and len(config.GROWTH_HQ_CRM_SECRET) >= 32


def _enqueue() -> None:
    """Find missing receipts from the source table, including rows saved before the connector existed."""
    with SessionLocal.begin() as db:
        if db.get_bind().dialect.name == "postgresql":
            if not db.scalar(text("select pg_try_advisory_xact_lock(721960012)")):
                return
        target = literal("lead:") + cast(Lead.id, String)
        receipt = exists(select(Outbox.id).where(Outbox.kind == KIND, Outbox.target == target))
        leads = db.scalars(select(Lead).where(~receipt).order_by(Lead.id).limit(BATCH)).all()
        for lead in leads:
            db.add(Outbox(kind=KIND, target=f"lead:{lead.id}", payload={
                "type": "hnh.enquiry.created", "id": lead.id, "kind": lead.kind,
                "createdAt": lead.created_at.replace(tzinfo=timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                "name": " ".join(lead.name.split()), "email": lead.email.strip(), "phone": " ".join(lead.phone.split()),
            }))


def _deliver(outbox: Outbox, client: httpx.Client) -> str:
    body = json.dumps(outbox.payload, ensure_ascii=False, separators=(",", ":")).encode()
    stamp = str(int(time.time()))
    signature = hmac.new(config.GROWTH_HQ_CRM_SECRET.encode(), f"{stamp}\nPOST\n{PATH}\n".encode() + body, hashlib.sha256).hexdigest()
    try:
        response = client.post(config.GROWTH_HQ_CRM_ORIGIN + PATH, content=body, headers={
            "Content-Type": "application/json", "X-HNH-Lead-Timestamp": stamp, "X-HNH-Lead-Signature": signature,
        })
        if response.status_code in (400, 409):
            return "review"
        if response.status_code != 200 or len(response.content) > 2048:
            return "failed"
        value = response.json()
        if not isinstance(value, dict) or value.get("id") != outbox.payload["id"]:
            return "failed"
        if value.get("status") == "accepted":
            return "sent"
        if value.get("status") == "needs_review":
            return "review"
        return "failed"
    except (httpx.HTTPError, ValueError):
        return "failed"


def sync_once(client: httpx.Client) -> dict[str, int]:
    counts = {"sent": 0, "failed": 0, "review": 0}
    if not configured():
        return counts
    _enqueue()
    tried: list[int] = []
    for _ in range(BATCH):
        with SessionLocal.begin() as db:
            row = db.scalar(select(Outbox).where(Outbox.kind == KIND, Outbox.state.in_(("pending", "failed")),
                Outbox.id.not_in(tried)).order_by(Outbox.attempts, Outbox.id).limit(1).with_for_update(skip_locked=True))
            if row is None:
                break
            tried.append(row.id)
            state = _deliver(row, client)
            row.attempts += 1
            row.state = state
            row.last_error = {"sent": "", "failed": "CRM unavailable or did not confirm delivery", "review": "CRM needs this enquiry reviewed"}[state]
            if state == "sent":
                row.sent_at = now()
                row.payload = {}
            counts[state] += 1
    return counts


def _run() -> None:
    with httpx.Client(timeout=5, follow_redirects=False, trust_env=False) as client:
        counts = sync_once(client)
    if any(counts.values()):
        log.info("Growth HQ enquiries: sent=%s retrying=%s review=%s", counts["sent"], counts["failed"], counts["review"])


async def polling() -> None:
    while True:
        try:
            await asyncio.to_thread(_run)
        except Exception:
            log.warning("Growth HQ enquiry sync could not complete and will retry")
        await asyncio.sleep(RETRY_SECONDS)
