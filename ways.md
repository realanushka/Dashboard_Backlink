# ways.md — How the agent works alone, using Obscura (not Chrome)

This file explains **practical ways** to run the backlink agent on many websites **without asking a human** every time Cloudflare blocks you.

**Browser rule for this dashboard:** do **not** launch real Google Chrome or Selenium Chrome for Agent 1 (or for agent browsing). Browser work uses the **Obscura** repo already cloned in this Market folder (folder name `Obscura`, not “Obscure”):

- Repo: `D:\Market\Obscura`
- Binary: `D:\Market\Obscura\dist\bin\obscura.exe`
- Worker (must stay beside the binary): `D:\Market\Obscura\dist\bin\obscura-worker.exe`

Obscura is a headless browser (Rust + V8). It speaks Chrome DevTools Protocol, so Playwright connects to it the same way it would connect to a browser — but the process is `obscura.exe`, not `chrome.exe`.

**Agent 1 status:** Site Finder homepage research already goes through Obscura (`obscura_client` → CDP / `fetch`). Selenium Chrome in Compose is only for the optional Remote Screen demo / assisted Agent 2 UI — not for Agent 1 extract/classify.

Upstream docs live in the clone: `D:\Market\Obscura\docs\` (CLI, Playwright, cookies, proxies).

---

## 1. What you want the agent to do

| Step | Work in simple words | Tool |
|---|---|---|
| **1–2** | Create an account and sign in | Obscura + Playwright |
| **3–4** | Write a blog/post and publish it with your backlink | API if the site has one, otherwise Obscura |
| **5** | For directories: find a public email, pitch, then get a listing or blog up | `obscura fetch` / `scrape` to read the page, then email |
| **6** | Create a content page that contains your backlink | API host, or Obscura on a simple builder |

**Blockers you hit today:**

- Cloudflare security
- Server IP banned / flagged
- Headless browser detected
- Other bot walls

**What you do not want:**

- **Remote Screen / Project Human** — stop and ask a person to click when the bot is stuck
- **Real Chrome** as the signup or publish browser

**What you do want:**

- The agent keeps working by itself on Obscura
- Hard sites can be skipped automatically

```mermaid
flowchart LR
    A[1000 websites] --> B[Agent tries work]
    B --> C{Blocked by CF / captcha / SMS?}
    C -->|Old way| D[Ask human on Remote Screen<br/>or open real Chrome]
    C -->|New way| E[Obscura on a clean IP<br/>OR auto-skip]
    E --> F[Next website]
    D --> F
```

---

## 2. Honest limit first (read this)

Cloudflare’s job is to stop **unattended bots at large scale**.

Obscura replaces Chrome as the browser. It does **not** guarantee every Cloudflare wall will open.

| Possible | Not realistic |
|---|---|
| Run probe, signup, publish, and verify without installing Chrome | “1000 sites, zero human, always pass CF” with one tool |
| Fully auto many API sites and clean HTML forms inside Obscura | Every hard captcha + SMS site always works |
| Skip impossible sites and keep going | Obscura `--stealth` is a permanent CF unlock |

**Right goal:** maximum **unattended** success on the local Obscura binary.  
**Wrong goal:** never blocked ever.

---

## 3. The browser is the local Obscura clone

[Obscura](https://github.com/h4ckf0r0day/obscura) is already on disk at `D:\Market\Obscura`. The Windows build in `dist\bin` includes rendering. No Chrome install is required.

What this binary can do:

- Open pages, run JavaScript, click, and type (Playwright over CDP)
- Read HTML, text, links, and markdown (`fetch` / `scrape`)
- Save cookies and `localStorage` in a folder (`--storage-dir`) so the next run stays logged in
- Send traffic through an HTTP or SOCKS5 proxy (`--proxy`)
- Take screenshots on the render build (`--screenshot`, or Playwright)

### Start it once, then let the agent attach

PowerShell, from the clone:

```powershell
D:\Market\Obscura\dist\bin\obscura.exe serve --port 9222 --storage-dir D:\Market\dashboard\data\obscura-profile
```

You should see it listening on `ws://127.0.0.1:9222`.

Playwright (Python, same pattern the backlink runner already uses):

```python
browser = await p.chromium.connect_over_cdp("ws://127.0.0.1:9222")
context = browser.contexts[0] if browser.contexts else await browser.new_context()
page = await context.new_page()
await page.goto("https://example.com", wait_until="load")
```

