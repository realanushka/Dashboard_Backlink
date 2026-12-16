# Backlink Dashboard

Local Docker dashboard with two agents:

- **Agent 1 — Site Finder:** finds free (not Cloudflare) blog / listing sites from your uploads  
- **Agent 2 — Backlink Creator:** logs into those sites, publishes blog/listing content that contains your **Backlink URL**, then saves the **published page link**

---

## Agent 1 — Site Finder (short)

- Upload `.md` / `.csv` / `.xlsx` site lists.
- Extracts URLs and researches each site (via **Obscura**).
- Keeps sites that look **free** and **not Cloudflare**.
- Groups them as **Blog Posting** and/or **Business Listing** (dual sites can appear in both).
- Output = site homepage URLs for Agent 2 (e.g. `https://www.2findlocal.com/`).
- UI: History, Cancel, and `.md` report downloads.

**Agent 1 does not create blogs.** It only finds eligible sites.

---

## Agent 2 — Backlink Creator (short)

- Needs a **completed Agent 1** job first.
- You (or a **User Profile**) provide: email, password, product, **Backlink URL**, optional anchor + business fields.
- Agent 2 picks eligible sites from that Agent 1 result (criteria / range / All).
- For **each site** (blog and/or listing when types allow):
  1. If a **publish playbook** exists (automation recipe) → Agent 2 publishes on the **genuine site** itself and captures Live URL (no Remote Screen)  
  2. Else opens the site in Selenium, tries generic login/publish  
  3. Puts your **Backlink URL** inside the content, publishes when possible  
  4. Saves the **published page URL on that site** only after backlink verify  
- Built-in playbooks (always preferred first for blog runs): **Telegraph** (`telegra.ph`), **Rentry** (`rentry.co`) — API publish → genuine Live URLs.  
- Free + not-Cloudflare = eligibility; **playbooks** = how to publish. Sites without a playbook still need Remote Screen / Skip.  
- Dashboard **Created backlinks** shows site published links only:
  - `Blog article — link:` → published post on that site  
  - `Listing — link:` → published listing on that site  
- **Live URL is never your Backlink URL.** Homepage / search / login pages are rejected.
- **Remote Screen** opens only when there is no playbook (or it failed) and CAPTCHA / unknown UI needs a human. Leave the browser on the **published post**, then **Done**.
- Local **demo** blog/listing pages are fully automatic (OTP proof).

| Term | Meaning |
|---|---|
| **Backlink URL** | Your link (e.g. `roshan.af`) placed *inside* the blog/listing content |
| **Live / Blog article link** | The published page *on the third-party site* after a successful post |

---

## Main features

| Feature | Status |
|---|---|
| Folder layout + docs | Done |
| Job system + Remote Screen + Docker | Done |
| Agent 1 — Site Finder | Done |
| Agent 2 — Backlink Creator | Done |
| 10-site demo test | Planned |
| Server deploy (HTTPS, backups) | Planned |

---

## Requirements

- Docker Desktop / Docker Engine + Compose v2  
- About **8 GB RAM** minimum (16 GB if you later enable Ollama)  
- **4 CPU** cores recommended  
- **~30 GB** free disk for images and data  
- **Obscura** for Agent 1 (see [run.md](run.md))

---

## Quick start (summary)

```powershell
cd D:\Market\dashboard
copy .env.example .env   # first time only
docker compose up --build -d
```

Open: [http://localhost:8000](http://localhost:8000)

For a **full, correct startup** (Docker + Obscura bridge + CDP + Agent 1 / Agent 2 steps), use **[run.md](run.md)**.

---

## How to run Agent 1 (browser)

1. Start Obscura + Docker (see [run.md](run.md)).  
2. Open **http://localhost:8000** → **Agent 1: Site Finder**.  
3. Choose `.md` / `.csv` / `.xlsx` (samples under `data/samples/`).  
4. **Start research** → wait for **completed**.  
5. Review Blog / Listing tables; download `.md` reports as needed.

`SITE_LIMIT` in `.env` caps researched URLs. All URLs are still extracted.

### Useful commands

```powershell
cd D:\Market\dashboard
docker compose logs -f worker
docker compose logs -f api
docker compose ps
docker compose up -d --force-recreate --no-deps api worker
docker compose down
```

### Optional curl upload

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

---

## How to run Agent 2 (browser)

1. Complete an **Agent 1** job.  
2. Open **Agent 2: Backlink Creator**.  
3. Select that Agent 1 job + criteria / range.  
4. Fill account details + **Backlink URL** (or pick a **User Profile** → Use this account → Start).  
5. Optional: keep **Include local demo** checked for a full auto proof run.  
6. **Start Agent 2**.  
7. If **Action Needed** appears: open **Remote Screen**, finish CAPTCHA/OTP, leave the **published post page** open, click **Done**.  
8. When completed: **Created backlinks** shows verified published URLs; download the report `.md`.

---

## Remote Screen (short)

- Live browser (noVNC) + side panel  
- Used when Agent 2 needs a human for CAPTCHA / OTP / unknown site UI  
- **Done** = Agent 2 reads the current browser URL and keeps it only if the backlink verifies on that page  
- Buttons: Done, Skip, Cancel  
- Never bypass CAPTCHA in code  

### Fake OTP demo

1. **Remote Screen demo** → **Start fake OTP job**  
2. Open Remote Screen from Action Needed  
3. Enter `DEMO_OTP_CODE` from `.env` (default `123456`) → **Done**

---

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

---

## Common problems

| Problem | Fix |
|---|---|
| **502 Bad Gateway** | `docker compose up -d --force-recreate --no-deps proxy` then refresh |
| Job stays queued | `docker compose logs -f worker` |
| Remote Screen black | Wait for browser; `docker compose logs browser`; refresh iframe |
| Wrong OTP | Use `DEMO_OTP_CODE` from `.env` |
| Port 8000 in use | Change `"8000:80"` in `docker-compose.yml` |
| Live URL empty / Backlink Failed | Publish did not verify — open the real post page (not home/search), click Done. Restart after code changes: `docker compose restart api worker` |
| Docker Desktop not running | Start Docker Desktop, then follow [run.md](run.md) |

---

## Run on a server

Planned (HTTPS, backups, harden ports). Same Compose file; only `.env` and reverse-proxy settings change.

---

## Project rules (short)

- No paid API keys required for the basic workflow.  
- Never bypass CAPTCHA / Cloudflare in code — use Remote Screen.  
- Secrets stay in `.env`.  
- See [ways.md](ways.md) for unattended lanes; Remote Screen stays for human checks.  
- See [architecture_structure.md](architecture_structure.md) for diagrams and file map.  
- Flowcharts: `flowchart_agent1.html` / `flowchart_agent2.html` (+ `_A` Hinglish versions).

---

## How to run this project properly

For the **full step-by-step** (Docker Desktop, Obscura bridge on `:9333`, Obscura CDP on `:9222`, Compose up, health checks, Agent 1 upload, Agent 2 start, logs, and troubleshooting), follow:

**→ [run.md](run.md)**
