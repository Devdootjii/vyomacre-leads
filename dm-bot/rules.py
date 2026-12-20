"""rules.py — poora conversation state machine. Rule-based, koi LLM nahi.

Flow:
  start -> type chuno (chhat hai / rooftop chahiye)
  owner: area -> city -> phone -> lead saved
  dev:   city -> company/phone -> lead saved
"""

from __future__ import annotations

import re

LINK = "https://vyomacre-leads.vercel.app"

GREET = (
    "Namaste! VyomAcre se bol rahe hain.\n"
    "Khaali chhat ko lease pe de sakte hain, ya apni company ke liye verified rooftop dhoondh sakte hain."
)

MENU = [
    ("Meri chhat hai", "type_owner"),
    ("Rooftop chahiye", "type_dev"),
    ("Kamai kitni hogi?", "price"),
    ("Baad me baat karein", "later"),
]

AREA_OPTS = [
    ("1,000 se kam", "under_1000"),
    ("1,000 - 3,000", "1000_3000"),
    ("3,000 - 10,000", "3000_10000"),
    ("10,000+", "10000_plus"),
]

CITY_OPTS = [
    ("Lucknow", "Lucknow"),
    ("Other UP", "Other UP"),
    ("Delhi NCR", "Delhi NCR"),
    ("Mumbai", "Mumbai"),
    ("Other", "Other"),
]

AREA_LABEL = {
    "under_1000": "Under 1,000 sq ft",
    "1000_3000": "1,000 - 3,000 sq ft",
    "3000_10000": "3,000 - 10,000 sq ft",
    "10000_plus": "10,000+ sq ft",
}

AREA_RANK = {"under_1000": 0, "1000_3000": 1, "3000_10000": 2, "10000_plus": 3}

# quick-reply payloads seedha action hote hain, unpe keyword match nahi chalega
ACTIONS = {"type_owner", "type_dev", "price", "later", "human"} | set(AREA_LABEL) | {
    "Lucknow", "Other UP", "Delhi NCR", "Mumbai", "Other"}

# ---------------------------------------------------------------- intent
def detect(text: str) -> str | None:
    t = (text or "").lower().strip()
    if not t:
        return None
    if re.search(r"\b(hi|hello|hey|namaste|namaskar|start)\b", t):
        return "greet"
    if re.search(r"(chhat|छत|roof|rooftop|छज्जा|terrace|rent out|kiraye)", t):
        return "type_owner"
    if re.search(r"(solar|company|site|sites|developer|buy|lease chahiye|चाहिए|chahiye|business)", t):
        return "type_dev"
    if re.search(r"(kitna|kitni|price|rate|kamai|paisa|₹|rupee|earning)", t):
        return "price"
    if re.search(r"(human|insan|call|baat karni|agent|help|madad)", t):
        return "human"
    if re.search(r"(later|baad me|baad mein|abhi nahi)", t):
        return "later"
    if re.search(r"(thanks|thank you|dhanyavad|shukriya)", t):
        return "thanks"
    return None


def normalise_phone(raw: str) -> str | None:
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 10 and digits[0] in "6789":
        return digits
    if len(digits) == 12 and digits.startswith("91") and digits[2] in "6789":
        return digits[2:]
    if len(digits) == 11 and digits.startswith("0") and digits[1] in "6789":
        return digits[1:]
    return None


def priority(lead_type: str, city: str, area: str | None) -> str:
    lucknow = city == "Lucknow"
    if lead_type == "developer":
        return "A" if lucknow else "B"
    if not lucknow:
        return "C"
    return "A" if AREA_RANK.get(area or "", 0) >= 2 else "B"


# ---------------------------------------------------------------- replies
PRICE_REPLY = (
    "Chhat ka kiraya roughly ₹2.5 per sq ft per month hota hai, city ke hisaab se.\n"
    "Matlab 1,000 sq ft par mahine ka ~₹2,500, aur saal ka ~₹30,000.\n"
    "Listing, verification aur requests — sab free hai."
)

OWNER_PITCH = (
    "Samajh gaya. VyomAcre pe chhat list karna free hai:\n"
    "1. Chhat list karo (2 minute)\n"
    "2. Google Earth Engine satellite se area verify karta hai\n"
    "3. Solar aur telecom companies lease request bhejti hain\n"
    "4. Accept karo, contact unlock\n\n"
    "Chhat kitni badi hai?"
)

DEV_PITCH = (
    "Developers ke liye map pe sirf verified rooftops aati hain — area satellite se naapa hua, "
    "admin sign-off ke baad.\n"
    "Filters: city, roof type, minimum area. Request ek click me owner ke inbox me jaati hai.\n\n"
    "Aap kis city me dhoondh rahe hain?"
)

