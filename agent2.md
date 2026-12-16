# Agent 2 — Backlink Creator (kya kar rahe hain)

Yeh document batata hai **Agent 2 ka kaam kya hai**, abhi system **kaise chal raha hai**, aur aage **kya plan** hai (recipe + Chrome, Obscura band).

---

## 1. Goal (simple)

Agent 2 ka kaam:

1. Agent 1 se mili **eligible sites** (free + not Cloudflare) uthana — Blog / Listing / Page creation.  
2. Us site pe **account** banana / login karna (jab chahiye).  
3. **Blog article** ya **business listing** publish karna.  
4. Content / listing ke andar tumhari **Backlink URL** (jaise `https://www.roshan.af/`) daalna.  
5. Publish ke baad us site ka **Live URL** pakadna (published post/listing page).  
6. Check karna ke us page pe Backlink **sach mein link** ke roop mein hai.  
7. Sirf tab Live URL **report / `live-links.md` / dashboard** mein save karna.

**Success = genuine third-party Live URL**, local demo link nahi.

---

## 2. Teen alag cheezein (confusion na ho)

| Naam | Matlab |
|---|---|
| **Backlink URL** | Tumhari site (`roshan.af`) — blog/listing ke *andar* paste |
| **Live URL** | Us third-party site pe jo page publish hua (jaise `brownbook.net/...` ya `telegra.ph/...`) |
| **Local save** | Dashboard sirf yaad rakhta hai: `data/jobs/{job-id}/agent2-report-*.md`, `data/live-links.md` — yeh public page *banata* nahi |

---

## 3. Agent 2 stack (kaun kya chalata hai)

| Piece | Role |
|---|---|
| Dashboard UI | Start job, criteria/range, Action Needed, Report, Download .md |
| API (`agent2_routes`) | Job create, download report |
| Redis + Postgres | Queue + job/action state |
| Worker (`backlink_creator.py`) | Site-by-site publish logic |
| Docker **Selenium Chrome** | Real browser window (Agent 2 publish) |
| **Remote Screen** (noVNC) | TeamViewer-jaisa view jab CAPTCHA/OTP / human chahiye |
| Recipes (`recipes/...`) | Per-site “kaise publish kare” steps (seekh rahe hain) |

**Abhi Obscura Agent 2 ke liye use nahi** — Chrome / Selenium path.  
Agent 1 research bhi ab `AGENT1_BROWSER=chrome` (httpx); Obscura band.

**OpenRouter / user API keys** se Agent 2 nahi chalana — prefer browser + recipes.

---

## 4. Job start se end tak (flow)

```text
User → Agent 2 start (Agent 1 job + blog/listing + range + profile)
     → Worker queue se job uthata hai
     → Har site ke liye:
           Blog aur/ya Listing (types allow hon to dono)
     → Pehle playbook/recipe try
     → Warna Selenium: site open → generic fill → publish guess
     → Fail / CAPTCHA → Remote Screen (human)
     → Done → current URL lo → verify backlink
     → Pass → Live save
     → Agli site
     → End: agent2-report.md + Name—Status (7/7, All/All) + live-links.md
```

### Remote Screen pe user kya kare

1. Action Needed se Remote Screen kholo.  
2. Left = real site Chrome.  
3. CAPTCHA / login / OTP (agar poochhe).  
4. Publish karo; **published page** khuli rakho (home/search nahi).  
5. Backlink page pe dikhe → **Done**.  
6. Skip = yeh site chhoro; Cancel = job band.

---

## 5. Abhi Agent 2 “kaise decide” karta hai next click

Assisted Selenium **AI vision nahi** hai. Yeh **fixed checklist** hai:

1. Domain pe playbook hai? → usse publish.  
2. `driver.get(site_url)`.  
3. Pehla dikhne wala email/password bharo.  
4. Blog: title/body guess; Listing: business/city/website guess.  
5. Pehla Publish/Submit jaisa button.  
6. URL “published” lagti hai + verify? → Live.  
7. Nahi → Remote Screen.

Isliye random directories pe aksar fail / galat page (search + “test”) hota hai.

---

## 6. Playbooks / recipes — hum kya bana rahe hain

### Short meaning
**Recipe = ek site ke liye likhi hui path:** kaunsa URL, kaunse fields, kaunsa Next, Live kaise dikhe.

### Plan (agreed)

1. **1 site pehle** (pilot): learn Chrome se.  
2. Steps **recipe** mein save (`{business_name}`, `{target_url}`, …).  
3. Baad mein **Playwright / Selenium replay**.  
4. Agent 2: recipe ho to auto; warna Skip / Remote Screen.  
5. Multi-client baad mein same recipe + alag identity.

### Pilot: Brownbook.net (site #1)

- Kyun: free listing, claimed dofollow, top-500 listing list mein.  
- Start URL: `https://www.brownbook.net/add-business` (galat `/business/add` = 404).  
- Recipe + playbook wired: Step 1+2 fill → Remote Screen (reCAPTCHA + email) → public `/business/…` → verify → Live.  
- Working ref: `plan1.md` + `recipes/brownbook/`.

### Pehle se chhote auto helpers

- Telegraph / Rentry (HTTP playbooks) — genuine Live de sakte hain; product preference **browser recipes** zyada (bina user API key).

---

## 7. Lists (Agent 2 se pehle segmentation)

Root `d:\Market\`:

| File | Content |
|---|---|
| `list-directory-listing.md` | ~1994 listings (Roshan-live excluded) |
| `list-directory-listing-top500-by-da.md` | Top 500 by DA — **isi se automation start** |
| `list-blog-posting.md` | ~315 blogs |
| `list-page-creation.md` | ~24 page builders |
| `list-segmentation-summary.md` | Counts |

Roshan ke already-live platforms in lists se hata diye gaye.

---

## 8. Reports (Agent 2 complete ke baad)

- **Download .md** → saari verified Live URLs + tables.  
- **Name — Status** → file name + `7/7` / `All/All`.  
- Shared append: `data/live-links.md`.  
- Per job: `data/jobs/{id}/agent2-report-*.md`.

---

## 9. Jo abhi theek se nahi chal raha (short)

Detail: `failure.md`, `prb.md`, `plan1.md`.

- Bucket B generic fill ab bhi aksar fail (Layer2 DOM help ke baad bhi).  
- Top-500 listing pe recipes almost missing (sirf Brownbook wired).  
- Galat site type (directory as blog) → Skip / Remote.  
- Junk URL pe Done → verify reject (junk-path guard tighter).  
- CAPTCHA / email incomplete → Live empty.  
- Demo → localhost Live (genuine nahi) — real runs pe demo **off**.

**Bottom line abhi:** Spine ready (queue, Selenium, Remote Screen, helpers, Brownbook playbook). Scale = ek-ek recipe.

---

## 10. Agla kaam (priority)

1. Brownbook Remote Screen → email verify → **genuine Live URL**.  
2. Top-500 se next 10 — ek recipe at a time.  
3. IMAP / storage_state later (not blocking site #1).  
4. Multi-client identity packs baad mein.

---

## 11. One-line memory

**Agent 2 = sites pe blog/listing + tumhara backlink → verified Live URL save.**  
**Abhi = Chrome worker + Remote Screen + thodi recipes.**  
**Target = seekho → recipe → replay → zyada Live, kam manual.**

---

*Related files: `plan1.md`, `failure.md`, `prb.md`, `README.md`, `recipes/brownbook/recipe.md`.*
