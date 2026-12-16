"""Template listing copy — no Ollama / OpenAI / API keys. Cursor-assisted content lives in the profile."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ListingPayload:
    name: str
    tagline: str
    description: str
    category: str
    website: str
    email: str = ""
    pricing: str = "free"
    fields: dict[str, str] = field(default_factory=dict)


def template_payload(
    *,
    site_name: str = "",
    product_name: str = "",
    target_url: str = "",
    email: str = "",
    description: str = "",
    category: str = "general",
    business: dict[str, Any] | None = None,
) -> ListingPayload:
    """
    Zero-API listing copy from the client profile / business fields.
    If richer copy is needed, edit the profile in the dashboard (or draft in Cursor) —
    do not call an external LLM from the worker.
    """
    biz = business or {}
    name = (biz.get("business_name") or product_name or site_name or "Business").strip()
    website = (target_url or biz.get("website") or "").strip()
    desc = (
        (biz.get("description") or description or "").strip()
        or f"{name} — {website or 'a product'}."
    )
    cat = (biz.get("category") or category or "general").strip()
    mail = (email or biz.get("contact_email") or "").strip()
    tagline = desc.split(".")[0].strip()[:60]
    return ListingPayload(
        name=name,
        tagline=tagline,
        description=desc,
        category=cat,
        website=website,
        email=mail,
        pricing="free",
        fields={
            "url": website,
            "name": name,
            "description": desc,
            "email": mail,
            "category": cat,
            "pricing": "free",
        },
    )
