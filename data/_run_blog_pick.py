"""Agent 1 (blog-pick CSV) → Agent 2 blog 1–1 → print Live URL."""
from __future__ import annotations

import json
import time
import uuid
import urllib.error
import urllib.request
from pathlib import Path

BASE = "http://localhost:8000"
CSV = Path(__file__).resolve().parents[1] / "data" / "samples" / "blog-pick-rentry.csv"
OUT = Path(__file__).resolve().parents[1] / "data" / "_last_blog_pick.json"


def http_json(method: str, url: str, *, data: bytes | None = None, headers: dict | None = None, timeout: int = 120):
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", errors="replace")
            return r.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        try:
            return e.code, json.loads(body) if body else {}
        except json.JSONDecodeError:
            return e.code, {"detail": body or str(e)}


def upload() -> dict:
    boundary = "----Boundary" + uuid.uuid4().hex
    file_bytes = CSV.read_bytes()
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="files"; filename="{CSV.name}"\r\n'
        f"Content-Type: text/csv\r\n\r\n"
    ).encode() + file_bytes + f"\r\n--{boundary}--\r\n".encode()
    code, out = http_json(
        "POST",
        f"{BASE}/api/agent1/upload",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    if code >= 400:
        raise SystemExit(f"upload failed {code}: {out}")
    return out


def wait(job_id: str, label: str, timeout: int = 400) -> dict:
    end = time.time() + timeout
    last = {}
    while time.time() < end:
        _, job = http_json("GET", f"{BASE}/api/jobs/{job_id}")
        last = job
        st = (job.get("status") or "").lower()
        print(f"[{label}] {st}: {job.get('message')}", flush=True)
        if st in {"completed", "failed", "cancelled", "skipped"}:
            return job
        if st == "waiting_for_user":
            return job
        time.sleep(3)
    raise SystemExit(f"timeout {label}: {last}")


def profile() -> dict:
    _, rows = http_json("GET", f"{BASE}/api/agent2/user-profiles")
    pick = next((r for r in rows if "anushka" in (r.get("email") or "").lower()), rows[0])
    _, full = http_json("GET", f"{BASE}/api/agent2/user-profiles/{pick['id']}")
    return full


def start_a2(a1: str) -> dict:
    p = profile()
    payload = {
        "agent1_job_id": a1,
        "email": p["email"],
        "password": p["password"],
        "full_name": p.get("full_name") or "User",
        "product_name": p.get("product_name") or "Roshan",
        "target_url": p.get("target_url") or "https://www.roshan.af/",
        "anchor": p.get("anchor") or "Roshan",
        "keywords": "telecom",
        "criteria": "blog",
        "range_from": 1,
        "range_to": 1,
        "all_sites": False,
        "include_demo_sites": False,
    }
    code, out = http_json(
        "POST",
        f"{BASE}/api/agent2/start",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    if code >= 400:
        raise SystemExit(f"agent2 failed {code}: {out}")
    return out


def main() -> None:
    print(f"Pick: Rentry from blog-posting-urls.csv → {CSV}", flush=True)
    a1 = upload()
    a1_id = a1["id"]
    print(f"Agent1 {a1_id}", flush=True)
    a1_done = wait(a1_id, "Agent1")
    if (a1_done.get("status") or "").lower() != "completed":
        raise SystemExit(f"Agent1 not completed: {a1_done}")

    a2 = start_a2(a1_id)
    a2_id = a2["id"]
    print(f"Agent2 {a2_id}", flush=True)
    a2_done = wait(a2_id, "Agent2", timeout=300)
    links = (a2_done.get("result") or {}).get("created_links") or []
    sites = (a2_done.get("result") or {}).get("sites") or []
    summary = {
        "picked": "Rentry https://rentry.co/",
        "from_list": "blog-posting-urls.csv (row 1 playbook-ready)",
        "agent1": a1_id,
        "agent2": a2_id,
        "status": a2_done.get("status"),
        "message": a2_done.get("message"),
        "created_links": links,
        "sites": [
            {
                "site_name": s.get("site_name"),
                "live_url": s.get("live_url"),
                "backlink_status": s.get("backlink_status"),
                "error": s.get("error"),
                "placements": s.get("placements"),
            }
            for s in sites
        ],
    }
    OUT.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)
    if links:
        print("\nLIVE URL:", links[0].get("live_url"), flush=True)
        print("BACKLINK:", links[0].get("target_url"), flush=True)


if __name__ == "__main__":
    main()