Use `connect_over_cdp`. Do not call `chromium.launch(channel="chrome")` and do not set `executable_path` to `chrome.exe`.

Quick read without Playwright (probe / email hunt):

```powershell
D:\Market\Obscura\dist\bin\obscura.exe fetch https://example.com --dump text
D:\Market\Obscura\dist\bin\obscura.exe fetch https://example.com --dump links
D:\Market\Obscura\dist\bin\obscura.exe scrape https://example.com --eval "document.title"
```

`scrape` needs `obscura-worker.exe` in the same folder as `obscura.exe`. That file is already in `dist\bin`.

### One profile per client

```powershell
D:\Market\Obscura\dist\bin\obscura.exe serve --port 9222 --storage-dir D:\Market\dashboard\data\profiles\roshan
```

That folder gets `cookies.json` and `localStorage\`. Treat it like a password: do not commit it. A second client gets a second `--storage-dir` and, if you run two at once, a second `--port`.

### Proxy (clean IP in front of Obscura)

```powershell
D:\Market\Obscura\dist\bin\obscura.exe --proxy "http://USER:PASS@host:port" serve --port 9222 --storage-dir D:\Market\dashboard\data\obscura-profile
```

SOCKS5 works the same way: `--proxy socks5://USER:PASS@host:port`.

**Policy:** do **not** pass `--stealth` unless the team explicitly allows it. This project avoids fingerprint spoofing. Residential or home IP plus a normal Obscura session is the allowed path.

```mermaid
flowchart TD
    A[Need a browser?] --> B{What task?}
    B -->|Any page: probe, signup, publish, verify| C[Obscura at D:\Market\Obscura]
    B -->|Platform has official API| D[API lane — no browser]
    C --> E["obscura.exe serve :9222"]
    E --> F[Playwright connect_over_cdp]
```

---

## 4. Ways that let the agent work alone — ranked

These are ordered from **strongest / simplest** to **supporting ideas**. Every browser step below is Obscura.

---

### Way 1 — API-first (best unattended path)

**Simple words:** If the site gives an official API, do not open Obscura at all.

**Why it helps:** You skip the HTML signup page, so many Cloudflare walls never appear.

**In the backlink project:** already in `backlink_creation/lanes/api/` (Dev.to, Tumblr, Mastodon, Netlify, and others). The dashboard should call that lane before it starts `obscura.exe`.

**For 1000 sites:**

1. Detect: does this platform have an API adapter + key?
2. Yes → publish with API + verify
3. No → open Obscura

```mermaid
flowchart TD
    A[Website] --> B{Has working API?}
    B -->|Yes| C[API publish]
    B -->|No| D[Obscura browser lane]
    C --> E[Verify link]
    D --> E
```

**Example:** Dev.to API key → create article with the client link → Obscura is not started.

---

### Way 2 — Obscura + clean residential / home IP + saved profile

**Simple words:** Most Cloudflare blocks are about **bad IP** (a server or datacenter address), not only “you are a bot.”

**Do this:**

- Run `obscura.exe` on a **home/office PC**, **or**
- Put a **residential proxy** on that process with `--proxy`
- Keep one **`--storage-dir` per client** (cookies + localStorage)
- Go **slow**: one site at a time per IP

This replaces the old “real Chrome + Chrome profile” plan. The saved login lives in Obscura’s storage folder, not in a Chrome user-data directory.

```mermaid
flowchart TD
    A[Obscura traffic] --> B{From where?}
    B -->|VPS / cloud IP| C[High CF block chance]
    B -->|Home PC| D[Looks like a normal visit]
    B -->|Residential proxy + obscura.exe| D
    D --> E[More signups succeed]
    E --> F[Cookies saved in --storage-dir]
```

**Example:** The same signup fails when Obscura exits from a VPS IP, and succeeds from office Wi‑Fi or a residential `--proxy`, with the session reused from `data\profiles\roshan`.

---

### Way 3 — Optional rented browser only when Obscura cannot open the page

**Simple words:** The default is still the local Obscura binary. A rented scraping browser (Bright Data and similar) is a fallback for a public form, not a return to Chrome.

**In the backlink project:** `OFFPAGE_BROWSER=brightdata` in `engine/brightdata.py`.

**What happened before:**

- Cloudflare got easier on some sites
- Google password typing was forbidden until KYC

