"""Start Agent 1 (sample CSV) then Agent 2 (demo sites) via local API."""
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


def maybe_resolve_action(job: dict) -> None:
    """Demo OTP -> Done with 123456. Real-site verification waits -> Skip (unattended run)."""
    action = job.get("open_action") or {}
    if not action or (action.get("status") or "") != "open":
        return
    action_id = action.get("id")
    if not action_id:
        return
    reason = (action.get("reason") or "").lower()
    # Only auto-complete real OTP waits. Optional otp field on verification panels
    # must NOT count as OTP (otherwise Done fires on homepage and fails verify).
    if reason == "otp":
        values = {"otp": "123456"}
        decision = "done"
        note = "auto OTP"
    else:
        values = {}
        decision = "skip"
        note = "auto skip (verification needs human UI)"
    payload = json.dumps({"decision": decision, "values": values}).encode()
    code, out = http_json(
        "POST",
        f"{BASE}/api/actions/{action_id}/submit",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    print(f"[Agent2] {note} -> HTTP {code} {out}", flush=True)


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
        if label == "Agent2" and status == "waiting_for_user":
            maybe_resolve_action(job)
        if status in {"completed", "failed", "cancelled", "skipped"}:
            return job
        time.sleep(3)
    raise SystemExit(f"{label} timed out. last={last}")


def start_agent2(agent1_job_id: str) -> dict:
    payload = {
        "agent1_job_id": agent1_job_id,
        "email": "agent2.demo@example.com",
        "password": "demopass123",
        "full_name": "Demo User",
        "product_name": "MarkGrid",
        "target_url": "https://www.roshan.af/",
        "anchor": "MarkGrid",
        "keywords": "backlinks",
        "business_name": "MarkGrid",
        "city": "Noida",
        "country": "India",
        "criteria": "blog",
        "range_from": 1,
        "range_to": 2,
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

    # Health
    code, health = http_json("GET", f"{BASE}/api/jobs", timeout=10)
    print(f"API jobs list: HTTP {code}", flush=True)

    print("Starting Agent 1…", flush=True)
    a1 = upload_agent1()
    a1_id = a1.get("id")
    print(f"Agent 1 job: {a1_id} status={a1.get('status')}", flush=True)
    a1_done = wait_job(str(a1_id), label="Agent1", timeout_sec=300)
    if (a1_done.get("status") or "").lower() != "completed":
        raise SystemExit(f"Agent 1 did not complete: {a1_done.get('status')} {a1_done.get('error')}")

    print("Starting Agent 2 (blog range 1–2 + local demos)…", flush=True)
    a2 = start_agent2(str(a1_id))
    a2_id = a2.get("id")
    print(f"Agent 2 job: {a2_id} status={a2.get('status')}", flush=True)
    a2_done = wait_job(str(a2_id), label="Agent2", timeout_sec=900)

    summary = {
        "agent1": {
            "id": a1_id,
            "status": a1_done.get("status"),
            "message": a1_done.get("message"),
        },
        "agent2": {
            "id": a2_id,
            "status": a2_done.get("status"),
            "message": a2_done.get("message"),
            "open_action": a2_done.get("open_action"),
            "created_links": (a2_done.get("result") or {}).get("created_links"),
        },
    }
    OUT.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)
    print(f"Saved: {OUT}", flush=True)


if __name__ == "__main__":
    main()
