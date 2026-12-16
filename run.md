# How to run Agent 1 & Agent 2

Use this every time you start on your PC.

**Current stack (2026-12-15):**

| Agent | Browser | Notes |
|---|---|---|
| **Agent 1** (Site Finder) | **Chrome path** (`AGENT1_BROWSER=chrome` → httpx) | Obscura **off** by default |
| **Agent 2** (Backlink Creator) | **Docker Selenium Chrome** + **Remote Screen** (noVNC) | Recipes / playbooks · **no publish API keys** |

Working reference: `plan1.md` · `agent2.md` · `prb.md`

---

## Before you start

1. Install **Docker Desktop** and start it (wait until it is fully ready).
2. First time only — create `.env`:

```powershell
cd D:\Market\dashboard
copy .env.example .env
```

3. In `.env` keep (or set):

| Variable | Recommended |
|---|---|
| `AGENT1_BROWSER` | `chrome` |
| `SITE_LIMIT` | `20` (lower = faster Agent 1) |
| `RESEARCH_CONCURRENCY` | `4` |
| `NOVNC_PUBLIC_URL` | `/novnc/vnc.html?autoconnect=1&resize=scale&path=novnc/websockify` |
| `SELENIUM_URL` | `http://browser:4444/wd/hub` |

Obscura is **optional** (only if you switch `AGENT1_BROWSER=obscura`). Normal runs do **not** need it.

---

## Step 1 — Start Docker

```powershell
cd D:\Market\dashboard
docker compose up -d
docker compose ps
start http://localhost:8000
```

Wait until:

- `api` = **healthy**
- `proxy`, `worker`, `browser`, `db`, `redis` = **Up**
- Browser opens **http://localhost:8000** → hard refresh **Ctrl+F5**

### If Docker was already running but code changed

```powershell
cd D:\Market\dashboard
docker compose up -d --force-recreate --no-deps api worker
```

---

## Step 2 — Health check

```powershell
curl.exe -s -o NUL -w "home:%{http_code}\n" http://localhost:8000/
curl.exe -s -o NUL -w "novnc:%{http_code}\n" http://localhost:8000/novnc/vnc.html
docker compose -f D:\Market\dashboard\docker-compose.yml ps
```

Expect `home:200`, `novnc:200`, all six containers up.

---

## Step 3 — Run Agent 1 (Site Finder)

1. Open **http://localhost:8000** → **Agent 1: Site Finder**
2. Upload `.md` / `.csv` / `.xlsx`  
   - **Brownbook only (1 URL):** `D:\Market\dashboard\data\samples\brownbook-only.csv`  
   - **Medium only (blog + your login):** `D:\Market\dashboard\data\samples\medium-only.csv`  
   - Mixed sample: `D:\Market\dashboard\data\samples\agent1-sample.csv`
3. Click **Start research** once
4. Wait until History shows **completed**
5. **View results** / download `.md` reports (Blog / Listing / Free / not-CF)

### Brownbook-only CSV (already created)

File: `data/samples/brownbook-only.csv`

```text
site_name,url,notes
Brownbook,https://www.brownbook.net/,Business listing — Agent 2 pilot (1 site)
```

**Important:** Agent 2 uses **only URLs from that Agent 1 job/file**. It does **not** inject Rentry/Telegraph.  
After upload → Agent 2 → criteria **Business Listing** → range **1–1** → you should see only Brownbook in the preview table.

### Medium-only CSV (blog + your Medium account)

File: `data/samples/medium-only.csv`

```text
site_name,url,notes
Medium,https://medium.com/,Blog Posting — needs your Medium account login (Remote Screen)
```

Script: `python data/_run_medium_csv.py`  
Agent 2 criteria **Blog Posting** → range **1–1** → Remote Screen → **your** Medium login → Publish with Backlink → public story URL → **Done**.  
If iframe is black: open **http://localhost:7900/vnc.html?autoconnect=1** (same Chrome).

### Agent 1 logs (optional)

```powershell
cd D:\Market\dashboard
docker compose logs -f worker
```

---

## Step 4 — Run Agent 2 (Backlink Creator)

Do this **after** at least one Agent 1 job is **completed**.

### UI path (recommended)

1. Sidebar → **Agent 2: Backlink Creator**
2. **Refresh** → pick a completed Agent 1 job
3. Fill profile (or pick a saved **User Profile**):
   - Email + password (used for site signup)
   - Product name, **Backlink URL** (e.g. `https://www.roshan.af/`), anchor
   - Business: name, address, city, country, phone, category
4. **Important for genuine Live:**
   - **Uncheck** “Include local demo …” (demo = localhost Live — not real)
