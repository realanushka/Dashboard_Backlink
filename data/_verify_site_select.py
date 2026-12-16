import json
import urllib.request

BASE = "http://localhost:8000"
A1 = "f9380cdf-f813-4f0f-a7db-8e52d0413acb"

for crit in ("blog", "listing"):
    url = (
        f"{BASE}/api/agent2/source-jobs/{A1}/sites"
        f"?criteria={crit}&range_from=1&range_to=1&all_sites=false"
    )
    d = json.load(urllib.request.urlopen(url))
    names = []
    for key in ("blog", "listing", "website"):
        for s in d.get(key) or []:
            names.append(
                {
                    "lane": key,
                    "name": s.get("site_name"),
                    "url": s.get("url"),
                    "source": s.get("source"),
                    "ready": s.get("automation_ready"),
                }
            )
    print(crit, "total=", d.get("total"), "rows=", names)
