# VyomAcre — Instagram DM bot

VyomAcre ke behalf pe Instagram DM ka jawab deta hai, aur lead ko seedha
`vyomacre-leads` wale Postgres me daal deta hai.

Rule-based hai — koi LLM nahi. Isliye free, predictable, aur galat jawab ka risk nahi.

---

## Kya karta hai

```
DM aaya
  -> webhook (ye service)
  -> rule engine: chhat hai / rooftop chahiye / kamai / city
  -> quick replies ke saath jawab
  -> phone milte hi `leads` table me row (source = instagram_dm)
  -> "human" maanga to log me HANDOFF, team ko pata chal jaata hai
```

Conversation ka state `dm_sessions` table me rehta hai, isliye beech me app
band ho jaaye to bhi user ko dobara shuru se nahi bolna padta.

**Priority** wahi logic jo form me hai:

| Lead | Priority |
|---|---|
| Lucknow + 3,000 sq ft+ | A |
| Lucknow + chhoti chhat | B |
| Developer (Lucknow) | A |
| Developer (bahar) | B |
| Lucknow ke bahar | C |

---

## Setup

### 1. Meta app me permissions

App Dashboard → apna app → Instagram product. Ye permissions chahiye:

- `instagram_basic`
- `instagram_manage_messages`
- `pages_manage_metadata` (webhook subscribe ke liye)
- `pages_messaging`

Page access token banao (Graph API Explorer → apna Page → Generate Access Token)
aur use `PAGE_ACCESS_TOKEN` me daalo. `IG_PAGE_ID` wahi Page id hai jo posting me use hua.

### 2. Service deploy karo (Render)

1. Repo push hone ke baad Render pe **New → Blueprint** se `dm-bot/render.yaml` use karo
   (ya manually Web Service banao, root directory `dm-bot`).
2. Env vars bharo: `DATABASE_URL` (wahi Neon), `IG_PAGE_ID`, `PAGE_ACCESS_TOKEN`,
   `VERIFY_TOKEN` (koi lamba random string), `ADMIN_KEY`.
3. Deploy hone ke baad URL milega, jaise `https://vyomacre-dm.onrender.com`.

### 3. Webhook lagao

Meta App Dashboard → **Webhooks → Instagram**:

- Callback URL: `https://vyomacre-dm.onrender.com/webhook/instagram`
- Verify token: wahi jo `VERIFY_TOKEN` me daala
- Subscribe to field: `messages`, `messaging_postbacks`

Phir Page ko app se subscribe karo (Graph API Explorer):

```
POST /{PAGE_ID}/subscribed_apps?subscribed_fields=messages,messaging_postbacks
```

### 4. Test

Apne Instagram se apne Page/IG account ko DM karo — "hi". Menu aana chahiye.
Phir "chhat hai" → area → city → phone. Lead `leads` table me dikhegi.

---

## Dhyan rakhne wali baatein

| Cheez | Detail |
|---|---|
| **24 ghante ka window** | User ke last message ke 24h ke andar hi reply ja sakta hai. Bot sirf inbound pe reply karta hai, isliye window hamesha fresh hota hai. |
| **Cold DM allowed nahi** | Jisne message nahi kiya, usko API se DM nahi bhej sakte. Ye Meta ki policy hai, code ki limitation nahi. |
| **App review** | Apne account pe dev mode me chalta hai. Bahar ke logon ke DM ke liye `instagram_manage_messages` ki advanced access ke liye review maangna padega. |
| **Free plan sleep** | Render ka free plan 15 min idle ke baad sota hai; webhook pe pehla reply 30-50 second late aa sakta hai. Starter plan me ye problem nahi. |
| **Duplicate messages** | Meta retry karta hai. `dm_messages` table me `mid` primary key hai, isliye same message do baar process nahi hota. |

---

## Endpoints

| Method | Path | Kaam |
|---|---|---|
| GET | `/webhook/instagram` | Meta verification |
| POST | `/webhook/instagram` | DM events |
| GET | `/health` | uptime |
| GET | `/admin/sessions` | last 50 conversations (`x-admin-key` header) |

---

## Local test

```bash
cd dm-bot
pip install -r requirements.txt
export VERIFY_TOKEN=test DATABASE_URL=... IG_PAGE_ID=... PAGE_ACCESS_TOKEN=...
uvicorn app:app --reload
```

Webhook ko locally test karne ke liye `curl` se POST bhej sakte ho:

```bash
curl -X POST localhost:8000/webhook/instagram -H 'content-type: application/json' \
  -d '{"object":"instagram","entry":[{"messaging":[{"sender":{"id":"test1"},"message":{"mid":"m1","text":"hi"}}]}]}'
```

---

## Comment automation

VyomAcre wali reels pe comment aane par link automatically chala jaata hai.
AI-news wali reels pe kuch nahi jaata — filter caption pe hai.

```
comment aaya
  -> webhook (field: comments)
  -> media ka caption fetch karo
  -> caption me "vyomacre" hai? haan to aage, warna skip
  -> 1) public reply (comment ke neeche link)
     2) private reply (commenter ko DM me link)
  -> comment_replies table me log (ek comment pe ek hi baar)
```

**Chahiye:** permission `instagram_manage_comments`, aur webhook me field
`comments` subscribe karo (Page subscribe karte waqt `messages,messaging_postbacks,comments`).

Reply ka text badalna ho to `comments.py` me `PUBLIC_REPLY` / `PRIVATE_REPLY` edit karo.
