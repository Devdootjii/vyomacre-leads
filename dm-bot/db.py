"""db.py — Neon Postgres access for the DM bot.

Same database as vyomacre-leads. Do tables:
  dm_sessions  — ek conversation ka current step + collected data
  dm_messages  — dedupe ke liye har message id

Phone milne par lead `leads` table me jaati hai (wahi jo form se aati hai).
"""

from __future__ import annotations

import json
import os
from contextlib import contextmanager

import psycopg2
import psycopg2.extras

DATABASE_URL = os.environ.get("DATABASE_URL", "")


@contextmanager
def conn():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL set nahi hai")
    c = psycopg2.connect(DATABASE_URL)
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init():
    with conn() as c, c.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS dm_sessions (
              igsid       text PRIMARY KEY,
              step        text NOT NULL DEFAULT 'start',
              data        jsonb NOT NULL DEFAULT '{}'::jsonb,
              created_at  timestamptz NOT NULL DEFAULT now(),
              updated_at  timestamptz NOT NULL DEFAULT now()
            );
            CREATE TABLE IF NOT EXISTS dm_messages (
              mid         text PRIMARY KEY,
              igsid       text NOT NULL,
              direction   text NOT NULL,
              body        text,
              created_at  timestamptz NOT NULL DEFAULT now()
            );
            CREATE INDEX IF NOT EXISTS dm_messages_igsid_idx ON dm_messages (igsid, created_at DESC);
            CREATE TABLE IF NOT EXISTS comment_replies (
              comment_id  text PRIMARY KEY,
              media_id    text,
              action      text,
              created_at  timestamptz NOT NULL DEFAULT now()
            );
            """
        )


def seen(mid: str) -> bool:
    """True agar ye message pehle process ho chuka hai."""
    if not mid:
        return False
    with conn() as c, c.cursor() as cur:
        cur.execute("SELECT 1 FROM dm_messages WHERE mid = %s", (mid,))
        return cur.fetchone() is not None


def log_message(mid: str, igsid: str, direction: str, body: str) -> None:
    with conn() as c, c.cursor() as cur:
        cur.execute(
            "INSERT INTO dm_messages (mid, igsid, direction, body) VALUES (%s, %s, %s, %s)"
            " ON CONFLICT (mid) DO NOTHING",
            (mid or f"{igsid}-{direction}-{body[:24]}", igsid, direction, body[:2000]),
        )


def get_session(igsid: str) -> dict:
    with conn() as c, c.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute("SELECT step, data FROM dm_sessions WHERE igsid = %s", (igsid,))
        row = cur.fetchone()
    if not row:
        return {"step": "start", "data": {}}
    return {"step": row["step"], "data": row["data"] or {}}


def save_session(igsid: str, step: str, data: dict) -> None:
    with conn() as c, c.cursor() as cur:
        cur.execute(
            """
            INSERT INTO dm_sessions (igsid, step, data, updated_at)
            VALUES (%s, %s, %s, now())
            ON CONFLICT (igsid) DO UPDATE
              SET step = EXCLUDED.step, data = EXCLUDED.data, updated_at = now()
            """,
            (igsid, step, json.dumps(data)),
        )


def insert_lead(lead: dict) -> str:
    """`leads` table me row daalo. Phone pehle se ho to update."""
    with conn() as c, c.cursor() as cur:
        cur.execute(
            """
            INSERT INTO leads (name, phone, city, city_zone, asset_type, lead_type,
                               intent, area_bucket, locality, priority, status, notes, source)
            VALUES (%(name)s, %(phone)s, %(city)s, %(city_zone)s, %(asset_type)s, %(lead_type)s,
                    %(intent)s, %(area_bucket)s, %(locality)s, %(priority)s, 'new', %(notes)s, 'instagram_dm')
            ON CONFLICT (phone) DO UPDATE
              SET intent = EXCLUDED.intent,
                  lead_type = EXCLUDED.lead_type,
                  area_bucket = EXCLUDED.area_bucket,
                  city = EXCLUDED.city,
                  city_zone = EXCLUDED.city_zone,
                  priority = EXCLUDED.priority,
                  notes = EXCLUDED.notes,
                  source = 'instagram_dm'
            RETURNING id
            """,
            lead,
        )
        return str(cur.fetchone()[0])


def comment_seen(comment_id: str) -> bool:
    with conn() as c, c.cursor() as cur:
        cur.execute("SELECT 1 FROM comment_replies WHERE comment_id = %s", (comment_id,))
        return cur.fetchone() is not None


def log_comment(comment_id: str, media_id: str, action: str) -> None:
    with conn() as c, c.cursor() as cur:
        cur.execute(
            "INSERT INTO comment_replies (comment_id, media_id, action) VALUES (%s, %s, %s)"
            " ON CONFLICT (comment_id) DO NOTHING",
            (comment_id, media_id, action),
        )


def recent(limit: int = 50) -> list[dict]:
    with conn() as c, c.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(
            """
            SELECT s.igsid, s.step, s.data, s.updated_at
            FROM dm_sessions s ORDER BY s.updated_at DESC LIMIT %s
            """,
            (limit,),
        )
        return [dict(r) for r in cur.fetchall()]
