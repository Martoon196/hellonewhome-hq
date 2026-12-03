import hashlib
import hmac
import json

import httpx
from sqlalchemy import select

from app import config
from app.models import Lead, Outbox
from app.services import growth_hq_sync


def test_website_enquiry_reuses_saved_payload_after_retry_and_is_only_delivered_once(client, db, monkeypatch):
    secret = "a" * 40
    monkeypatch.setattr(config, "GROWTH_HQ_CRM_ORIGIN", "https://crm.example.test")
    monkeypatch.setattr(config, "GROWTH_HQ_CRM_SECRET", secret)
    monkeypatch.setattr(growth_hq_sync, "BATCH", 1000)
    lead = Lead(kind="rent_review", name="Example Enquirer", email="example@example.test", phone="07700 900123")
    db.add(lead)
    db.commit()
    lead_id = lead.id
    requests = []

    def reply(req):
        assert req.url.path == growth_hq_sync.PATH
        stamp = req.headers["x-hnh-lead-timestamp"]
        expected = hmac.new(secret.encode(), f"{stamp}\nPOST\n{growth_hq_sync.PATH}\n".encode() + req.content, hashlib.sha256)
        assert hmac.compare_digest(req.headers["x-hnh-lead-signature"], expected.hexdigest())
        body = json.loads(req.content)
        if body["id"] == lead_id:
            requests.append(body)
            if len(requests) == 1:
                return httpx.Response(503)
        return httpx.Response(200, json={"id": body["id"], "status": "accepted"})

    with httpx.Client(transport=httpx.MockTransport(reply)) as receiver:
        assert growth_hq_sync.sync_once(receiver)["failed"] == 1
        assert growth_hq_sync.sync_once(receiver)["failed"] == 0
        assert growth_hq_sync.sync_once(receiver)["sent"] == 0

    assert len(requests) == 2 and requests[0] == requests[1]
    assert requests[0]["email"] == "example@example.test"
    assert lead.status == "new"
    receipt = db.scalar(select(Outbox).where(Outbox.kind == growth_hq_sync.KIND, Outbox.target == f"lead:{lead_id}"))
    assert receipt.state == "sent" and receipt.attempts == 2 and receipt.payload == {}