HELP_REPLY = (
    "Team se baat karwa dete hain — 10 baje se 7 baje ke beech call aayega.\n"
    "Tab tak form bhar do, wahan detail aa jaayegi: " + LINK
)

LATER_REPLY = "Theek hai. Jab bhi ready ho, yahin message kar dena. Form: " + LINK

THANKS_REPLY = "Shukriya! Koi bhi sawaal ho to yahin likh dena."

FALLBACK = (
    "Samajh nahi paaya. In me se chuno:\n"
    "1 — Meri chhat hai\n"
    "2 — Rooftop chahiye\n"
    "3 — Kamai kitni hogi\n"
    "4 — Baad me baat karein"
)


# ---------------------------------------------------------------- machine
def step(session: dict, text: str, payload: str | None) -> tuple[str, list | None, dict, str]:
    """Returns (reply_text, quick_options_or_None, new_session, event).

    event: 'none' | 'lead_saved' | 'handoff'
    """
    state = session.get("step", "start")
    data = dict(session.get("data") or {})
    key = (payload or "").strip() or (text or "").strip()
    intent = key if key in ACTIONS else detect(key)
    event = "none"

    # koi bhi waqt price poochh sakta hai
    if intent == "price":
        return PRICE_REPLY, MENU, {"step": state, "data": data}, event
    if intent == "human":
        return HELP_REPLY, None, {"step": "human", "data": data}, "handoff"
    if intent == "later":
        return LATER_REPLY, None, {"step": "later", "data": data}, event
    if intent == "thanks":
        return THANKS_REPLY, None, {"step": state, "data": data}, event

    if state in ("start", "menu", "human", "later"):
        if intent == "type_owner":
            data["lead_type"] = "owner"
            return OWNER_PITCH, AREA_OPTS, {"step": "area", "data": data}, event
        if intent == "type_dev":
            data["lead_type"] = "developer"
            return DEV_PITCH, CITY_OPTS, {"step": "dev_city", "data": data}, event
        if intent == "greet" or not intent:
            return GREET, MENU, {"step": "menu", "data": data}, event
        return FALLBACK, MENU, {"step": "menu", "data": data}, event

    if state == "area":
        if key in AREA_LABEL:
            data["area_bucket"] = key
            return "Chhat kis city me hai?", CITY_OPTS, {"step": "city", "data": data}, event
        return "Area chuno:", AREA_OPTS, {"step": "area", "data": data}, event

    if state == "city":
        data["city"] = key
        return (
            "Last cheez — apna phone number likh do, team call karegi.",
            None,
            {"step": "phone", "data": data},
            event,
        )

    if state == "dev_city":
        data["city"] = key
        return (
            "Aapki company ka naam aur phone number likh do.",
            None,
            {"step": "dev_phone", "data": data},
            event,
        )

    if state in ("phone", "dev_phone"):
        phone = normalise_phone(key)
        if not phone:
            return (
                "Ye number theek nahi lag raha. 10 digit ka mobile number likho, jaise 9876543210.",
                None,
                {"step": state, "data": data},
                event,
            )
        data["phone"] = phone
        if state == "dev_phone":
            data["company"] = key.replace(phone, "").strip(" ,-") or None
        lead_type = data.get("lead_type", "owner")
        city = data.get("city", "Other")
        lead = {
            "name": data.get("company") or "Instagram DM lead",
            "phone": phone,
            "city": city,
            "city_zone": "lucknow" if city == "Lucknow" else "outside",
            "asset_type": "rooftop",
            "lead_type": lead_type,
            "intent": "rent_out" if lead_type == "owner" else "need_roof",
            "area_bucket": data.get("area_bucket"),
            "locality": None,
            "priority": priority(lead_type, city, data.get("area_bucket")),
            "notes": f"Instagram DM se. Area: {AREA_LABEL.get(data.get('area_bucket') or '', 'not given')}",
        }
        return (
            "Ho gaya — team 24 ghante me contact karegi.\n"
            "Abhi form bhar do, wahan photos aur map pin bhi lag jaayega: " + LINK,
            None,
            {"step": "done", "data": data},
            ("lead_saved", lead),
        )

    if state == "done":
        if intent == "type_owner" or intent == "type_dev":
            data2 = {"lead_type": "owner" if intent == "type_owner" else "developer"}
            if intent == "type_owner":
                return OWNER_PITCH, AREA_OPTS, {"step": "area", "data": data2}, event
            return DEV_PITCH, CITY_OPTS, {"step": "dev_city", "data": data2}, event
        return (
            "Aapki request already note ho gayi hai. Naya sawaal ho to likho, ya form: " + LINK,
            MENU,
            {"step": "done", "data": data},
            event,
        )

    return FALLBACK, MENU, {"step": "menu", "data": data}, event
