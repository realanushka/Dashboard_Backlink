"""Upload brownbook-only.csv → Agent 1 → Agent 2 listing 1–1 (demo off)."""
from __future__ import annotations

import json
import time
import uuid
import urllib.error
import urllib.request
from pathlib import Path

BASE = "http://localhost:8000"
ROOT = Path(__file__).resolve().parents[1]
CSV = ROOT / "data" / "samples" / "brownbook-only.csv"
OUT = ROOT / "data" / "_last_brownbook_run.json"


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


def skip_waiting_agent2() -> None:
    code, jobs = http_json("GET", f"{BASE}/api/jobs?limit=20")
    if code >= 400 or not isinstance(jobs, list):
        return
    for j in jobs:
        if j.get("agent") != "agent2":
            continue
        if (j.get("status") or "").lower() != "waiting_for_user":
            continue
        a = j.get("open_action") or {}
        aid = a.get("id")
        if not aid:
            continue
        c, out = http_json(
            "POST",
            f"{BASE}/api/actions/{aid}/submit",
            data=json.dumps({"decision": "skip", "values": {}}).encode(),
            headers={"Content-Type": "application/json"},
        )
        print(f"skipped old action {aid}: {c}", flush=True)


def upload_agent1() -> dict:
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
        raise SystemExit(f"Agent1 upload failed: {code} {out}")
    return out


def wait_job(job_id: str, *, label: str, timeout_sec: int = 400) -> dict:
    end = time.time() + timeout_sec
    last = {}
    while time.time() < end:
        code, job = http_json("GET", f"{BASE}/api/jobs/{job_id}")
        if code >= 400:
            raise SystemExit(f"{label} poll failed: {job}")
        last = job
        st = (job.get("status") or "").lower()
        print(f"[{label}] {st}: {job.get('message')}", flush=True)
        if st == "waiting_for_user":
            a = job.get("open_action") or {}
            print(
                f"\n>>> Remote Screen: {BASE}{a.get('screen_path')}\n"
                f">>> Chrome URL: {(job.get('progress') or {}).get('current_url')}\n"
                f">>> Finish CAPTCHA/email, open public /business/… page, click Done.\n",
                flush=True,
            )
            return job
        if st in {"completed", "failed", "cancelled", "skipped"}:
            return job
        time.sleep(3)
    raise SystemExit(f"{label} timeout: {last}")


def profile() -> dict:
    _, rows = http_json("GET", f"{BASE}/api/agent2/user-profiles")
    pick = next((r for r in rows if "anushka" in (r.get("email") or "").lower()), rows[0])
    _, full = http_json("GET", f"{BASE}/api/agent2/user-profiles/{pick['id']}")
    return full


def start_agent2(a1_id: str) -> dict:
    p = profile()
    password = (p.get("password") or "").strip()
    if len(password) < 8:
        raise SystemExit("Set password on User Profile in dashboard first")
    payload = {
        "agent1_job_id": a1_id,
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
        "criteria": "listing",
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
        raise SystemExit(f"Agent2 start failed: {code} {out}")
    return out


def main() -> None:
    if not CSV.is_file():
        raise SystemExit(f"Missing {CSV}")
    print(f"CSV: {CSV}", flush=True)
    skip_waiting_agent2()

    print("Starting Agent 1 (brownbook-only.csv)…", flush=True)
    a1 = upload_agent1()
    a1_id = a1["id"]
    print(f"Agent 1 job: {a1_id}", flush=True)
    a1_done = wait_job(a1_id, label="Agent1", timeout_sec=300)
    if (a1_done.get("status") or "").lower() != "completed":
        raise SystemExit(f"Agent1 not completed: {a1_done.get('status')} {a1_done.get('error')}")

    print("Starting Agent 2 listing 1–1 (Brownbook only, demo OFF)…", flush=True)
    a2 = start_agent2(a1_id)
    a2_id = a2["id"]
    print(f"Agent 2 job: {a2_id}", flush=True)
    a2_done = wait_job(a2_id, label="Agent2", timeout_sec=300)

    summary = {
        "csv": str(CSV),
        "how_to_ui": {
            "agent1_upload": "data/samples/brownbook-only.csv",
            "agent2_criteria": "listing",
            "agent2_range": "1 to 1",
            "demo": "OFF / unchecked",
        },
        "agent1": {"id": a1_id, "status": a1_done.get("status"), "message": a1_done.get("message")},
        "agent2": {
            "id": a2_id,
            "status": a2_done.get("status"),
            "message": a2_done.get("message"),
            "current_url": (a2_done.get("progress") or {}).get("current_url"),
            "screen_path": (a2_done.get("open_action") or {}).get("screen_path"),
            "sites": (a2_done.get("result") or {}).get("sites"),
        },
        "dashboard": BASE,
    }
    OUT.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)
    print(f"Saved: {OUT}", flush=True)


if __name__ == "__main__":
    main()
