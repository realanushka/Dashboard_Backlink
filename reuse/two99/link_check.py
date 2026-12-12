# dashboard reuse copy — Copied from Two99/link_check.py for Agent 1 homepage checks. Original unchanged.
"""Link checker for table sites in backlink tracker.
- Reads work/sections.json (from parse_sections.py), fills missing URLs, normalises domains.
- Checks every URL (15s timeout, browser UA, follows redirects, parallel).
- Resumable: rows already in link-check-results.csv are skipped.
Only GET of public homepages. No forms, no login.
"""
import csv, json, os, re, ssl, sys, urllib.request, urllib.error, socket
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urlparse

OUT = "link-check-results.csv"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
TIMEOUT = 15

# Official homepages for rows that had no URL (Industry-specific directories)
FILL = {
    "Avvo": "https://www.avvo.com", "FindLaw": "https://www.findlaw.com",
    "Justia": "https://www.justia.com", "Lawyers.com": "https://www.lawyers.com",
    "Martindale-Hubbell": "https://www.martindale.com", "Healthgrades": "https://www.healthgrades.com",
    "Zocdoc": "https://www.zocdoc.com", "Vitals": "https://www.vitals.com",
    "WebMD provider directory": "https://doctor.webmd.com", "RateMDs": "https://www.ratemds.com",
    "HomeAdvisor": "https://www.homeadvisor.com", "Houzz": "https://www.houzz.com",
    "Porch": "https://porch.com", "BuildZoom": "https://www.buildzoom.com",
    "TripAdvisor": "https://www.tripadvisor.com", "OpenTable": "https://www.opentable.com",
    "MenuPages": "https://menupages.com", "Zillow": "https://www.zillow.com",
    "Realtor.com": "https://www.realtor.com", "Redfin": "https://www.redfin.com",
    "Trulia": "https://www.trulia.com", "Cars.com": "https://www.cars.com",
    "AutoTrader": "https://www.autotrader.com", "DealerRater": "https://www.dealerrater.com",
    "CarGurus": "https://www.cargurus.com", "Booking.com": "https://www.booking.com",
    "Hotels.com": "https://www.hotels.com", "Expedia": "https://www.expedia.com",
    "NerdWallet": "https://www.nerdwallet.com", "Bankrate": "https://www.bankrate.com",
    "WalletHub": "https://wallethub.com", "SmartAsset": "https://smartasset.com",
}

def norm(site, raw):
    raw = (raw or "").strip()
    if not raw:
        return FILL.get(site, "Not found")
    if not re.match(r"^https?://", raw):
        raw = "https://" + raw
    return raw

BOT_MARKERS = ["captcha", "cf-chl", "just a moment", "challenge-platform", "attention required",
               "access denied", "are you a robot", "px-captcha", "datadome", "verify you are human"]
SIGNALS = {
    "blog": r"\bblog\b|write a post|start writing|publish your|create a blog",
    "signup": r"sign ?up|register|create (an |your )?account|join (now|free)|get started",
    "site_builder": r"website builder|build (a|your) (website|site)|create (a|your) (website|site|page)|landing page",
    "listing": r"add (your )?(business|listing|company)|list your (business|company|product)|claim (your )?(business|listing|profile)|submit (your )?(site|product|tool|startup)|free listing",
    "upload": r"\bupload\b",
}