For this dashboard, leave that lane off unless a specific site fails on local Obscura **and** the vendor account is allowed to do the task. Do not point the worker at `selenium/standalone-chrome`.

```mermaid
flowchart LR
    A[Page to open] --> B[Local obscura.exe]
    B --> C{Page usable?}
    C -->|Yes| D[Continue signup or publish]
    C -->|No, and vendor is allowed| E[Optional rented browser]
    C -->|No| F[Mark blocked and skip]
```

---

### Way 4 — Prefer a normal form inside Obscura; use a saved session when the site offers Google

**Simple words:** Fill the site’s own email/password form in the Obscura page. Use “Continue with Google” only when that Google session is **already** inside the Obscura `--storage-dir`.

**Why the form is the main path:** Obscura is not a copy of a logged-in Chrome profile. A brand-new Google login (password, 2FA, “this browser isn’t secure”) often fails in a headless engine. Do not switch the job to real Chrome to finish it. If Google is the only way in and the storage dir has no Google cookies, mark that site `blocked` and move on.

**When Google click is worth trying:** a previous Obscura run already stored Google cookies for this client, and the button is a normal link or button Playwright can click.

```mermaid
flowchart TD
    A[Signup page in Obscura] --> B{Email form on the page?}
    B -->|Yes| C[Fill form in Playwright]
    C --> D[Catch-all mail verifies]
    B -->|No| E{Continue with Google?}
    E -->|Yes, cookies already in storage-dir| F[Click Google in the same Obscura session]
    E -->|Yes, no saved Google session| G[Skip — do not open Chrome]
    E -->|No| G
```

---

### Way 5 — Catch-all email + TOTP vault (automate verification)

**Simple words:** When a site wants email verify or 2FA, the bot reads that itself and finishes the click in Obscura.

**Email:**

- Unique alias per site: `site.client@ops-domain`
- Bot reads inbox → opens the verify link in the same Obscura page, or types the OTP

**TOTP (authenticator codes):**

- Save the secret at signup time in the vault
- Bot generates the code when the Obscura page asks

No human watching the inbox, and no Chrome window for the verify click.

```mermaid
flowchart LR
    A[Form signup in Obscura] --> B[Alias email]
    B --> C[Verify mail arrives]
    C --> D[Bot reads IMAP]
    D --> E[Bot finishes verify on the Obscura page]
```

**Example:** `hotfrog.roshan@ops-mail.com` gets a link → agent opens it in the Obscura session → account ready. Cookies land in `--storage-dir`.

---

### Way 6 — Recipe record → replay

**Simple words:** The first successful Obscura run teaches the agent. Next time, replay the same clicks.

**Why it helps:**

- Less random clicking
- Cheaper (fewer LLM calls)
- Faster for the next client on the same platform

```mermaid
flowchart TD
    A[First Obscura visit] --> B[LLM drives the page]
    B --> C[Success?]
    C -->|Yes| D[Save recipe with placeholders]
    D --> E["{brand.name}, {url}, {bio}"]
    E --> F[Next client: replay on Obscura]
    F --> G[Call LLM only if a step breaks]
```

**Example:** First profile-page run is slow. Second brand replays Name → Bio → Add link against `obscura.exe serve`.

---

### Way 7 — Split the agent into lanes (one browser: Obscura)

**Simple words:** Not every site should use the same method. Classify first, then pick a lane. The browser lane is always Obscura.

```mermaid
flowchart TD
    A[Site] --> B["Classify / probe<br/>obscura fetch or scrape"]
    B --> C{Lane?}
    C -->|API available| D[API publisher]
    C -->|Clean form| E[Obscura form fill + catch-all mail]
    C -->|Google only, session already saved| F[Obscura clicks Google]
    C -->|Directory email only| G[Draft email + track reply]
    C -->|Soft CF| H[Same Obscura process<br/>home IP or --proxy]
    C -->|Hard CF / captcha / SMS / Google with no saved session| I[SKIP — do not open Chrome]
```

**Fully unattended means:** accept **SKIP** on the hardest sites instead of calling a human or falling back to Chrome.

Probe can be a cheap `fetch` (no long-lived server). Signup and publish use `serve` so Playwright can click.

---

### Way 8 — Directory / listing emailing (step 5)

**Simple words:** This is email outreach, not a Cloudflare bypass. Obscura only **reads** the public page.

