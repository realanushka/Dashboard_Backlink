# Backlink Dashboard

Local Docker dashboard with two agents: **Agent 1** finds free (not Cloudflare) blog/listing sites; **Agent 2** creates accounts and publishes content with your backlink on those sites.

## Agent 1 — Site Finder (short)

- Upload `.md` / `.csv` / `.xlsx` with site lists.
- Extracts URLs and researches each site (via Obscura).
- Keeps sites that look **free** and **not Cloudflare**.
- Groups them as **Blog Posting** and/or **Business Listing** (dual sites can appear in both).
- Output = site homepage URLs to use later (e.g. `https://www.2findlocal.com/`).
- History, Cancel, and `.md` report downloads are available in the UI.

**Agent 1 does not create blogs.** It only finds eligible sites.

## Agent 2 — Backlink Creator (short)

- Needs a **completed Agent 1** job first.
- You (or a **User Profile**) provide: email, password, product, **Backlink URL**, optional anchor + business fields.
- Agent 2 picks eligible sites from that Agent 1 result (criteria / range / All).
- For **each site**:
  1. Opens the site
  2. Tries to create/login account
  3. Writes a **blog article** and/or **listing** (when the site has that type)
  4. Puts your **Backlink URL** inside the content
  5. Publishes
  6. Captures the **published page URL on that site** (e.g. `2findlocal.com/.../post`) — not your Backlink URL
- Dashboard **Created backlinks** shows:
  - `Blog article — link:` → published page on that site
  - `Listing — link:` → published listing page on that site
- **Remote Screen** opens only when human help is needed (CAPTCHA / OTP / stuck UI). Click **Done** on the published page — Agent 2 reads the browser URL itself (no paste of Backlink URL).
- Local **demo** blog/listing pages are fully automatic (good for OTP proof).

**Backlink URL** = the link that goes *inside* the blog/listing content.  
**Live / Blog article link** = the page Agent 2 published *on the third-party site*.

## Main features

| Feature | Status |
|---|---|
| Folder layout + docs | Done |
| Job system + Remote Screen + Docker | Done |
| Agent 1 — Site Finder | Done |
| Agent 2 — Backlink Creator | Done |
| 10-site demo test | Planned |
| Server deploy (HTTPS, backups) | Planned |

## Requirements

- Docker Desktop / Docker Engine + Compose v2
- About **8 GB RAM** minimum (16 GB if you later enable Ollama)
- **4 CPU** cores recommended
- **~30 GB** free disk for images and data

## Install and run

```powershell
cd D:\Market\dashboard
copy .env.example .env
# edit .env — set DASHBOARD_USER, DASHBOARD_PASSWORD, SECRET_KEY

docker compose up --build -d
```