5. Criteria:
   - **listing** + range **1–1** → Brownbook playbook first (account + listing)
   - **blog** + range **1–1** → Telegraph/Rentry playbook (fast genuine Live, no CAPTCHA)
6. Click **Start Agent 2**
7. Confirm business / approve drafts if asked
8. If **Action Needed** → open **Remote Screen** (left = real Chrome):
   - Solve CAPTCHA / OTP / email if asked
   - Leave browser on the **published** page (`/business/…` or post URL) — not home/search
   - Click **Done** (Skip = skip site; Cancel = stop job)
9. When job **completed** → Download Agent 2 `.md` + check `data/live-links.md`

### What “success” means

| Term | Meaning |
|---|---|
| **Backlink URL** | Your site inside the post/listing |
| **Live URL** | Published page on the **third-party** site (verified `<a href>`) |
| Local report / `live-links.md` | Memory only — not the public page |

### Pilot: Brownbook (1 site, account create)

1. Criteria = **listing**, range **1–1**, demo **off**
2. Agent opens `https://www.brownbook.net/add-business` in Selenium Chrome
3. Playbook fills Step 1+2 → Remote Screen for **reCAPTCHA + email verify**
4. You open verify link → open public `/business/{id}/{slug}` → **Done**
5. Agent verifies backlink → saves Live URL

### Fast genuine Live (no CAPTCHA)

1. Criteria = **blog**, range **1–1**, demo **off**
2. Telegraph or Rentry playbook can publish + verify automatically
3. Example shape: `https://rentry.co/…` with link to your Backlink URL

---

## Optional — scripted smoke run

After Docker is up:

```powershell
cd D:\Market\dashboard
python data\_run_brownbook_pilot.py
```

Or (Telegraph/Rentry Live proof + Brownbook Remote Screen):

```powershell
cd D:\Market\dashboard
python data\_fix_and_run_1site.py
```

These use the API at `http://localhost:8000` and your saved User Profile password.

---

## Stop / restart

### Restart API + worker only

```powershell
cd D:\Market\dashboard
docker compose up -d --force-recreate --no-deps api worker
```

### 502 Bad Gateway

```powershell
cd D:\Market\dashboard
docker compose up -d --force-recreate --no-deps proxy api
start http://localhost:8000
```

Then **Ctrl+F5**.

### Stop Docker stack

```powershell
cd D:\Market\dashboard
docker compose down
```

---

## Common problems

| Problem | Fix |
|---|---|
| Docker pipe / API error | Start **Docker Desktop**, wait, then `docker compose up -d` |
| 502 Bad Gateway | Recreate `proxy` + `api`, Ctrl+F5 |
| Jobs stay queued | One worker — wait or cancel duplicates; `docker compose logs worker` |
| Agent 2 no sources | Finish Agent 1 first, then Refresh |
| Remote Screen black / broken icons | Recreate proxy: `docker compose up -d --force-recreate --no-deps proxy`. Use **Open screen in new tab**, or direct `http://localhost:7900/vnc.html?autoconnect=1`. Confirm CSS is `text/css` at `/novnc/app/styles/base.css` (not HTML). |
| Remote shows homepage only | Job should open form URL (Brownbook = `/add-business`). Restart worker if old job stuck; start a new Agent 2 listing 1–1 |
| Live empty | Publish not finished, Done on home/search, Skip/Cancel, or verify failed — not a “save path” bug |
| Demo Live = localhost | Uncheck demo for genuine third-party Live |
| CAPTCHA / email stall | Complete on Remote Screen; Agent does **not** solve CAPTCHA or read IMAP |

---

## Order checklist (short)

1. Docker Desktop on  
2. `cd D:\Market\dashboard` → `docker compose up -d`  
3. http://localhost:8000 + **Ctrl+F5**  
4. **Agent 1** → upload → Start → completed  
5. **Agent 2** → pick Agent 1 → demo **off** → listing **1–1** (Brownbook) or blog **1–1** (Rentry/Telegraph) → Start  
6. Remote Screen if Action Needed → published page → **Done**  
7. Download report / open `data/live-links.md`  

---

## Copy-paste (minimum)

```powershell
# 1) Docker Desktop must already be running
cd D:\Market\dashboard
docker compose up -d
docker compose ps
start http://localhost:8000
```

Then in the browser: **Ctrl+F5** → Agent 1 → Agent 2 (demo off).

---

## Optional: Obscura for Agent 1 (not default)

Only if you set `AGENT1_BROWSER=obscura` in `.env`:

```powershell
cd D:\Market\dashboard
powershell -ExecutionPolicy Bypass -File .\scripts\start-obscura.ps1
```

Then recreate worker so it picks up env. Prefer **chrome** for normal runs.
