"""app.py — VyomAcre Instagram DM bot (rule-based).

Endpoints:
  GET  /webhook/instagram   Meta ka verification handshake
  POST /webhook/instagram   incoming DM events
  GET  /health              uptime check
  GET  /admin/sessions      recent conversations (x-admin-key)

Env vars:
  VERIFY_TOKEN        Meta webhook me jo verify token daaloge
  IG_PAGE_ID          Facebook Page ka id (jis se Instagram juda hai)
  PAGE_ACCESS_TOKEN   Page access token (instagram_manage_messages ke saath)
  DATABASE_URL        Neon Postgres (wahi vyomacre-leads wala)
  ADMIN_KEY           /admin ke liye (optional)
"""

from __future__ import annotations

import logging
import os

from fastapi import FastAPI, Header, Request
from fastapi.responses import JSONResponse, PlainTextResponse

import comments
import db
import ig
import rules

logging.basicConfig(level=logging.INFO)
app = FastAPI(title="VyomAcre DM bot", version="1.0")

VERIFY_TOKEN = os.environ.get("VERIFY_TOKEN", "")
ADMIN_KEY = os.environ.get("ADMIN_KEY", "")


@app.on_event("startup")
def startup() -> None:
    try:
        db.init()
        logging.info("db ready")
    except Exception:
        logging.exception("db init fail — pehle DATABASE_URL check karo")


@app.get("/health")
def health() -> dict:
    return {"ok": True, "service": "vyomacre-dm"}


@app.get("/webhook/instagram")
def verify(request: Request):
    q = request.query_params
    if q.get("hub.mode") == "subscribe" and q.get("hub.verify_token") == VERIFY_TOKEN:
        logging.info("webhook verified")
        return PlainTextResponse(q.get("hub.challenge", ""))
    logging.warning("verify fail: %s", dict(q))
    return PlainTextResponse("forbidden", status_code=403)


@app.post("/webhook/instagram")
async def webhook(request: Request):
    body = await request.json()
    if body.get("object") not in ("instagram", "page"):
        return {"ok": True, "ignored": True}

    for entry in body.get("entry", []):
        for event in entry.get("messaging", []) or []:
            try:
                handle(event)
            except Exception:
                logging.exception("event handle fail")

        for change in entry.get("changes", []) or []:
            if change.get("field") != "comments":
                continue
            try:
                result = comments.handle(change)
                logging.info("comment handled: %s", result)
            except Exception:
                logging.exception("comment handle fail")
    # Meta ko hamesha 200 chahiye, warna retry karta rehta hai
    return {"ok": True}


@app.get("/admin/sessions")
def admin_sessions(x_admin_key: str = Header(default="")):
    if not ADMIN_KEY or x_admin_key != ADMIN_KEY:
        return JSONResponse({"ok": False, "error": "unauthorised"}, status_code=401)
    return {"ok": True, "sessions": db.recent(50)}


def handle(event: dict) -> None:
    sender = (event.get("sender") or {}).get("id")
    if not sender:
        return

    message = event.get("message") or {}
    if message.get("is_echo"):
        return

    mid = message.get("mid") or ""
    if db.seen(mid):
        logging.info("duplicate mid %s", mid)
        return

    payload = (message.get("quick_reply") or {}).get("payload")
    if not payload and event.get("postback"):
        payload = event["postback"].get("payload")
    text = message.get("text") or ""

    if not text and not payload:
        ig.send_text(sender, "Text ya neeche ke option se reply karo.")
        return

    db.log_message(mid, sender, "in", text or payload or "")
    session = db.get_session(sender)

    reply, options, new_session, event_flag = rules.step(session, text, payload)

    # lead save (phone mil gaya)
    if isinstance(event_flag, tuple) and event_flag[0] == "lead_saved":
        try:
            lead_id = db.insert_lead(event_flag[1])
            logging.info("lead saved %s", lead_id)
        except Exception:
            logging.exception("lead insert fail")
            ig.send_text(sender, "Ek technical dikkat aayi. Form bhar do: " + rules.LINK)
            return
        event_flag = "lead_saved"

    if options:
        ig.send_quick(sender, reply, options)
    else:
        ig.send_text(sender, reply)

    db.log_message(f"{mid}-out", sender, "out", reply[:200])
    db.save_session(sender, new_session["step"], new_session["data"])

    if event_flag == "handoff":
        logging.warning("HANDOFF needed for igsid=%s", sender)
