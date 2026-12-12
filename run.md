# How to run the Backlink Dashboard

Use this file every time you start the project on your PC.  
**Agent 1** uses **Obscura** (not Chrome). **Agent 2** demo OTP uses Selenium Chrome inside Docker.

---

## Before you start

1. Install **Docker Desktop** and start it (whale icon running).
2. Have Python available for the Obscura bridge (`python` in PATH).
3. Obscura binary should exist at:
   `D:\Market\Obscura\dist\bin\obscura.exe`
4. First time only — create `.env`:

```powershell
cd D:\Market\dashboard
copy .env.example .env
```

You can leave defaults for local use. Useful knobs:

| Variable | Meaning |
|---|---|
| `SITE_LIMIT` | Max URLs Agent 1 researches (e.g. `20`) |
| `RESEARCH_CONCURRENCY` | Parallel Obscura fetches (e.g. `4`) |

---

## Step 1 — Start Obscura (keep these windows open)

### Terminal A — fetch bridge (port 9333)

```powershell
cd D:\Market\dashboard
python .\scripts\obscura_fetch_bridge.py
```

Leave this running. You should see it listening on `http://127.0.0.1:9333`.

### Terminal B — Obscura CDP (port 9222)

```powershell
D:\Market\Obscura\dist\bin\obscura.exe serve --port 9222 --storage-dir D:\Market\dashboard\data\obscura-profile
```

Leave this running.

**Optional shortcut (starts both):**

```powershell
cd D:\Market\dashboard
powershell -ExecutionPolicy Bypass -File .\scripts\start-obscura.ps1
```

---

## Step 2 — Start Docker services

### Terminal C

```powershell
cd D:\Market\dashboard
docker compose up -d
docker compose up -d --force-recreate --no-deps proxy api worker
docker compose ps
start http://localhost:8000
```

Wait until `api` is **healthy** and `proxy` is **Up**.

---

## Step 3 — Quick health checks

```powershell
curl.exe -s http://127.0.0.1:9333/health
curl.exe -s -o NUL -w "home:%{http_code}\n" http://localhost:8000/
D:\Market\Obscura\dist\bin\obscura.exe --version
docker compose -f D:\Market\dashboard\docker-compose.yml ps
```

Expect:

- Bridge JSON with `"ok": true`
- `home:200`
- Containers: `api`, `worker`, `db`, `redis`, `proxy`, `browser` up

---

## Step 4 — Run Agent 1 (Site Finder)

1. Open **http://localhost:8000**
2. Hard refresh: **Ctrl + F5** (close any old “Log in” tabs)
3. Stay on **Agent 1: Site Finder**
4. Upload one or more `.md` / `.csv` / `.xlsx`  
   Samples: `D:\Market\dashboard\data\samples\agent1-sample.csv`
5. Click **Start research** (upload once — do not spam Start)
6. Wait until status is **completed** (History at the bottom)
7. Use **View results** to load tables
8. Download `.md` reports (Full details / Blog / Listing / Website)

URLs appear **exactly as in your file** (including non-English path slugs).

### Agent 1 logs (optional)

```powershell
cd D:\Market\dashboard
docker compose logs -f worker
```

---

## Step 5 — Run Agent 2 (Backlink Creator)

Do this **after** at least one Agent 1 job is **completed**.

1. Open sidebar → **Agent 2: Backlink Creator**
2. Click **Refresh** on “Choose Agent 1 results”
3. Select a completed Agent 1 job
4. Fill:
   - Site account email + password (new password for site signups)
   - Product / service name, target URL, anchor text
   - Business basics if asked (name, area, city, state, country)
5. Keep **Include local demo Blog + Listing** checked for the OTP demo
6. Set **Site limit** (e.g. `2` for a quick demo)
7. Click **Start Agent 2**
8. When the UI asks:
   - Confirm business details
   - Approve blog drafts
9. If **Action Needed** / OTP appears → open **Remote Screen**, enter the demo OTP, click **Done**
10. Wait for the job to finish → download the Agent 2 `.md` report

---

## Stop / restart

### Restart API + worker only

```powershell
cd D:\Market\dashboard
docker compose up -d --force-recreate --no-deps api worker
```

### Restart proxy + API (502 Bad Gateway)

```powershell
cd D:\Market\dashboard
docker compose up -d --force-recreate --no-deps proxy api
start http://localhost:8000
```

Then **Ctrl + F5** in the browser.

### Stop everything (Docker)

```powershell
cd D:\Market\dashboard
docker compose down
```

Also close Terminal A and B (Obscura bridge + serve) when you are done.

---

## Speed (Agent 1 queue feels slow)

In `.env`:

- `SITE_LIMIT=20` — fewer sites = faster
- `RESEARCH_CONCURRENCY=4` — more parallel fetches (1–8)

Then:

```powershell
cd D:\Market\dashboard
docker compose up -d --force-recreate --no-deps api worker
```

---

## Common problems

| Problem | Fix |
|---|---|
| Docker API / pipe error | Start **Docker Desktop**, wait until it is ready, then run Step 2 again |
| Bridge fail / Agent 1 cannot fetch | Restart Terminal A (`obscura_fetch_bridge.py`) |
| `Connection: upgrade` error | Use Terminal B `obscura.exe serve` with **ws://** CDP; do not point CDP at plain `http://` |
| 502 Bad Gateway | Recreate `proxy` + `api` (see above), then Ctrl+F5 |
| Jobs stay queued | Only one worker — wait, or cancel duplicate uploads; check `docker compose logs worker` |
| Agent 2 has no sources | Finish an Agent 1 job first, then Refresh on Agent 2 |
| Remote Screen blank | Ensure `browser` container is Up; open the Action Needed link again |

---

## Order checklist (short)

1. Docker Desktop on  
2. Terminal A — bridge `:9333`  
3. Terminal B — Obscura serve `:9222`  
4. Terminal C — `docker compose up -d` (+ recreate proxy/api/worker)  
5. Browser — `http://localhost:8000` + Ctrl+F5  
6. Agent 1 — upload → Start research → completed → downloads  
7. Agent 2 — pick Agent 1 job → Start → approve → OTP if needed → report  

---

## Summary — Agent 1 only (copy-paste)

**Before:** start Docker Desktop.

### Terminal 1 (keep open)
```powershell
cd D:\Market\dashboard
python .\scripts\obscura_fetch_bridge.py
```

### Terminal 2 (keep open)
```powershell
D:\Market\Obscura\dist\bin\obscura.exe serve --port 9222 --storage-dir D:\Market\dashboard\data\obscura-profile
```

### Terminal 3
```powershell
cd D:\Market\dashboard
docker compose up -d
docker compose up -d --force-recreate --no-deps proxy api worker
start http://localhost:8000
```

### Browser
1. Open **http://localhost:8000**
2. **Ctrl + F5**
3. **Agent 1** → upload `.md` / `.csv` / `.xlsx` → **Start research**
4. Wait for **completed** → History → **View results** / download `.md`

### If 502
```powershell
cd D:\Market\dashboard
docker compose up -d --force-recreate --no-deps proxy api
start http://localhost:8000
```
Then **Ctrl + F5**.