1. `obscura.exe fetch <url> --dump links` or `--dump text` and pull a public contact email if one is shown
2. Send a pitch from a real domain with good DNS (SPF / DKIM / DMARC)
3. When they reply or approve → publish the guest post or listing (API, or Obscura if the form is self-serve)

Many directories never show an email → those stay **not automatable** (skip, don’t ask a human, don’t open Chrome).

```mermaid
flowchart TD
    A[Directory site] --> B[obscura fetch / scrape]
    B --> C{Public email found?}
    C -->|No| D[Skip]
    C -->|Yes| E[Send pitch from our domain]
    E --> F{Approval or self-serve form?}
    F -->|Self-serve form| G[Fill it in Obscura]
    F -->|No / wait| H[Track reply — continue queue]
```

---

### Way 9 — Content page creation (step 6)

**Simple words:** Easiest wins are places you already control or that have a clean publish API. If the only UI is a browser, that UI is Obscura.

**Good targets:**

- Free hosts with tokens: Netlify, Vercel, Cloudflare Pages, GitLab Pages, Telegra.ph
- Your own blogs
- Simple builders where Playwright can fill name, bio, and URL inside Obscura

```mermaid
flowchart LR
    A[Need a page with the backlink] --> B{API or token?}
    B -->|Yes| C[Publish with API]
    B -->|No| D[Publish in Obscura]
    C --> E[Verify with obscura fetch, logged out]
    D --> E
```

Verify logged-out with a **fresh** Obscura process (no `--storage-dir`, or an empty one) so you are not looking at your own logged-in page. Screenshot with `fetch --screenshot` on the render build, or with Playwright.

---

### Way 10 — What usually does NOT scale (avoid these)

| Avoid | Why |
|---|---|
| Launching real Chrome or Selenium Chrome for signup | This dashboard’s browser is the Obscura clone |
| Captcha-solving farms | Against project rules; burns trust |
| Throwaway SMS farms | Same |
| `--stealth` or other fingerprint packs by default | Policy risk; not a reliable CF fix |
| Blasting from one VPS IP | Fast Cloudflare ban |

---

## 5. Recommended architecture

```mermaid
flowchart TB
    Orch[Orchestrator]

    Orch --> Class["Classifier<br/>obscura fetch / scrape"]
    Orch --> LaneA[Lane A: API publish + verify]
    Orch --> LaneB["Lane B: Obscura browser<br/>D:\\Market\\Obscura\\dist\\bin\\obscura.exe"]
    Orch --> LaneD[Lane D: Email outreach for directories]
    Orch --> LLM[Content LLM<br/>unique post from brand pack]
    Orch --> Ver["Verifier<br/>fresh Obscura, logged out"]

    Class --> LaneA
    Class --> LaneB
    Class --> LaneD
    LaneA --> Ver
    LaneB --> LLM
    LLM --> Ver
    LaneD --> Ver
```

Lane B is one process:

1. `obscura.exe serve --port 9222 --storage-dir <client profile>`
2. Optional `--proxy` when the home IP is not enough
3. Playwright `connect_over_cdp("ws://127.0.0.1:9222")`
4. Signup, post, or listing form
5. Stop. Verify later with a clean Obscura fetch that does not load that profile

**Human is only needed for:**

- A one-time decision when a site is Google-only and Obscura has no saved Google cookies (the job is skipped, not handed to Chrome)
- KYC on a proxy vendor, if you use one
- Policy decisions (`--stealth` stays off)

**Human is not needed for:** each Cloudflare click, and **Chrome is not started** to finish the click.

---

## 6. Commands to keep next to the dashboard

| Job | Command |
|---|---|
| Interactive browser for the worker | `D:\Market\Obscura\dist\bin\obscura.exe serve --port 9222 --storage-dir D:\Market\dashboard\data\obscura-profile` |
| Same, through a proxy | add `--proxy http://USER:PASS@host:port` before `serve` |
| Read one page | `obscura.exe fetch URL --dump text` or `--dump links` or `--dump markdown` |
| Screenshot one page | `obscura.exe fetch URL --screenshot D:\Market\dashboard\data\evidence\page.png` |
| Many URLs | `obscura.exe scrape URL1 URL2 --eval "document.title" --concurrency 10` |
| Playwright attach | `connect_over_cdp("ws://127.0.0.1:9222")` |

Check the binary before a run:

