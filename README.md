# VIRALMIND AI — AI Social Media Growth Studio (v3)

ANALYZE · DISCOVER · CREATE · OPTIMIZE · PUBLISH

A self-hosted web app that acts like a personal social-media agency: it pulls your
YouTube / Instagram / Facebook analytics, studies what works (evidence vs hypothesis),
watches trends, picks a topic, **renders a real MP4 reel with ffmpeg**, inspects it,
and asks for your approval before anything is published.

> **Nothing is ever published without your explicit approval** — an approval is bound
> to the exact video bytes + caption + hashtags + platform list. Change anything and
> the old approval is void. Voice commands can never approve.

---

## v3 — premium redesign + new modules

**Upgrade in place** (no Next.js rewrite): the app is FastAPI + SQLite + vanilla JS with no
build step. Rewriting to Next.js/TS/Tailwind/shadcn would throw away working auth, ffmpeg
rendering, approval and publishing — so the stack stayed and the UI/UX + modules were rebuilt.

New in v3:
- **Premium UI**: palette (#080B14 / #111827 / #151C2C / #8B5CF6 / #22D3EE / #EC4899),
  glass sidebar with collapse, topbar search + notifications + theme toggle (dark/light),
  onboarding wizard (5 steps, skippable), skeletons, empty states, canvas charts.
- **12 sections**: Overview · AI Assistant · Connected Accounts · Content DNA · Trends · Ideas ·
  Video Studio · Voice Studio · Analytics · Content Calendar · Reports · Settings.
- **Content DNA** (`backend/engines/dna.py`): structured profile (niche, brand voice, hook style,
  visual identity, editing, captions, voice, successful/underperforming patterns, experiments,
  confidence + evidence) — editable, rebuildable, LLM optional.
- **Video Studio** (`/api/studio/*`): editable scenes (text / on-screen / duration), 15/30/45/60s
  resize, regenerate hook or a scene, background **RenderJob** with progress % and stage name
  (Analyzing your style → Writing your script → Preparing visuals → Synchronizing captions →
  Editing scenes → Rendering your video → Running final quality checks).
- **Chat history** persisted (`/api/chat`), **analytics overview** with platform comparison and
  follower series, **content calendar**, **CSV report export**, trend filters + "turn into idea".
- Profile fields: language, niche, brand name, default duration, caption style, voice preference,
  theme, onboarding flag. Lightweight SQLite column migration runs on startup.

Not built in v3 (honest): reference-video upload/analysis, streaming token-by-token AI replies,
Postgres/Supabase, and real publishing still needs your OAuth credentials.

## v2 — chat-first UI

Open the app and you land on a ChatGPT/Gemini-style chat. Type or speak (🎙) and the
assistant does the work: "aaj ek viral reel banao" → it picks an idea, renders the
reel, and drops the video card in the chat with **Approve & Publish** (plus
Regenerate / Reject). Caption edit karne par approval apne aap reset ho jaata hai.
Sidebar me Reels, Accounts, Trends, Analytics, Settings hain. Phone par sidebar
☰ menu se khulta hai. First screen par **Demo dekho** button (DEMO_MODE=true hone par).

Reel render now takes ~13 s for a 24 s reel (single-pass ffmpeg, 24 fps, ultrafast).

## Quick start — ek click (recommended)

**Windows:** folder me `START_HERE.bat` par double-click karo.
**Mac:** `START_HERE.command` par double-click karo.
**Linux:** `./start.sh` chalao.
Ye requirements install karta hai, server chalata hai aur browser me `http://localhost:8000` khud khol deta hai.
Agar Python nahi hai to `START_HERE.bat` khud python.org khol dega — wahan se install karke "Add Python to PATH" tick karo, phir dobara double-click.

> **Zaroori:** `frontend/index.html` ko seedha double-click (file://) mat karo — tab CSS/JS load nahi hote
> aur page plain dikhta hai. Hamesha server se kholo: `http://localhost:8000`.

## Quick start (manual, no keys needed)

```bash
pip install -r requirements.txt
# ffmpeg must be installed (apt: ffmpeg  /  brew: ffmpeg)
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --workers 1
```

Open http://localhost:8000 → create an account.

Without any API keys the app still runs end-to-end: it uses **template ideas**, renders
reels as **title-card videos with burned-in captions**, uses the **browser's own
voice (Web Speech API)**, and shows "not configured" where a key is missing. Nothing
is faked.

To explore the UI with sample data: set `DEMO_MODE=true` in `.env`, restart, then
Settings → **Seed demo data**. Demo rows are marked `DEMO` everywhere and are never
mixed with real analytics.

### Try the pipeline immediately

Settings → **Run daily workflow now** (or `POST /api/workflow/run-now`). It will:
fetch trends → sync accounts → analyse videos → generate ideas → pick the best →
render a reel → quality-check it → create an approval request → notify you.

---

## What is real today vs what needs your keys

| Module | Works with no keys? | Needs | Notes |
|---|---|---|---|
| Auth, dashboard, approval flow | ✅ | — | Email + password, signed session cookie |
| Reel rendering (ffmpeg) | ✅ | ffmpeg + Pillow | Real 1080×1920 H.264 MP4, captions, Ken-Burns zoom, TTS if available |
| Quality Inspector | ✅ | ffmpeg | Duration, aspect, audio level, black frames, captions, music licence |
| 7:00 AM scheduler | ✅ | — | APScheduler, timezone `Asia/Kolkata` |
| Viral analysis | ✅ numbers / ⚠️ text | LLM (optional) | Scores are computed from real metrics; qualitative "why" uses LLM if set, else labelled heuristics |
| Content strategy | ✅ template / ⭐ LLM | LLM | Template ideas are labelled `generated_by: template` |
| Trends | ⚠️ partial | `YOUTUBE_API_KEY` | Google Trends RSS works keyless; YouTube most-popular needs a key |
| Analytics sync | ❌ | OAuth apps | YouTube Data + Analytics API, Meta Graph API |
| Publishing | ❌ | OAuth apps + public URL | YouTube upload is direct; IG/FB need `APP_BASE_URL` to be a public https URL |
| Voice (TTS/STT) | ✅ browser | Sarvam/ElevenLabs (optional) | Browser speechSynthesis / Web Speech API always works |
| Image generation | ❌ | `IMAGE_*` | Without it, scenes use designed title cards |

### Estimated running costs (you add these only when you need them)

| Service | Purpose | Rough cost |
|---|---|---|
| LLM (OpenAI-compatible or Anthropic) | Ideas, scripts, viral reports | ~$1–10 / month at a few reels a day |
| Sarvam AI TTS (Bulbul) | Hindi/English voiceover | pay-per-character, low for short reels |
| ElevenLabs (alternative TTS) | Voiceover | free tier limited, paid from ~$5/mo |
| OpenAI images (optional) | Scene visuals | per-image, optional |
| YouTube Data API | Analytics + upload | free quota (10k units/day) |
| Meta Graph API | IG/FB analytics + publish | free |
| Hosting (Render/Railway/VPS) | Always-on for 7AM job | free tier sleeps; paid ~$5–7/mo |
| Storage | Reels + DB | a few GB |

---

## Configuration

Copy `.env.example` → `.env` and fill what you use. Every key is optional.

Key groups: `LLM_*` (provider/api key/model/base url), `TTS_*`, `STT_*`,
`GOOGLE_*` + `YOUTUBE_API_KEY`, `META_APP_ID/SECRET`, `IMAGE_*`, `NOTIFY_WEBHOOK_URL`,
`APP_BASE_URL` (must be a public https URL for IG/FB publishing), `TIMEZONE`.

**OAuth setup (short version)**
- Google Cloud → enable *YouTube Data API v3* + *YouTube Analytics API* → OAuth client
  (Web) with redirect `…/api/accounts/oauth/google/callback` → put id/secret in `.env`.
- Meta for Developers → app with Instagram Graph + Pages → OAuth redirect
  `…/api/accounts/oauth/meta/callback` → put app id/secret in `.env`.
  Your Instagram must be a **Business/Creator** account linked to a Facebook Page.

---

## Architecture

```
backend/
  main.py            FastAPI app, static media + SPA, lifespan (scheduler)
  config.py          env-driven settings + capability report
  db.py              SQLAlchemy models (users, accounts, videos, snapshots,
                     viral reports, trends, ideas, reels, approvals, publish jobs,
                     job runs, notifications, viral DNA, settings)
  security.py        PBKDF2 hashing, signed session + OAuth state cookies
  scheduler.py       APScheduler: 07:00 Asia/Kolkata daily + per-minute tick
  demo.py            DEMO_MODE sample seeding (clearly labelled)
  providers/
    llm.py           OpenAI-compatible / Anthropic / none
    tts.py           Sarvam Bulbul TTS + Saaras STT / ElevenLabs / none
    social.py        YouTube, Instagram, Facebook connectors (real HTTP)
    trends.py        YouTube most-popular + Google Trends RSS
    music.py         licensed-catalog music selection + in-app audio guidance
    imagegen.py      optional scene image generation
  engines/
    analytics.py     account sync + metric snapshots + summaries
    viral.py         scoring + evidence vs hypotheses report
    strategy.py      idea generation, scoring, selection
    hooks.py         Hook Lab
    video.py         ffmpeg reel studio (cards, zoom, captions, audio, thumbnail)
    quality.py       Quality Inspector
    publish.py       approval binding (content hash) + per-platform publishing
    learning.py      Viral DNA + prediction-vs-actual
    reports.py       weekly / monthly reports
    daily.py         the 7:00 AM orchestration
    voice.py         command → intent → action (publish is blocked)
    notify.py        in-app notifications + optional webhook
  routers/           auth, accounts (OAuth), content, workflow, voice
frontend/            responsive single-page dashboard (vanilla JS, no build step)
tests/               test_api.py (27 endpoint checks) + test_pipeline.py (real render)
```

### Data flow of the daily job

```
07:00 IST
  trends ──► sync accounts ──► viral analysis ──► strategy (ideas → pick best)
     ──► render reel (ffmpeg) ──► Quality Inspector ──► approval request
     ──► notification "Your reel is ready. Should I publish it?"
                 │
        you approve in the dashboard (hash-bound)
                 │
     publish per platform (YouTube direct upload; IG/FB via public URL)
```

If rendering fails, the reel is **never** marked ready: you get an error notification,
the job is recorded as failed, and the workflow retries once.

---

## Security model

- **Approval binding**: `content_hash = sha256(video bytes + caption + hashtags + title + platforms)`.
  The approve endpoint rejects a stale hash (`400`). Editing resets the approval.
- **Voice cannot approve**: the `publish` intent always returns a refusal.
- **Scheduled publish** re-checks the hash at fire time; if content changed it is skipped.
- Tokens are stored in the DB — for production put the DB on an encrypted volume or add
  at-rest encryption (Fernet) in `Account.access_token`.
- Passwords: PBKDF2-SHA256 (200k iterations). Sessions: signed, httponly cookie.

---

## API cheat-sheet

```
POST /api/auth/register|login|logout          GET /api/auth/me
GET  /api/accounts                            GET /api/accounts/oauth/{google|meta}/start
POST /api/accounts/{id}/sync                  DELETE /api/accounts/{id}
GET  /api/state                               GET /api/capabilities
POST /api/workflow/run-now                    GET /api/workflow/runs
POST /api/trends/refresh                      GET /api/trends
POST /api/ideas/generate                      GET /api/ideas    POST /api/ideas/choose
POST /api/hooks/generate
POST /api/reels/build                         GET /api/reels     GET /api/reels/{id}
POST /api/reels/{id}/rebuild|edit|approve|reject|schedule|variant
GET  /api/videos                              POST /api/viral/analyze/{video_id}
GET  /api/viral/reports                       GET /api/viral/dna
GET  /api/reports/weekly|monthly
POST /api/voice/command                       POST /api/voice/tts   POST /api/voice/stt
POST /api/demo/seed                           GET  /api/scheduler/status
```

---

## Deploy notes

- **Run one worker** (`--workers 1`) so the in-process 7AM scheduler fires once.
  For multi-instance hosting set `DISABLE_SCHEDULER=1` and call
  `POST /api/workflow/run-now` from an external cron at 07:00 Asia/Kolkata.
- `APP_BASE_URL` must be your public https URL for Instagram/Facebook publishing
  (they fetch the video by URL from `/media/reels/reel_<id>.mp4`).
- `Dockerfile` and `render.yaml` are included (Render blueprint with a persistent disk).
- Music: put licensed files in `media/music/` and describe them in
  `media/music/catalog.json` (see `catalog.example.json`). Otherwise the engine
  recommends a mood and tells you to add the audio from the platform's licensed library.

---

## Tests

```bash
python -m compileall -q backend
python tests/test_api.py        # 27 endpoint checks (auth, state, ideas, approval, voice…)
python tests/test_pipeline.py   # real ffmpeg render + quality check (~30 s)
```

---

## Honest limitations

- Instagram/Facebook publishing needs a **publicly reachable video URL** and a
  Business/Creator IG account linked to a Page.
- YouTube's *retention graph* is not exposed by the API, so the "hook hold / biggest
  drop" evidence only appears when the platform reports a retention curve; otherwise
  the report says so and uses completion-rate.
- A fully autonomous free setup is not realistic: video generation, TTS and hosting
  have costs and platform limits. Start with the free path (template ideas + title-card
  reels + browser voice), add paid AI only where it improves output.
- No guaranteed virality is promised — the system optimises for retention, engagement
  and consistency, and reports what actually happened.


## Deploy on Railway (free plan, more disk than Render)

Railway's Free plan gives $5 of usage a month, 0.5 GB RAM / 1 vCPU, one 0.5 GB volume
and a `*.up.railway.app` URL — no card needed.

1. railway.app → login with GitHub → **New Project** → **Deploy from GitHub repo** → pick `viralminds-ai`
2. Railway reads the `Dockerfile` automatically (ffmpeg + fonts included).
3. **Settings → Volumes** → add a volume, mount path `/data`.
4. **Variables** → add:
   - `SECRET_KEY` = any long random string
   - `TIMEZONE` = `Asia/Kolkata`
   - `DEMO_MODE` = `true`
   - `DATABASE_URL` = `sqlite:////data/viralmind.db`
   - `VIRALMIND_MEDIA_DIR` = `/data/media`
5. **Settings → Networking → Generate Domain** → your public URL.
6. Open the URL → **Create account** (anyone can sign up; every user gets their own workspace).

Old reel videos are auto-cleaned (last 12 kept) so storage doesn't fill up.


## Free plan par kya-kya chalta hai

- App, signup/login, Content DNA, ideas, Video Studio (ffmpeg render), chat, trends, reports — sab chalta hai.
- Video render single-thread (`-threads 1`) hai taaki 512 MB RAM me fit ho jaye.
- Purani reels ki files auto-delete hoti hain (last 8 reels rehti hain) — disk nahi bharta.
- Free instance idle par so jata hai, isliye 07:00 ka auto-run miss ho sakta hai. Iske liye:
  - Render/Railway → Environment me `CRON_TOKEN` = koi lamba random text daalo.
  - cron-job.org (free) par ek daily job banao: `POST https://<your-url>/api/cron/daily?token=<CRON_TOKEN>` at 07:00 Asia/Kolkata.
  - Ye call sleeping instance ko jagati hai aur daily workflow chala deti hai.
