"""Run Agent 1 (sample) then Agent 2 listing pilot (Brownbook first, demo OFF)."""
from __future__ import annotations

import json
import time
import uuid
import urllib.error
import urllib.request
from pathlib import Path

BASE = "http://localhost:8000"
ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data" / "samples" / "agent1-sample.csv"
OUT = ROOT / "data" / "_last_run.json"


def http_json(method: str, url: str, *, data: bytes | None = None, headers: dict | None = None, timeout: int = 120):
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", errors="replace")
            return r.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(body) if body else {"detail": str(e)}
        except json.JSONDecodeError:
            parsed = {"detail": body or str(e)}
        return e.code, parsed


def upload_agent1() -> dict:
    boundary = "----Boundary" + uuid.uuid4().hex
    file_bytes = SAMPLE.read_bytes()
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="files"; filename="{SAMPLE.name}"\r\n'
        f"Content-Type: text/csv\r\n\r\n"
    ).encode() + file_bytes + f"\r\n--{boundary}--\r\n".encode()
    code, out = http_json(
        "POST",
        f"{BASE}/api/agent1/upload",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    if code >= 400:
        raise SystemExit(f"Agent 1 upload failed ({code}): {out}")
    return out


def wait_job(job_id: str, *, label: str, timeout_sec: int = 600) -> dict:
    end = time.time() + timeout_sec
    last = {}
    while time.time() < end:
        code, job = http_json("GET", f"{BASE}/api/jobs/{job_id}")
        if code >= 400:
            raise SystemExit(f"{label} poll failed ({code}): {job}")
        last = job
        status = (job.get("status") or "").lower()
        msg = job.get("message") or ""
        print(f"[{label}] {status}: {msg}", flush=True)
        if status in {"completed", "failed", "cancelled", "skipped"}:
            return job
        if label == "Agent2" and status == "waiting_for_user":
            action = job.get("open_action") or {}
            print(
                f"[Agent2] HUMAN NEEDED reason={action.get('reason')} "
                f"id={action.get('id')} — open Remote Screen at {BASE}",
                flush=True,
            )
            # Do NOT auto-skip Brownbook CAPTCHA/email — wait for human
        time.sleep(4)
    raise SystemExit(f"{label} timed out. last={last}")


def load_profile() -> dict:
    """Use saved User Profile (password from API) — no plaintext in this file."""
    code, rows = http_json("GET", f"{BASE}/api/agent2/user-profiles")
    if code >= 400 or not isinstance(rows, list) or not rows:
        raise SystemExit(f"No user profiles ({code}): {rows}")
    # Prefer Roshan / Anushka profile
    pick = None
    for r in rows:
        if "roshan" in (r.get("target_url") or "").lower() or "anushka" in (r.get("email") or "").lower():
            pick = r
            break
    pick = pick or rows[0]
    pid = pick.get("id")
    code2, full = http_json("GET", f"{BASE}/api/agent2/user-profiles/{pid}")
    if code2 >= 400:
        raise SystemExit(f"Profile fetch failed ({code2}): {full}")
    return full


def start_agent2(agent1_job_id: str) -> dict:
    # Listing lane so Brownbook playbook is included (Bucket A first).
    # Demo OFF. Range 1–1 = first playbook-ready listing (Brownbook).
    prof = load_profile()
    password = (prof.get("password") or "").strip()
    if len(password) < 8:
        raise SystemExit("Profile password missing/too short — set it in dashboard User Profiles")
    payload = {
        "agent1_job_id": agent1_job_id,
        "email": (prof.get("email") or "").strip(),
        "password": password,
        "full_name": (prof.get("full_name") or "User").strip(),
        "product_name": (prof.get("product_name") or prof.get("business_name") or "Roshan").strip(),
        "target_url": (prof.get("target_url") or prof.get("website") or "https://www.roshan.af/").strip(),
        "anchor": (prof.get("anchor") or "Roshan").strip(),
        "keywords": (prof.get("keywords") or "telecom").strip(),
        "business_name": (prof.get("business_name") or prof.get("product_name") or "Roshan").strip(),
        "phone": (prof.get("phone") or "").strip(),
        "city": (prof.get("city") or "Kabul").strip(),
        "country": (prof.get("country") or "Afghanistan").strip(),
        "address": (prof.get("address") or "").strip(),
        "pin": (prof.get("pin") or "").strip(),
        "category": (prof.get("category") or "cellular").strip() or "cellular",
        "criteria": "listing",
        "range_from": 1,
        "range_to": 1,
        "all_sites": False,
        "include_demo_sites": False,
    }
    body = json.dumps(payload).encode()
    code, out = http_json(
        "POST",
        f"{BASE}/api/agent2/start",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    if code >= 400:
        raise SystemExit(f"Agent 2 start failed ({code}): {out}")
    return out


def main() -> None:
    if not SAMPLE.is_file():
        raise SystemExit(f"Missing sample: {SAMPLE}")

    code, _ = http_json("GET", f"{BASE}/api/jobs", timeout=10)
    print(f"API OK HTTP {code}", flush=True)

    print("Starting Agent 1…", flush=True)
    a1 = upload_agent1()
    a1_id = a1.get("id")
    print(f"Agent 1 job: {a1_id}", flush=True)
    a1_done = wait_job(str(a1_id), label="Agent1", timeout_sec=400)
    if (a1_done.get("status") or "").lower() != "completed":
        raise SystemExit(f"Agent 1 failed: {a1_done.get('status')} {a1_done.get('error')}")

    print("Starting Agent 2 listing range 1–1 (Brownbook, demo OFF)…", flush=True)
    a2 = start_agent2(str(a1_id))
    a2_id = a2.get("id")
    print(f"Agent 2 job: {a2_id}", flush=True)
    # Long wait — human may need Remote Screen for CAPTCHA/email
    a2_done = wait_job(str(a2_id), label="Agent2", timeout_sec=1800)

    sites = (a2_done.get("result") or {}).get("sites") or []
    summary = {
        "agent1": {"id": a1_id, "status": a1_done.get("status"), "message": a1_done.get("message")},
        "agent2": {
            "id": a2_id,
            "status": a2_done.get("status"),
            "message": a2_done.get("message"),
            "open_action": a2_done.get("open_action"),
            "created_links": (a2_done.get("result") or {}).get("created_links"),
            "sites": [
                {
                    "site_name": s.get("site_name"),
                    "url": s.get("url"),
                    "bucket": s.get("bucket"),
                    "live_url": s.get("live_url"),
                    "backlink_status": s.get("backlink_status"),
                    "error": s.get("error"),
                    "placements": s.get("placements"),
                }
                for s in sites
            ],
        },
    }
    OUT.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)
    print(f"Saved: {OUT}", flush=True)
    print(f"Dashboard: {BASE}  Remote Screen when Action Needed.", flush=True)


if __name__ == "__main__":
    main()