def check(url):
    ctx = ssl.create_default_context()
    req = urllib.request.Request(url, headers={"User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9"})
    res = {"code": "", "final_url": "", "status": "", "error": "", "title": "", "signals": ""}
    try:
        r = None
        for attempt in range(2):  # one retry for timeouts
            try:
                r = urllib.request.urlopen(req, timeout=TIMEOUT, context=ctx)
                break
            except urllib.error.HTTPError:
                raise
            except (ssl.SSLError, urllib.error.URLError) as e:
                reason = str(getattr(e, "reason", e))
                if "CERTIFICATE" in reason or isinstance(e, ssl.SSLError):
                    # local Windows cert store may lack the chain; retry without verify
                    ctx = ssl._create_unverified_context()
                    res["error"] = "SSL cert not verified locally"
                elif "timed out" in reason and attempt == 0:
                    continue
                else:
                    raise
            except (socket.timeout, TimeoutError):
                if attempt == 0:
                    continue
                raise
        if r is None:
            r = urllib.request.urlopen(req, timeout=TIMEOUT, context=ctx)
        code = r.getcode(); final = r.geturl()
        body = r.read(400000).decode("utf-8", "ignore")
        res["code"] = code; res["final_url"] = final
        low = body.lower()
        m = re.search(r"<title[^>]*>(.*?)</title>", body, re.S | re.I)
        res["title"] = re.sub(r"\s+", " ", m.group(1)).strip()[:120] if m else ""
        res["signals"] = ";".join(k for k, p in SIGNALS.items() if re.search(p, low))
        tl = res["title"].lower()
        challenge = any(t in tl for t in ["just a moment", "attention required", "access denied",
                                           "security check", "verify", "captcha", "are you human", "robot"])
        if challenge or (len(low) < 8000 and any(b in low for b in BOT_MARKERS)):
            res["status"] = "Bot check"
        elif same_site(url, final):
            res["status"] = "Working"
        else:
            res["status"] = "Redirect"
    except urllib.error.HTTPError as e:
        res["code"] = e.code
        res["final_url"] = e.geturl() or ""
        if res["final_url"] and host(res["final_url"]) != host(url) and not host(res["final_url"]).endswith("." + host(url)):
            res["status"] = "Redirect"
        elif e.code in (401, 403, 429, 503, 202):
            res["status"] = "Bot check"
        elif e.code in (404, 410):
            res["status"] = "Dead"
        else:
            res["status"] = "Dead" if e.code >= 500 else "Bot check"
        res["error"] = f"HTTP {e.code}"
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError, ValueError) as e:
        res["status"] = "Dead"
        res["error"] = (type(e).__name__ + ": " + str(getattr(e, "reason", e)))[:150]
    except Exception as e:
        res["status"] = "Dead"; res["error"] = (type(e).__name__ + ": " + str(e))[:150]
    return res

def host(u):
    h = urlparse(u).netloc.lower().split(":")[0]
    return h[4:] if h.startswith("www.") else h

def same_site(a, b):
    """Same host (ignoring www), and same path when the original URL had one."""
    if host(a) != host(b):
        return False
    pa = urlparse(a).path.rstrip("/")
    return not pa or urlparse(b).path.rstrip("/").startswith(pa)

def main():
    secs = json.load(open("work/sections.json", encoding="utf-8"))
    urls = []
    for s in secs:
        if s["kind"] != "table":
            continue
        for r in s["rows"]:
            urls.append((r["site"], norm(r["site"], r["url_raw"])))
    done = {}
    if os.path.exists(OUT):
        for row in csv.DictReader(open(OUT, encoding="utf-8", newline="")):
            done[row["url"]] = row
    todo = sorted({u for _, u in urls if u != "Not found" and u not in done})
    print(f"{len(urls)} rows, {len(done)} cached, {len(todo)} to check", flush=True)
    fields = ["url", "code", "status", "final_url", "error", "title", "signals"]
    new = not os.path.exists(OUT)
    with open(OUT, "a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        if new:
            w.writeheader()
        with ThreadPoolExecutor(max_workers=24) as ex:
            futs = {ex.submit(check, u): u for u in todo}
            for n, fu in enumerate(as_completed(futs), 1):
                u = futs[fu]; r = fu.result(); r["url"] = u
                w.writerow(r); f.flush()
                if n % 25 == 0:
                    print(f"  {n}/{len(todo)}", flush=True)
    print("done")

if __name__ == "__main__":
    main()
