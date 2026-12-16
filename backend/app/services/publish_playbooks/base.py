"""Playbook interface + registry for Agent 2 auto-publish."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable
from urllib.parse import urlparse


@dataclass
class PublishResult:
    ok: bool
    live_url: str = ""
    error: str = ""
    playbook: str = ""
    account_status: str = "Created"
    meta: dict[str, Any] = field(default_factory=dict)


PlaybookFn = Callable[..., PublishResult]


@dataclass
class Playbook:
    id: str
    name: str
    domains: tuple[str, ...]
    placement_types: tuple[str, ...] = ("Blog Posting",)
    # True = HTTP/API only (no Selenium required)
    api_only: bool = False
    publish: PlaybookFn | None = None

    def matches(self, url: str, *, placement_type: str) -> bool:
        if placement_type not in self.placement_types:
            return False
        host = _host(url)
        if not host:
            return False
        for d in self.domains:
            d = d.lower().lstrip(".")
            if host == d or host.endswith("." + d):
                return True
        return False


_REGISTRY: list[Playbook] = []


def register(playbook: Playbook) -> Playbook:
    _REGISTRY.append(playbook)
    return playbook


def all_playbooks() -> list[Playbook]:
    return list(_REGISTRY)


def match_playbook(url: str, *, placement_type: str = "Blog Posting") -> Playbook | None:
    for pb in _REGISTRY:
        if pb.matches(url, placement_type=placement_type) and pb.publish:
            return pb
    return None


def _host(url: str) -> str:
    try:
        host = (urlparse(url).hostname or "").lower()
    except Exception:  # noqa: BLE001
        return ""
    if host.startswith("www."):
        host = host[4:]
    return host
