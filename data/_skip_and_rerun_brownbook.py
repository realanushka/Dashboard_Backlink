"""Skip open Action Needed, then start fresh Brownbook Agent2 (listing 1–1)."""
from __future__ import annotations

import json
import urllib.error
import urllib.request

BASE = "http://localhost:8000"
A1 = "ef3d4125-1ee9-46ca-8798-7537cc205453"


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
    for jid in (
        "11cd2c89-820c-4fc7-be64-aa5e0fac1316",
        "8f8e703e-f8e9-46da-93df-39b15f0785f5",
    ):
        code, job = http_json("GET", f"{BASE}/api/jobs/{jid}")
        action = (job or {}).get("open_action") or {}
        aid = action.get("id")
        if aid:
            c2, out = http_json(
                "POST",
                f"{BASE}/api/actions/{aid}/submit",
                data={"decision": "skip", "values": {}},
            )
            print(f"skip {jid} action {aid}: {c2} {out}", flush=True)
        else:
            print(f"{jid} status={(job or {}).get('status')} no open action", flush=True)

    code, rows = http_json("GET", f"{BASE}/api/agent2/user-profiles")
    pick = next((r for r in rows if "anushka" in (r.get("email") or "").lower()), rows[0])
    _, full = http_json("GET", f"{BASE}/api/agent2/user-profiles/{pick['id']}")
    password = (full.get("password") or "").strip()
    payload = {
        "agent1_job_id": A1,
        "email": full["email"],
        "password": password,
        "full_name": full.get("full_name") or "User",
        "product_name": full.get("product_name") or "Roshan",
        "target_url": full.get("target_url") or "https://www.roshan.af/",
        "anchor": full.get("anchor") or "Roshan",
        "keywords": "telecom",
        "business_name": full.get("business_name") or full.get("product_name") or "Roshan",
        "phone": full.get("phone") or "",
        "city": full.get("city") or "Kabul",
        "country": full.get("country") or "India",
        "address": full.get("address") or "",
        "pin": full.get("pin") or "",
        "category": "telephone",
        "criteria": "listing",
        "range_from": 1,
        "range_to": 1,
        "all_sites": False,
        "include_demo_sites": False,
    }
    code, out = http_json("POST", f"{BASE}/api/agent2/start", data=payload)
    print(f"agent2 start: {code} id={out.get('id')} status={out.get('status')}", flush=True)
    open(r"d:\Market\dashboard\data\_last_a2_id.txt", "w", encoding="utf-8").write(out.get("id") or "")


if __name__ == "__main__":
    main()
