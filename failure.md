# Agent 2 — Failures (why Live links / full auto break)

Detailed failure modes found while building and running Agent 2 (Backlink Creator), plus the Brownbook learn run and comparisons with the offpage-runner approach.

Har point ke baad: **Issue** = asal wajah jiski wajah se woh kaam nahi hua / Live nahi mili.

---

## 1. Wrong idea of success (Live URL)

- Agent 2 only keeps a **Live URL** when the published page on the *third-party site* contains your **Backlink URL** as a real link.
- People confuse:
  - **Backlink URL** (`roshan.af`) = link *inside* content  
  - **Live URL** = address of the post/listing *on that site*  
  - **Local files** (`data/jobs/.../agent2-report.md`) = memory only, not the public page  
- If Live is empty, it often means verify failed — not that “save path is broken.”

**Issue:** Team ne “file save / report” ko success samajh liya; Agent sirf **verify-pass** hone par Live rakhta hai. Jab page pe backlink link nahi milta (ya publish hi nahi hua), Live blank rehti hai — bug nahi, gate fail.

---

## 2. Local demo vs genuine site

- With **demo checked**, Live becomes `localhost:8000/demo/...` — looks like success but is **not** a real third-party backlink.
- With demo off, many runs still end with **0 verified backlinks** because real sites were skipped, cancelled, or never published correctly.

**Issue:** Demo path **local fake pages** pe chalaya gaya tha, isliye Live genuine site ki nahi thi. Demo off hone ke baad bhi real sites pe publish complete nahi hua, isliye count 0 raha.

---

## 3. Assisted Selenium has no real “brain”

- Current flow is a **fixed checklist**, not vision/AI choosing the next click:
  1. Try playbook (few sites only)  
  2. Open homepage  
  3. Guess email/password fields  
  4. Guess title/body or listing fields  
  5. Guess a Publish/Submit button  
  6. If fail → Remote Screen  
- It does **not** understand “now I need Sign up” vs “Add business” vs “Claim listing.”
- First matching CSS/XPath wins — often the **wrong** field or button (e.g. search box → junk URL with “test”).

**Issue:** Agent page **padh kar next step decide nahi karta**; sirf pehla matching input/button pakadta hai. Isliye galat box (search) / galat button pe click → publish fail → Live nahi.

---

## 4. No per-site recipe (except a few)

- Free + not-Cloudflare only means “worth trying,” **not** “we know how to publish.”
- Without a **recipe** (exact URLs, fields, buttons), almost every unknown site falls to Remote Screen or Fail.
- Early API playbooks (Telegraph/Rentry) help a few blogs; product direction is **browser recipes without user API keys** — those are mostly **not built yet** for the top-500 listing list.

**Issue:** Eligibility filter (free/non-CF) ke paas **publish steps nahi** hote. Recipe/playbook missing hone se Agent ko pata hi nahi “kahan signup, kaunsa form” — isliye auto publish nahi chalta.

---

## 5. Remote Screen / noVNC failures

- Black screen / broken icons: nginx `proxy_pass` with variables did not strip `/novnc/`, so CSS/JS returned HTML instead of assets.
- WebSocket path must be under `/novnc/websockify` or connect hangs on “Connecting…”.
- Even when noVNC works, user may still see empty Selenium wallpaper if **no active job session**, or a junk page if automation landed wrong.
- Human path fails when user clicks **Skip**, **Cancel**, or **Done** on homepage/search (not the published page).

**Issue:**  
1) Proxy galat tha → UI/assets load nahi hue → human help screen use nahi ho saki.  
2) WebSocket path galat → VNC connect nahi hua.  
3) Session/page galat + Done/Skip galat jagah → published Live capture hi nahi hui.

---

## 6. Bad / junk pages treated as “done”

- Automation often lands on **search**, **case-study**, **login**, or **home**.
- Verify then fails: `Target URL not found as a link on the live page`.
- Agent correctly **rejects** those as Live — result looks like “no Live link” even though a URL was opened.

**Issue:** Browser kisi **published post/listing** pe nahi tha; pe backlink dikhta hi nahi. Verify ne Live reject kar di — isliye report mein Live empty / Failed dikha.

---

## 7. Misclassified sites (Agent 1 → Agent 2)

- Directories (e.g. **2findlocal**) appear under Blog Posting.
- Agent tries “blog publish” on a search/directory UI → fails or needs heavy manual help.
- Dual types (blog + listing) without a recipe doubles failed attempts on the same bad fit.

