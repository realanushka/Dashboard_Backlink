"""Skip stuck job, restart worker, run Brownbook (1 site) + Telegraph Live proof."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

BASE = "http://localhost:8000"
A1 = "ef3d4125-1ee9-46ca-8798-7537cc205453"


def http_json(method: str, url: str, *, data: dict | None = None, timeout: int = 60):
    body = None if data is None else json.dumps(data).encode()
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", errors="replace")
            return r.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")
        try:
            return e.code, json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            return e.code, {"detail": raw}


def profile() -> dict:
    _, rows = http_json("GET", f"{BASE}/api/agent2/user-profiles")
    pick = next((r for r in rows if "anushka" in (r.get("email") or "").lower()), rows[0])
    _, full = http_json("GET", f"{BASE}/api/agent2/user-profiles/{pick['id']}")
    return full


def skip_open(job_id: str) -> None:
    code, job = http_json("GET", f"{BASE}/api/jobs/{job_id}")
    if code >= 400:
        return
    action = job.get("open_action") or {}
    aid = action.get("id")
    if not aid:
        return
    c, out = http_json("POST", f"{BASE}/api/actions/{aid}/submit", data={"decision": "skip", "values": {}})
    print(f"skip {aid}: {c} {out}", flush=True)


def start(*, criteria: str, range_to: int, label: str) -> str:
    p = profile()
    password = (p.get("password") or "").strip()
    payload = {
        "agent1_job_id": A1,
        "email": p["email"],
        "password": password,
        "full_name": p.get("full_name") or "User",
        "product_name": p.get("product_name") or "Roshan",
        "target_url": p.get("target_url") or "https://www.roshan.af/",
        "anchor": p.get("anchor") or "Roshan",
        "keywords": "telecom",
        "business_name": "Roshan",
        "phone": p.get("phone") or "+93799971333",
        "city": "Kabul",
        "country": "Afghanistan",
        "address": "Across Shahr-e-Naw Park, PD10",
        "pin": "1001",
        "category": "telephone",
        "criteria": criteria,
        "range_from": 1,
        "range_to": range_to,
        "all_sites": False,
        "include_demo_sites": False,
    }
    code, out = http_json("POST", f"{BASE}/api/agent2/start", data=payload)
    print(f"{label} start: {code} id={out.get('id')} status={out.get('status')}", flush=True)
    if code >= 400:
        raise SystemExit(out)
    return str(out["id"])


def wait(job_id: str, *, label: str, timeout: int = 300) -> dict:
    end = time.time() + timeout
    last = {}
    while time.time() < end:
        _, job = http_json("GET", f"{BASE}/api/jobs/{job_id}")
        last = job
        st = (job.get("status") or "").lower()
        print(f"[{label}] {st}: {job.get('message')}", flush=True)
        if st == "waiting_for_user":
            a = job.get("open_action") or {}
            print(
                f"[{label}] Remote Screen: {BASE}{a.get('screen_path')} "
                f"url={(job.get('progress') or {}).get('current_url')}",
                flush=True,
            )
            return job
        if st in {"completed", "failed", "cancelled", "skipped"}:
            return job
        time.sleep(4)
    return last


def main() -> None:
    skip_open("11cd2c89-820c-4fc7-be64-aa5e0fac1316")

    # 1) Genuine Live proof without CAPTCHA — Telegraph (blog playbook)
    blog_id = start(criteria="blog", range_to=1, label="Telegraph")
    blog = wait(blog_id, label="Telegraph", timeout=180)
    links = (blog.get("result") or {}).get("created_links") or []
    print("Telegraph links:", json.dumps(links, indent=2), flush=True)

    # 2) Brownbook — account + listing (may need Remote Screen for CAPTCHA)
    bb_id = start(criteria="listing", range_to=1, label="Brownbook")
    bb = wait(bb_id, label="Brownbook", timeout=240)
    print(
        json.dumps(
            {
                "telegraph_job": blog_id,
                "telegraph_status": blog.get("status"),
                "telegraph_links": links,
                "brownbook_job": bb_id,
                "brownbook_status": bb.get("status"),
                "brownbook_message": bb.get("message"),
                "brownbook_url": (bb.get("progress") or {}).get("current_url"),
                "screen_path": (bb.get("open_action") or {}).get("screen_path"),
                "dashboard": BASE,
            },
            indent=2,
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
