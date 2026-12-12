# Reused code (cleaned copies)

These files were copied from sibling folders under `D:\Market`. Originals were **not** edited.

| File | From | Use in dashboard |
|---|---|---|
| `two99/link_check.py` | `Two99/` | Agent 1: public homepage check, bot-wall signals, category keyword signals |
| `two99/parse_sections.py` | `Two99/` | Agent 1: parse uploaded `.md` site tables into rows |
| `two99/build_tracker.py` | `Two99/` | Reference for building `.md` reports from check + classify |
| `two99/classify.py` | `Two99/work/` | Seed classification map (Blog / Listing / etc.) |
| `two99/sheet_criteria.py` | `Two99/work/` | Manual-review criteria overrides |
| `agent/queue_builder.py` | `Agent/agent/` | Build work queues + lane guesses from CSV rows |
| `backlink_creation/detect.py` | `backlink_creation/probe/` | Page scan helpers: SSO, captcha presence, bot-wall route |

**Not copied (on purpose):**

- `.env`, vault passwords, OAuth JSON
- Captcha-solving / fingerprint / paid proxy bypass code
- Full Obscura binary (optional external tool later)
- Full `lanes/api/` publishers (Agent 2, later steps; many need API keys)
