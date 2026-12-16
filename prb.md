# Agent 2 — Problems & Better Solutions

Short notes from product discussion. Goal: Agent creates account → publishes blog on **genuine sites** → saves **Live URL** (published post on that site). No reliance on user API keys.

---

## Terms (lock these)

| Term | Meaning |
|---|---|
| **Backlink URL** | Your site (e.g. `roshan.af`) — pasted **inside** the blog/listing content |
| **Live URL** | The published post/listing URL **on the third-party site** (e.g. `https://telegra.ph/...`) |
| **Local save** | Dashboard only **remembers** Live URLs under `data/jobs/...` and `data/live-links.md` — it does **not** create the public page |
| **Playbook** | Site-specific “how to publish” recipe (clicks or fixed flow) |

---

## Problems

1. **Live URL confusion** — People mix Backlink URL, Live URL, and local report files.
2. **Looks “local-only”** — Demo mode / failed runs show `localhost` or empty Live; feels like Agent 2 only works on disk.
3. **Free + non-Cloudflare ≠ auto-publish** — That filter only means “worth trying” (no paywall / less CF wall). It is **not** a publish recipe.
4. **No universal playbook** — Every site has different signup, editor, CAPTCHA, publish UI. One generic script fails on most URLs (e.g. directories like `2findlocal` → search/junk page).
5. **Remote Screen / manual** — Without a recipe, Agent falls back to human help (CAPTCHA, unknown CMS).
6. **API-key preference** — We do **not** want Agent 2 to depend on user-provided API keys. Prefer **browser automation** (real site in Chrome/Selenium).
7. **Scale myth** — Expecting all Agent 1 URLs to get account + blog + Live with zero human is not realistic.

---

## What works today (honest)

- **With a playbook** (e.g. Telegraph / Rentry): can produce **genuine** Live URLs automatically. (These use public HTTP endpoints — **you do not paste an API key**; if product policy is “browser-only”, treat them as optional/bonus.)
- **Without a playbook**: generic Selenium guess → often fail → Remote Screen or Skip.
- **Local demo**: practice only; Live is localhost — turn **off** for real runs.

---

## Better solution (recommended)

### Principle
**Browser-first automation + playbooks per platform. Human only for CAPTCHA/OTP. Live URL = browser’s published page after verify.**

### Operating model

1. **Bucket sites**
   - **A — Browser playbook ready** → run Agent 2 here first (max Live URLs).
   - **B — Unknown UI** → try once / Skip / optional Remote Screen.
   - **C — Hard (heavy bot wall, Google-only login)** → Skip until a playbook exists.

2. **Browser playbook steps (no API key)**
   - Open real site → signup/login with profile email/password  
   - Pause on CAPTCHA/OTP (Remote Screen) only if needed  
   - New post → title/body + Backlink URL + anchor  
   - Publish → read `current_url` → verify backlink on page → save Live URL  

3. **Do not** run huge random ranges hoping for magic. Prefer **short ranges of Bucket A**.

4. **Grow coverage** — Add 1–2 browser playbooks at a time (e.g. Blogger, WordPress.com, FC2) instead of one fake “universal” script.

5. **Reports** — After job complete: Download `.md` + **Name — Status** (`7/7`, `All/All`) lists all verified Live URLs. Also append `data/live-links.md`.

6. **Demo** — Keep available for OTP/flow proof; default **off** for genuine Live links.

### What we will not promise
- One universal playbook for every free/non-CF URL  
- Full hands-off account+publish on CAPTCHA-heavy or unknown CMS sites  
- User API keys as the main Agent 2 path  

---

## Practical run checklist

1. Agent 1 done (free + not Cloudflare list).  
2. Agent 2: **demo unchecked**.  
3. Start with sites that have a **browser playbook** (or known-good auto path).  
4. Confirm Live URLs are `https://…` on that host — not Backlink URL, not homepage/search.  
5. Download report / open `data/live-links.md`.

---

## Next build priorities

1. Browser playbooks for 2–3 high-value platforms (no user API keys).  
2. Agent 2 default sort: **playbook-ready first**.  
3. Clear UI: “Auto (playbook)” vs “Needs human / Skip”.  
4. Keep Remote Screen only for CAPTCHA/OTP — not full manual blogging when a playbook exists.
