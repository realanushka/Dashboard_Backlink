"""Agent 2 browser helpers — ported pieces from backlinkflow + seo-agent.

Runs on the existing Selenium Chrome session (Remote Screen / noVNC).
Does not launch a second browser. No LLM / API-key path — templates only.
"""
from __future__ import annotations

from app.services.browser_helpers.bot_gate import (
    GateType,
    detect_bot_gate,
    dismiss_banners,
    dismiss_dialogs,
    gate_message,
)
from app.services.browser_helpers.buckets import SiteBucket, classify_site, sort_by_bucket
from app.services.browser_helpers.dom_intel import DomIntel, find_listing_link, inspect_page
from app.services.browser_helpers.fields import (
    DetectedFields,
    detect_fields,
    fill_visible,
    find_submit,
)
from app.services.browser_helpers.humanize import (
    delay,
    human_type,
    looks_like_login,
    proof_screenshot,
    scroll_through,
)
from app.services.browser_helpers.listing_payload import ListingPayload, template_payload
from app.services.browser_helpers.submit_verdict import (
    backoff_sleep,
    preflight,
    verdict_after_submit,
)

__all__ = [
    "GateType",
    "detect_bot_gate",
    "dismiss_banners",
    "dismiss_dialogs",
    "gate_message",
    "SiteBucket",
    "classify_site",
    "sort_by_bucket",
    "DomIntel",
    "find_listing_link",
    "inspect_page",
    "DetectedFields",
    "detect_fields",
    "fill_visible",
    "find_submit",
    "delay",
    "human_type",
    "looks_like_login",
    "proof_screenshot",
    "scroll_through",
    "ListingPayload",
    "template_payload",
    "backoff_sleep",
    "preflight",
    "verdict_after_submit",
]
