# Architecture and structure

Living document. Updated after every build step. Items not built yet are marked **Planned**.

---

## 1. Architecture diagram

```mermaid
flowchart TB
    User[User browser / phone]
    Proxy[nginx :8000]

    subgraph dash [dashboard Compose stack]
      UI[Static UI + login]
      API[FastAPI api]
      Worker[Job worker]
      RS[Remote Screen pages]
      DB[(Postgres)]
      Redis[(Redis queue)]
      Browser[Selenium Chrome + noVNC]
    end

    Ollama[Ollama optional profile]
    Searx[SearXNG optional profile]

    User --> Proxy
    Proxy --> API
    Proxy -->|/novnc| Browser
    API --> UI
    API --> DB
    API --> Redis
    Worker --> Redis
    Worker --> DB
    Worker -->|WebDriver :4444| Browser
    User --> RS
    RS --> Browser
    API -.-> Ollama
    API -.-> Searx
```

---

## 2. Folder structure

```text
dashboard/
  README.md
  architecture_structure.md
  ways.md
  .env.example / .env
  docker-compose.yml
  Dockerfile                 # api + worker image
  requirements.txt
  nginx/nginx.conf           # public entry + noVNC proxy
  browser/                   # optional custom image notes (Compose uses selenium/standalone-chrome)
  backend/app/               # FastAPI app
    main.py                  # routes + static pages
    config.py                # settings from .env
    auth.py                  # cookie sessions
    db.py / models.py        # Postgres models
    ssrf.py                  # block private URLs
    redis_client.py          # queue + action wait
    routers/                 # auth, jobs, actions
    services/jobs.py         # job + action helpers
  worker/worker.py           # background jobs + demo OTP + Site Finder dispatch
  worker/site_finder.py      # Agent 1 research pipeline
  backend/app/services/
    url_extract.py           # parse .md/.csv/.xlsx URLs
    site_research.py         # classify / free / automation
    cloudflare_check.py      # CF headers, cookies, NS, challenge
    reports.py               # markdown report builders
  frontend/                  # login, dashboard, remote UI, Agent 1 page
  demo/otp.html              # fake OTP page for STEP 2 test
  reuse/                     # cleaned copies from sibling folders
  data/                      # uploads / jobs / evidence / samples
```


---

## 3. Detailed logic

### Dashboard + login (Done)

1. User opens `/` → redirect to `/login` if no session cookie.
2. `POST /api/auth/login` checks `.env` user/password, sets signed httpOnly cookie.
3. All job/action APIs require that cookie.

### Job system (Done)

1. `POST /api/jobs` creates a Postgres row (`idempotency_key` prevents duplicates) and LPUSHes the id to Redis.
2. Worker BRPOPs jobs and runs them.
3. On worker start, `running` jobs are re-queued (no duplicate account creation later — agents must check state before acting).
4. Closing the browser tab does not stop the worker.

### Remote Screen (Done)

1. When a job needs OTP / human input, worker creates `ActionNeeded` with a private `screen_token`.
2. Job status → `waiting_for_user`. Dashboard polls and shows Action Needed + toast/sound/notification.
3. `/remote/{token}` requires login + unexpired token.
4. Page loads noVNC iframe (`/novnc/...` via nginx → browser:6080) and a side panel.
5. Done / Skip / Cancel → Redis notifies worker. OTP is not kept in Postgres after handoff.
6. If timeout (`REMOTE_SCREEN_TIMEOUT_MIN`), action is marked timed out / waiting.

### Fake OTP demo (Done)

1. Worker opens a Selenium Chrome session (same browser you see in noVNC).
2. Opens `/demo/otp` (fake form).
3. Pauses for Remote Screen.
4. On Done, fills OTP (or relies on on-screen typing), submits, checks success, marks job completed.

### Agent 1 — Site Finder (Done)

1. User uploads `.md` / `.csv` / `.xlsx` via `POST /api/agent1/upload`.
2. Files saved under `data/uploads/<job_id>/`; job kind `site_finder` queued.
3. Worker extracts unique URLs (SSRF-blocked privates skipped).
4. Each URL (up to `SITE_LIMIT`): fetch page, classify criteria, free-backlink Yes/No/Unclear, login, automation terms, Cloudflare proof.
5. Build free-sites + Cloudflare markdown under `data/jobs/<job_id>/`.
6. UI shows tables + Download `.md` for both reports.

### Agent 2

**Planned** STEP 4.

---

## 4. Data flow

```text
User starts demo job
   → Postgres job row + Redis queue
   → Worker opens live Chromium (CDP)
   → ActionNeeded + toast
   → User opens Remote Screen (login + token)
   → Submit OTP via panel
   → Redis result → worker continues
   → Job completed in Postgres
```

---

## 5. Technology and why

| Tech | Why |
|---|---|
| FastAPI | Small API + easy static hosting |
| Vanilla HTML/JS | Minimal frontend for STEP 2 (React later if needed) |
| PostgreSQL | Durable jobs across restarts |
| Redis | Queue + ephemeral action signals |
| Selenium standalone Chrome | Headed browser the user sees via noVNC |
| Playwright (dependency kept) | Ready for later agent steps |
| Docker Compose | Same stack on PC and server |
| Ollama / SearXNG (profile) | Free local AI/search for later agents |

---

## 6. Code reused from which folder

| Source | In dashboard | Role |
|---|---|---|
| Two99 / Agent / backlink_creation | `reuse/` | Ready for STEP 3–4 agents |
| ways.md | `ways.md` | Lane design for Agent 2 |

Not used yet in runtime STEP 2 code paths (demo is self-contained).

---

## 7. Error handling, security, limits

- Per-job errors stored on the job row; worker keeps polling.
- Login required for UI, APIs, and Remote Screen pages.
- SSRF helper (`ssrf.py`) ready for uploaded URLs in Agent 1.
- noVNC only via nginx proxy (browser ports not published to host).
- `MAX_BROWSERS` in `.env` (agents will respect it from STEP 3+).
- No CAPTCHA bypass tools.
- Bright Data / paid scrapers excluded per project rules.

**ways.md conflict:** unattended design prefers auto-skip over humans; product rules keep Remote Screen for OTP/CAPTCHA. Both documented; Remote Screen is implemented.

---

## 8. Project Summary (for seniors)

### What it is

A self-hosted Backlink Dashboard. STEP 2 delivers login, durable background jobs, and a Remote Screen proven by a fake OTP flow.

### Input / output

| Agent | Input | What it does | Output |
|---|---|---|---|
| Demo (STEP 2) | Click “Start fake OTP job” | Opens OTP page, waits on Remote Screen | Completed job after code accepted |
| Agent 1 | `.md`/`.csv`/`.xlsx` | Extract URLs, classify, free + CF checks | Tables + `.md` downloads |
| Agent 2 | Planned | Create backlinks | Verified URLs |

### End-to-end process (current)

1. `docker compose up --build -d`
2. Login at http://localhost:8000
3. Start fake OTP job
4. Open Remote Screen from Action Needed
5. Enter code → Done → job completed

### How to run

```powershell
cd D:\Market\dashboard
docker compose up --build -d
# open http://localhost:8000
```
