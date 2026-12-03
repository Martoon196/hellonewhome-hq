"""Runtime configuration from environment variables (with safe dev defaults)."""
from __future__ import annotations

import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # hq/
CONTENT_DIR = ROOT / "content"
DATA_DIR = Path(os.environ.get("HNH_DATA_DIR", ROOT / "data"))
UPLOAD_DIR = Path(os.environ.get("HNH_UPLOAD_DIR", ROOT / "uploads"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# A blank or whitespace-only DATABASE_URL means SQLite, the same as an unset one: Render prompts for every
# `sync: false` variable on a Blueprint sync, and an empty submission must not stop the service booting.
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip() or f"sqlite:///{DATA_DIR / 'hq.db'}"
if DATABASE_URL.startswith("postgres://"):            # Render/Heroku style URL
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

SECRET_KEY = os.environ.get("SECRET_KEY") or ""
if not SECRET_KEY:
    # Dev only: a random key per process means sessions reset on restart.
    SECRET_KEY = secrets.token_hex(32)
    DEV_SECRET = True
else:
    DEV_SECRET = False

BASE_URL = os.environ.get("BASE_URL", "https://hellonewhome.co.uk").rstrip("/")
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "admin@hellonewhome.co.uk")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")      # empty => generated and printed at first seed
# FEES_CONFIRMED=1 marks the fee sheet as signed off on every boot (clears the hold notice on the partners' kit)
# without an admin click; leave it unset to manage the flag from Admin -> Settings alone.
FEES_CONFIRMED = os.environ.get("FEES_CONFIRMED", "").strip().lower() in ("1", "true", "yes")
# FEES_COMMERCIAL_CONFIRMED=1 does the same for the commercial fee sheet (services.settings), whose figures stay
# off the public pages until the founder confirms them. Leave it unset until then.
FEES_COMMERCIAL_CONFIRMED = os.environ.get("FEES_COMMERCIAL_CONFIRMED", "").strip().lower() in ("1", "true", "yes")
# Partner API bootstrap: when set, every boot makes sure an api_clients row named "grouphq" with the
# partners:write scope carries the SHA-256 of this value (scripts/api_client.py is the alternative). The
# value itself is never stored, logged or printed. HNH_PARTNER_TOKEN_PROPERTYPREDATOR and
# HNH_PARTNER_TOKEN_KEYPROPERTIES do the same for the two senders of property instructions, each with the
# properties:write scope (see seed.PARTNER_CLIENTS).
PARTNER_TOKEN_GROUPHQ = os.environ.get("HNH_PARTNER_TOKEN_GROUPHQ", "").strip()
PARTNER_TOKEN_PROPERTYPREDATOR = os.environ.get("HNH_PARTNER_TOKEN_PROPERTYPREDATOR", "").strip()
PARTNER_TOKEN_KEYPROPERTIES = os.environ.get("HNH_PARTNER_TOKEN_KEYPROPERTIES", "").strip()
# Ordris (the agency management system): where an instruction goes once a landlord has instructed us, and the
# secret Ordris expects from the client named "hnh". Both unset means the sender is switched off: an
# instruction marked instructed waits in the outbox until they are set (scripts/outbox_retry.py, or the
# Resend button). The token is never stored, logged or printed.
ORDRIS_BASE_URL = os.environ.get("ORDRIS_BASE_URL", "").strip().rstrip("/")
ORDRIS_PARTNER_TOKEN_HNH = os.environ.get("ORDRIS_PARTNER_TOKEN_HNH", "").strip()
# Separate credential for enquiry delivery into the Hello New Home CRM workspace.
GROWTH_HQ_CRM_ORIGIN = os.environ.get("HNH_GROWTH_HQ_CRM_ORIGIN", "").strip().rstrip("/")
GROWTH_HQ_CRM_SECRET = os.environ.get("HNH_GROWTH_HQ_CRM_SECRET", "").strip()
SESSION_COOKIE = "hnh_session"
SESSION_MAX_AGE = int(os.environ.get("SESSION_MAX_AGE", 60 * 60 * 24 * 14))   # 14 days
SECURE_COOKIES = os.environ.get("SECURE_COOKIES", "1" if BASE_URL.startswith("https") else "0") == "1"
MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", 25))

# Optional lead notifications by email (SMTP). Leave blank to disable.
SMTP_HOST = os.environ.get("SMTP_HOST", "")
SMTP_PORT = int(os.environ.get("SMTP_PORT", 587))
SMTP_USER = os.environ.get("SMTP_USER", "")
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
SMTP_FROM = os.environ.get("SMTP_FROM", "lettings@hellonewhome.co.uk")
LEAD_NOTIFY_TO = os.environ.get("LEAD_NOTIFY_TO", "lettings@hellonewhome.co.uk")
