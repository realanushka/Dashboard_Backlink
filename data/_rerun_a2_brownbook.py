"""Cancel old action if needed, start Agent 2 listing 1–1 (Brownbook)."""
from __future__ import annotations

import json
import urllib.error
import urllib.request

BASE = "http://localhost:8000"
A1 = "ef3d4125-1ee9-46ca-8798-7537cc205453"
OLD_ACTION = "32a49b54-a9ba-4984-8cbc-3377c958c486"


def http_json(method: str, url: str, *, data: dict | None = None):
    body = None if data is None else json.dumps(data).encode()
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read().decode("utf-8", errors="replace")
            return r.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")
        try:
            return e.code, json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            return e.code, {"detail": raw}


def main() -> None:
    code, out = http_json(
        "POST",
        f"{BASE}/api/actions/{OLD_ACTION}/submit",
        data={"decision": "skip", "values": {}},
    )
    print(f"skip old action: {code} {out}", flush=True)

    code, rows = http_json("GET", f"{BASE}/api/agent2/user-profiles")
    if code >= 400 or not isinstance(rows, list) or not rows:
        raise SystemExit(f"profiles failed: {code} {rows}")
    pick = next((r for r in rows if "anushka" in (r.get("email") or "").lower()), rows[0])
    code, full = http_json("GET", f"{BASE}/api/agent2/user-profiles/{pick['id']}")
    if code >= 400:
        raise SystemExit(f"profile fetch: {code} {full}")
    password = (full.get("password") or "").strip()
    if len(password) < 8:
        raise SystemExit("profile password missing")

    payload = {
        "agent1_job_id": A1,
        "email": (full.get("email") or "").strip(),
        "password": password,
        "full_name": (full.get("full_name") or "User").strip(),
        "product_name": (full.get("product_name") or "Roshan").strip(),
        "target_url": (full.get("target_url") or "https://www.roshan.af/").strip(),
        "anchor": (full.get("anchor") or "Roshan").strip(),
        "keywords": (full.get("keywords") or "telecom").strip(),
        "business_name": (full.get("business_name") or full.get("product_name") or "Roshan").strip(),
        "phone": (full.get("phone") or "").strip(),
        "city": (full.get("city") or "Kabul").strip(),
        "country": (full.get("country") or "Afghanistan").strip(),
        "address": (full.get("address") or "").strip(),
        "pin": (full.get("pin") or "").strip(),
        "category": (full.get("category") or "cellular").strip() or "cellular",
        "criteria": "listing",
        "range_from": 1,
        "range_to": 1,
        "all_sites": False,
        "include_demo_sites": False,
    }
    code, out = http_json("POST", f"{BASE}/api/agent2/start", data=payload)
    print(f"agent2 start: {code} {out}", flush=True)
    if code >= 400:
        raise SystemExit(1)
    with open(r"d:\Market\dashboard\data\_last_a2_id.txt", "w", encoding="utf-8") as f:
        f.write(out.get("id") or "")


if __name__ == "__main__":
    main()
