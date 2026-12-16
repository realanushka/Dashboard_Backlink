"""Automation recipes (playbooks) for Agent 2 genuine-site publish."""
from __future__ import annotations

from typing import Any

from app.services.publish_playbooks.base import PublishResult, match_playbook
from app.services.publish_playbooks import telegraph as _telegraph  # noqa: F401 — register
from app.services.publish_playbooks import rentry as _rentry  # noqa: F401 — register
from app.services.publish_playbooks import brownbook as _brownbook  # noqa: F401 — register
from app.services.publish_playbooks import medium as _medium  # noqa: F401 — register
from app.services.publish_playbooks import hashnode as _hashnode  # noqa: F401 — register


def playbook_for_url(url: str, *, placement_type: str = "Blog Posting"):
    return match_playbook(url, placement_type=placement_type)


def is_automation_ready(url: str, *, placement_type: str = "Blog Posting") -> bool:
    return match_playbook(url, placement_type=placement_type) is not None


def try_playbook_publish(
    *,
    site: dict[str, Any],
    profile: dict[str, Any],
    placement_type: str,
    draft: dict[str, Any] | None = None,
    email: str = "",
    password: str = "",
    business: dict[str, Any] | None = None,
    driver=None,
) -> PublishResult:
    """
    Run the matching automation recipe if any.
    Returns PublishResult(ok=False) when no playbook or publish failed —
    caller should fall back to generic Selenium / Remote Screen.
    """
    url = (site.get("url") or "").strip()
    pb = match_playbook(url, placement_type=placement_type)
    if not pb:
        return PublishResult(ok=False, error="No automation playbook for this site")
    return pb.publish(
        site=site,
        profile=profile,
        placement_type=placement_type,
        draft=draft,
        email=email,
        password=password,
        business=business,
        driver=driver,
    )


def known_playbook_sites(*, criteria: str = "blog") -> list[dict[str, Any]]:
    """Built-in genuine sites that have a working publish playbook (always eligible)."""
    mode = (criteria or "blog").strip().lower()
    out: list[dict[str, Any]] = []
    if mode in {"blog", "all"}:
        out.extend(
            [
                {
                    "site_name": "Telegraph",
                    "url": "https://telegra.ph/",
                    "criteria": "Blog Posting",
                    "types": ["Blog Posting"],
                    "type": "Blog Posting",
                    "free_backlink": "Yes",
                    "automation_allowed": "Yes",
                    "manual": False,
                    "source": "playbook",
                    "automation_ready": True,
                    "playbook": "telegraph",
                    "account_status": "Not started",
                    "backlink_status": "Not started",
                    "live_url": "",
                    "dofollow": "",
                    "error": "",
                    "draft": None,
                },
                {
                    "site_name": "Rentry",
                    "url": "https://rentry.co/",
                    "criteria": "Blog Posting",
                    "types": ["Blog Posting"],
                    "type": "Blog Posting",
                    "free_backlink": "Yes",
                    "automation_allowed": "Yes",
                    "manual": False,
                    "source": "playbook",
                    "automation_ready": True,
                    "playbook": "rentry",
                    "account_status": "Not started",
                    "backlink_status": "Not started",
                    "live_url": "",
                    "dofollow": "",
                    "error": "",
                    "draft": None,
                },
                {
                    "site_name": "Medium",
                    "url": "https://medium.com/",
                    "criteria": "Blog Posting",
                    "types": ["Blog Posting"],
                    "type": "Blog Posting",
                    "free_backlink": "Yes",
                    "automation_allowed": "Yes",
                    "manual": False,
                    "source": "playbook",
                    "automation_ready": True,
                    "playbook": "medium",
                    "account_status": "Not started",
                    "backlink_status": "Not started",
                    "live_url": "",
                    "dofollow": "",
                    "error": "",
                    "draft": None,
                },
                {
                    "site_name": "Hashnode",
                    "url": "https://hashnode.com/",
                    "criteria": "Blog Posting",
                    "types": ["Blog Posting"],
                    "type": "Blog Posting",
                    "free_backlink": "Yes",
                    "automation_allowed": "Yes",
                    "manual": False,
                    "source": "playbook",
                    "automation_ready": True,
                    "playbook": "hashnode",
                    "account_status": "Not started",
                    "backlink_status": "Not started",
                    "live_url": "",
                    "dofollow": "",
                    "error": "",
                    "draft": None,
                },
            ]
        )
    if mode in {"listing", "all"}:
        out.append(
            {
                "site_name": "Brownbook",
                "url": "https://www.brownbook.net/",
                "criteria": "Business Listing",
                "types": ["Business Listing"],
                "type": "Business Listing",
                "free_backlink": "Yes",
                "automation_allowed": "Yes",
                "manual": False,
                "source": "playbook",
                "automation_ready": True,
                "playbook": "brownbook",
                "account_status": "Not started",
                "backlink_status": "Not started",
                "live_url": "",
                "dofollow": "",
                "error": "",
                "draft": None,
            }
        )
    return out
