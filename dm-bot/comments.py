"""comments.py — Instagram comments pe auto-reply.

Sirf un reels pe reply karta hai jinke caption me 'vyomacre' likha ho.
AI-news wali reels pe kuch nahi bhejta.

Do cheezein karta hai (Meta ka rule: ek comment pe ek baar):
  1. public reply — comment ke neeche link
  2. private reply — commenter ko DM me link (7 din ke andar, ek hi baar)
"""

from __future__ import annotations

import os

import requests

import db

GRAPH = "https://graph.facebook.com/v21.0"
IG_USER_ID = os.environ.get("IG_USER_ID", "")
TOKEN = os.environ.get("PAGE_ACCESS_TOKEN", "")

LINK = "https://vyomacre-leads.vercel.app"

PUBLIC_REPLY = (
    "Chhat list karna free hai — form: " + LINK + "\n"
    "Satellite area verify karta hai, solar companies khud request bhejti hain."
)

PRIVATE_REPLY = (
    "VyomAcre pe chhat list karne ka link: " + LINK + "\n\n"
    "2 minute ka form hai — chhat, area aur pin. Uske baad team contact karti hai."
)

MATCH = "vyomacre"


def _get(path: str, **params) -> dict:
    params["access_token"] = TOKEN
    r = requests.get(f"{GRAPH}/{path}", params=params, timeout=20)
    if r.status_code >= 400:
        print(f"[comments] GET {path} fail {r.status_code}: {r.text[:200]}", flush=True)
        return {}
    return r.json()


def media_caption(media_id: str) -> str:
    data = _get(media_id, fields="caption")
    return (data.get("caption") or "").lower()


def is_vyomacre(media_id: str) -> bool:
    """Caption me 'vyomacre' ho to hi reply — AI news wali reels skip."""
    caption = media_caption(media_id)
    return MATCH in caption


def reply_public(comment_id: str, text: str = PUBLIC_REPLY) -> bool:
    r = requests.post(
        f"{GRAPH}/{comment_id}/replies",
        params={"access_token": TOKEN},
        data={"message": text[:2200]},
        timeout=20,
    )
    if r.status_code >= 400:
        print(f"[comments] public reply fail {r.status_code}: {r.text[:200]}", flush=True)
        return False
    return True


def reply_private(comment_id: str, text: str = PRIVATE_REPLY) -> bool:
    """Commenter ko DM — Instagram me ek comment pe ek hi private reply allowed."""
    r = requests.post(
        f"{GRAPH}/{IG_USER_ID}/messages",
        params={"access_token": TOKEN},
        json={
            "recipient": {"comment_id": comment_id},
            "message": {"text": text[:1900]},
        },
        timeout=20,
    )
    if r.status_code >= 400:
        print(f"[comments] private reply fail {r.status_code}: {r.text[:200]}", flush=True)
        return False
    return True


def handle(change: dict) -> str:
    """Ek comment event process karo. Return: kya hua (logging ke liye)."""
    value = change.get("value") or {}
    comment_id = value.get("id")
    media_id = (value.get("media") or {}).get("id")
    text = (value.get("text") or "").lower()

    if not comment_id or not media_id:
        return "skip:no_ids"

    if db.comment_seen(comment_id):
        return "skip:dup"

    # apne hi comments ignore
    if value.get("from", {}).get("id") == IG_USER_ID:
        return "skip:own"

    # spam / gaali wale short comments ignore (optional)
    if text.strip() in ("", ".", "..."):
        return "skip:empty"

    if not is_vyomacre(media_id):
        return "skip:not_vyomacre"

    ok_public = reply_public(comment_id)
    ok_private = reply_private(comment_id)
    db.log_comment(comment_id, media_id, f"public={ok_public} private={ok_private}")
    return f"replied public={ok_public} private={ok_private}"