Open: [http://localhost:8000](http://localhost:8000)

**No dashboard login gate in normal use.** The app opens Agent 1.  
Site email/password/business details are asked in **Agent 2**.

## How to run Agent 1

### A. Start Obscura + dashboard (PowerShell)

Agent 1 uses **Obscura**, not Chrome. Start Obscura first (leave that window open):

```powershell
cd D:\Market\dashboard
powershell -ExecutionPolicy Bypass -File .\scripts\start-obscura.ps1
```

In a second terminal:

```powershell
cd D:\Market\dashboard
copy .env.example .env   # first time only
docker compose up -d
docker compose ps
start http://localhost:8000
```

Full copy-paste flow: see `run.md`.

### B. In the browser

1. Open **http://localhost:8000** → **Agent 1: Site Finder**
2. Choose `.md` / `.csv` / `.xlsx` (samples under `data/samples/`)
3. **Start research** → wait for **completed**
4. Review Blog / Listing tables; download `.md` reports as needed

`SITE_LIMIT` in `.env` caps researched URLs (default `50`). All URLs are still extracted.

### C. Useful commands

```powershell
cd D:\Market\dashboard
docker compose logs -f worker
docker compose logs -f api
docker compose ps
docker compose up -d --force-recreate --no-deps api worker
docker compose down
```

### D. Optional curl upload

```powershell
cd D:\Market\dashboard
curl.exe -s `
  -F "files=@data/samples/agent1-sample.md" `
  -F "files=@data/samples/agent1-sample.csv" `
  -F "files=@data/samples/agent1-sample.xlsx" `
  http://localhost:8000/api/agent1/upload

curl.exe -s http://localhost:8000/api/jobs/<JOB_ID>
curl.exe -s -o agent1-full.md http://localhost:8000/api/agent1/jobs/<JOB_ID>/download/all
```

## How to run Agent 2

1. Complete an **Agent 1** job
2. Open **Agent 2: Backlink Creator**
3. Select that Agent 1 job + criteria / range
4. Fill account details + **Backlink URL** (or pick a **User Profile** → Use this account → Start)
5. Optional: keep **Include local demo** checked for a full auto proof run
6. **Start Agent 2**
7. If **Action Needed** appears: open **Remote Screen**, finish CAPTCHA/OTP on the live browser, leave the **published page** open, click **Done**
8. When completed: open **Created backlinks** — site published URLs (Blog article / Listing), then download the report `.md`

## Remote Screen (short)

- Live browser (noVNC) + side panel
- Used when Agent 2 needs a human for CAPTCHA / OTP / unknown site UI
- **Done** = Agent 2 captures the current browser page URL as the published link
- Buttons: Done, Skip, Cancel
- Never bypass CAPTCHA in code

### Fake OTP demo

1. **Remote Screen demo** → **Start fake OTP job**
2. Open Remote Screen from Action Needed
3. Enter `DEMO_OTP_CODE` from `.env` (default `123456`) → **Done**

## Settings (`.env`)

| Variable | Purpose |
|---|---|
| `DASHBOARD_USER` / `DASHBOARD_PASSWORD` | Login (if enabled) |
| `SECRET_KEY` | Session signing |
| `DATABASE_URL` | Postgres |
| `REDIS_URL` | Job queue / action signals |
| `MAX_BROWSERS` | Concurrent browser limit (default 2) |
| `REMOTE_SCREEN_TIMEOUT_MIN` | Human wait timeout (default 15) |
| `DEMO_OTP_CODE` | Demo OTP (default `123456`) |
| `SITE_LIMIT` | Agent 1 research cap |
| `BROWSER_CDP_URL` / `SELENIUM_URL` | Browser container |
| `NOVNC_PUBLIC_URL` | noVNC path |
| `OLLAMA_BASE_URL` / `SEARXNG_URL` | Optional later AI |

Never commit real passwords. `.env` is gitignored.

Optional AI services:

```powershell
docker compose --profile ai up -d
```

## Common problems

| Problem | Fix |
|---|---|
| **502 Bad Gateway** | `docker compose up -d --force-recreate --no-deps proxy` then refresh |
| Job stays queued | `docker compose logs -f worker` |
| Remote Screen black | Wait for browser; `docker compose logs browser`; refresh iframe |
| Wrong OTP | Use `DEMO_OTP_CODE` from `.env` |
| Port 8000 in use | Change `"8000:80"` in `docker-compose.yml` |
| Created list empty / Live was Backlink URL | Leave the **published site page** open, click Done; do not use Backlink URL as the page URL. Restart worker after code changes: `docker compose restart api worker` |

## Run on a server

Planned (HTTPS, backups, harden ports). Same Compose file; only `.env` and reverse-proxy settings change.

## Project rules (short)

- No paid API keys required for the basic workflow.
- Never bypass CAPTCHA / Cloudflare in code — use Remote Screen.
- Secrets stay in `.env`.
- See [ways.md](ways.md) for unattended lanes; Remote Screen stays for human checks.
- See [architecture_structure.md](architecture_structure.md) for diagrams and file map.
- Flowcharts: `flowchart_agent1.html` / `flowchart_agent2.html` (+ `_A` Hinglish versions).