```powershell
D:\Market\Obscura\dist\bin\obscura.exe --version
```

If `serve` fails, confirm both `obscura.exe` and `obscura-worker.exe` are still in `D:\Market\Obscura\dist\bin`. Do not download a second copy and do not fall back to Chrome.

```mermaid
flowchart LR
    subgraph obscura [Obscura — the only browser]
        P[Probe with fetch/scrape]
        S[Signup and publish via CDP]
        V[Verify logged out]
    end

    subgraph api [API lane]
        A[Publish with keys]
    end
```

---

## 7. Practical expectation on 1000 sites

Rough teaching guide (not a promise):

| Share | What happens |
|---|---|
| **~20–40%** | API or a clean HTML form in Obscura → fully auto |
| **~20–30%** | Obscura on a home IP or residential `--proxy`, with retries and a saved `--storage-dir` |
| **~20%** | Email / editorial → slow auto (wait for **their** editor, not your human) |
| **~20–40%** | Hard CF / captcha / SMS / Google-only with no saved session → **skip** |

That is still an agent that **works alone**. It skips impossible sites instead of opening Chrome or pinging Remote Screen.

```mermaid
pie title Rough outcomes on 1000 sites
    "Fully auto API or clean Obscura form" : 30
    "Obscura plus clean IP retries" : 25
    "Email / editorial wait" : 20
    "Skip hard CF/captcha/SMS" : 25
```

---

## 8. Bottom line

1. **Browser =** `D:\Market\Obscura\dist\bin\obscura.exe`. Not Google Chrome, not Selenium Chrome.
2. **Attach with** `obscura serve` and Playwright `connect_over_cdp`. Logins persist with `--storage-dir`. Bad datacenter IPs are handled with a home network or `--proxy`.
3. **API first** when a key exists. Obscura is for pages that have no API.
4. **Skip** hard captcha, SMS, and Google logins that are not already in the Obscura profile. Do not rescue those jobs with real Chrome.
5. **`--stealth` stays off** until the team says otherwise.

---

## 9. Agent 1 is wired to Obscura (done)

**Agent 1 (Site Finder) does not use Google Chrome or Selenium Chrome** for page research.

| Piece | How it works |
|---|---|
| Browser | `D:\Market\Obscura\dist\bin\obscura.exe` |
| Host process | `obscura.exe serve --port 9222 --storage-dir D:\Market\dashboard\data\obscura-profile` |
| Docker worker (preferred) | HTTP bridge `http://host.docker.internal:9333` → host runs `obscura.exe fetch` |
| CDP (optional) | Playwright `connect_over_cdp("ws://host.docker.internal:9222/devtools/browser")` — **must be `ws://`**, never `http://` |
| Optional on Windows host | `obscura.exe fetch URL --dump html` |
| Code | `obscura_client.py`, `scripts/obscura_fetch_bridge.py`, `cloudflare_check.fetch_and_check` |
| Env | `AGENT1_BROWSER=obscura`, `OBSCURA_FETCH_URL=http://host.docker.internal:9333`, `OBSCURA_CDP_URL=ws://host.docker.internal:9222/devtools/browser` |

**CDP pitfall:** connecting with `http://127.0.0.1:9222` makes Obscura log `No "Connection: upgrade" header`. Always use `ws://`.

Start before Agent 1: `dashboard/scripts/start-obscura.ps1` (starts fetch bridge + `serve`). See `run.md`.

CF / challenge / captcha walls: mark site and continue — **do not** fall back to Chrome.

### Still open (later steps)

1. Agent 2 signup/publish also on Obscura CDP (not Selenium Chrome).
2. Remove `selenium/standalone-chrome` from Compose when Remote Screen demo is no longer needed.
3. Logged-out verify with a clean Obscura storage dir.
4. Route hard walls to `blocked` / skip and keep the queue moving.
5. Directory email, recipes, mailbox.

Profile folder: `D:\Market\dashboard\data\obscura-profile` (gitignored; one folder per client if cookies must not be shared).

```mermaid
flowchart LR
    A[Agent 1 upload] --> B[Worker research_site]
    B --> C{AGENT1_BROWSER=obscura}
    C -->|Yes| D[Obscura fetch or CDP]
    C -->|Never| E[Chrome / Selenium]
    D --> F[Classify Blog / Listing / Website + CF]
    F --> G[MD downloads]
```
