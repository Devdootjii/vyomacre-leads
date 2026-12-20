"""ig.py — Instagram DM bhejna (Graph API).

Instagram professional account jo Facebook Page se linked hai, uske liye
Page access token se /{PAGE_ID}/messages pe POST karte hain.
"""

from __future__ import annotations

import os

import requests

GRAPH = "https://graph.facebook.com/v21.0"
PAGE_ID = os.environ.get("IG_PAGE_ID", "")
TOKEN = os.environ.get("PAGE_ACCESS_TOKEN", "")
TIMEOUT = 20


def _post(payload: dict) -> bool:
    if not PAGE_ID or not TOKEN:
        raise RuntimeError("IG_PAGE_ID / PAGE_ACCESS_TOKEN set nahi hai")
    r = requests.post(
        f"{GRAPH}/{PAGE_ID}/messages",
        params={"access_token": TOKEN},
        json=payload,
        timeout=TIMEOUT,
    )
    if r.status_code >= 400:
        print(f"[ig] send fail {r.status_code}: {r.text[:300]}", flush=True)
        return False
    return True


def send_text(igsid: str, text: str) -> bool:
    return _post({
        "recipient": {"id": igsid},
        "messaging_type": "RESPONSE",
        "message": {"text": text[:1900]},
    })


def send_quick(igsid: str, text: str, options: list[tuple[str, str]]) -> bool:
    """options = [(label, payload), ...] — max 13."""
    quick = [
        {"content_type": "text", "title": label[:20], "payload": payload}
        for label, payload in options[:13]
    ]
    return _post({
        "recipient": {"id": igsid},
        "messaging_type": "RESPONSE",
        "message": {"text": text[:1900], "quick_replies": quick},
    })


def mark_seen(igsid: str) -> None:
    _post({"recipient": {"id": igsid}, "sender_action": "mark_seen"})
