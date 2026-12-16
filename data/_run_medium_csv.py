"""Agent 1 (medium-only.csv) → Agent 2 blog 1–1 → wait for Remote Screen / Live URL."""
from __future__ import annotations

import json
import time
import uuid
import urllib.error
import urllib.request
from pathlib import Path

BASE = "http://localhost:8000"
CSV = Path(__file__).resolve().parents[1] / "data" / "samples" / "medium-only.csv"
OUT = Path(__file__).resolve().parents[1] / "data" / "_last_medium_run.json"


def http_json(method: str, url: str, *, data: bytes | None = None, headers: dict | None = None, timeout: int = 180):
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


def wait(job_id: str, label: str, timeout: int = 500) -> dict:
    end = time.time() + timeout
    last = {}
    while time.time() < end:
        _, job = http_json("GET", f"{BASE}/api/jobs/{job_id}")
        last = job
        st = (job.get("status") or "").lower()
        msg = job.get("message") or ""
        print(f"[{label}] {st}: {msg}", flush=True)
        if st in {"completed", "failed", "cancelled", "skipped"}:
            return job
        if st == "waiting_for_user":
            return job
        time.sleep(3)
    raise SystemExit(f"timeout {label}: {last}")


def profile() -> dict:
    _, rows = http_json("GET", f"{BASE}/api/agent2/user-profiles")
    if not rows:
        raise SystemExit("no user profiles")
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


def remote_hint(a2_id: str) -> str:
    return (
        f"http://localhost:8000/remote.html?job={a2_id}"
        "  (or Dashboard → Agent 2 → Remote Screen)"
    )


def main() -> None:
    print(f"CSV: {CSV}", flush=True)
    print(f"exists={CSV.exists()} bytes={CSV.stat().st_size if CSV.exists() else 0}", flush=True)

    a1 = upload()
    a1_id = a1["id"]
    print(f"Agent1 {a1_id}", flush=True)
    a1_done = wait(a1_id, "Agent1")
    if (a1_done.get("status") or "").lower() != "completed":
        raise SystemExit(f"Agent1 not completed: {a1_done}")

    sites = (a1_done.get("result") or {}).get("sites") or []
    print(f"Agent1 sites ({len(sites)}):", flush=True)
    for s in sites[:5]:
        print(
            f"  - {s.get('site_name')} {s.get('url')} cf={s.get('cloudflare_status')} "
            f"types={s.get('types') or s.get('type')}",
            flush=True,
        )

    a2 = start_a2(a1_id)
    a2_id = a2["id"]
    print(f"Agent2 {a2_id}", flush=True)
    print(f"Remote Screen: {remote_hint(a2_id)}", flush=True)
    a2_done = wait(a2_id, "Agent2", timeout=420)

    links = (a2_done.get("result") or {}).get("created_links") or []
    a2_sites = (a2_done.get("result") or {}).get("sites") or []
    summary = {
        "csv": str(CSV),
        "agent1": a1_id,
        "agent2": a2_id,
        "status": a2_done.get("status"),
        "message": a2_done.get("message"),
        "remote_screen": f"http://localhost:8000/remote.html?job={a2_id}",
        "created_links": links,
        "sites": a2_sites,
        "instruction": (
            (a2_done.get("result") or {}).get("human_instruction")
            or (a2_done.get("result") or {}).get("instruction")
        ),
    }
    OUT.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)
    st = (a2_done.get("status") or "").lower()
    if st == "waiting_for_user":
        print(
            "\n>>> Open Remote Screen, log in with YOUR Medium account, "
            "Publish the story with Backlink, leave public URL open, click Done.",
            flush=True,
        )
    elif links:
        print(f"\nLIVE: {links}", flush=True)
    else:
        print("\nNo Live URL yet — check status/message above.", flush=True)


if __name__ == "__main__":
    main()