**Issue:** Site ko galat bucket (blog) mila jabki woh directory/search hai. Blog-wale steps us UI pe exist nahi karte — isliye automation fail / Skip.

---

## 8. Account / CAPTCHA / login walls

- Many high-DA listing sites need Google/Apple login, phone, or visible CAPTCHA.
- Design forbids captcha-solving services; Remote Screen is the human gate — if the human does not finish, Live stays empty.
- Offpage-runner often **skips** blocked_challenge; dashboard Agent 2 **waits** — jobs stall or get cancelled.

**Issue:** Bot aage nahi badh sakta (policy + wall). Human Remote Screen pe complete nahi karta / cancel → account/publish adhoora → Live nahi milti.

---

## 9. Job / process failures in real runs

Examples from your jobs:

- **Skip** on 2findlocal → no Live.  
- **Cancel** while Waiting for user → no Live.  
- WordPress.com / GitHub: could not capture published post URL.  
- 2findlocal search URL + beehiiv case-study: backlink not on page → Failed.  
- Only “success” with demo → localhost Live.

**Issue:** Har case mein **published + verified** page missing thi — Skip/Cancel ne flow kaat diya, ya galat URL pe Done hua, ya sirf demo path succeed hua. Isliye genuine Live zero / localhost.

---

## 10. Brownbook pilot — wired; Live still needs human email gate

- Site: **brownbook.net** (free listing, claimed dofollow).
- Wrong URL `/business/add` → **404**; correct = `/add-business` (fixed in recipe + playbook).
- Step 1+2 selectors mapped (`name=` / placeholder — not React `#_R_*`).
- Agent 2 playbook: `publish_playbooks/brownbook.py` → fills form → `human_gate` for reCAPTCHA + email.
- Listing was submitted in learn run; **public Live blocked until email verify** then open `/business/{id}/{slug}`.
- Files: `recipes/brownbook/recipe.json`, `recipe.md`, Selenium/Playwright replay scripts.

**Issue (remaining):**  
1) Email verify + CAPTCHA = human on Remote Screen (no IMAP yet).  
2) Done on `/add-business`/home still fails Live capture (junk-path guard + listing-link finder added).  
3) Until verify link clicked + public page open → Live empty (expected gate, not missing playbook).

---

## 11. Product / architecture gaps

- Agent 2 ≠ offpage-runner: dashboard uses generic Selenium + optional Remote Screen; runner design is probe → recipe → replay (engine largely unfinished).
- Obscura was used for Agent 1 research; turned **off** in favor of Chrome/httpx — does not fix Agent 2 publish.
- “Universal playbook for all URLs” is **not viable**; expecting all ~500 listings to auto-succeed without recipes will keep failing.
- Multi-client `{brand.*}` replay needs stable recipes first — not available at scale yet.

**Issue:** Jo architecture chahiye (learn → recipe → replay) **implement / complete nahi**; dashboard abhi bhi generic guess pe depend hai. Isliye scale pe Agent 2 “khud sab publish” promise poora nahi kar sakta.

---

## 12. Tooling / environment friction

- Personal Chrome remote-debug for Cursor was not the main path (port 9222 had been Obscura).
- Learn uses Cursor browser / Computer Use; replay must later run in Docker Selenium — **two environments**, recipes must be retested.
- Open actions / timeouts leave sites in Waiting for user with no Live.

**Issue:** Learn aur replay **alag Chrome** pe; personal debug Obscura se occupied tha. Timeout/waiting pe job hang → Live save step tak pahunchte hi nahi.

---

# Summary (short)

1. **Live empty** = verify/publish complete nahi — Issue: backlink wala published page missing.  
2. **Demo / localhost** ≠ real — Issue: demo path / real publish fail.  
3. **Selenium guess** fail — Issue: koi smart next-step / recipe nahi.  
4. **Recipes missing** — Issue: free/non-CF ≠ how-to-publish.  
5. **Junk pages** — Issue: search/home pe Done, verify reject.  
6. **Wrong type** — Issue: directory ko blog treat kiya.  
7. **CAPTCHA / Skip / Cancel** — Issue: human wall clear nahi / flow kaat diya.  
8. **noVNC** — Issue: proxy/WS galat → help screen nahi chali.  
9. **Brownbook** — Issue: CAPTCHA/email human gate; Live after public `/business/…` + verify.  
10. **Scale** — Issue: grow one recipe at a time; universal agent possible nahi.

---

*Related: `prb.md`, `plan1.md`, `recipes/brownbook/recipe.md`.*
