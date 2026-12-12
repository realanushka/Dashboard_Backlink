"""Extract website URLs from uploaded .md / .csv / .xlsx files."""
from __future__ import annotations

import csv
import re
from pathlib import Path
from urllib.parse import urlparse

from openpyxl import load_workbook

URL_RE = re.compile(
    r"(?:https?://|www\.)[^\s<>\"'\)\]\,\|]+",
    re.IGNORECASE,
)
DOMAIN_RE = re.compile(
    r"\b(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}\b",
    re.IGNORECASE,
)
SKIP_EXT = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".svg",
    ".webp",
    ".css",
    ".js",
    ".ico",
    ".pdf",
    ".zip",
}


def normalize_url(raw: str) -> str | None:
    text = (raw or "").strip().strip('"').strip("'")
    # CSV / table cells sometimes leak notes after a comma
    if "," in text and not text.lower().startswith("http"):
        text = text.split(",", 1)[0].strip()
    if text.lower().startswith("http") and "," in text:
        text = text.split(",", 1)[0].strip()
    text = text.rstrip(".,;:!?)>]}")
    if not text:
        return None
    if text.startswith("www."):
        text = "https://" + text
    if not re.match(r"^https?://", text, re.I):
        if DOMAIN_RE.fullmatch(text):
            text = "https://" + text
        else:
            return None
    parsed = urlparse(text)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    path_lower = (parsed.path or "").lower()
    for ext in SKIP_EXT:
        if path_lower.endswith(ext):
            return None
    host = parsed.netloc.lower()
    if host.endswith("example.com") or host in {"localhost"}:
        return None
    # Drop fragments and most tracking noise; keep path/query lightly cleaned
    clean = f"{parsed.scheme}://{parsed.netloc}{parsed.path or ''}"
    if clean.endswith("/") and len(parsed.path or "") > 1:
        clean = clean.rstrip("/")
    return clean


def _name_from_url(url: str) -> str:
    host = urlparse(url).hostname or url
    return host[4:] if host.startswith("www.") else host


def _add(
    seen: dict[str, dict],
    url: str,
    site_name: str = "",
    notes: str = "",
    *,
    signals: str = "",
    status: str = "",
    title: str = "",
) -> None:
    key = url.lower()
    if key in seen:
        row = seen[key]
        if site_name and not row["site_name"]:
            row["site_name"] = site_name
        if notes and notes not in row["notes"]:
            row["notes"] = (row["notes"] + " | " + notes).strip(" |")
        if signals and not row.get("signals"):
            row["signals"] = signals
        if status and not row.get("status"):
            row["status"] = status
        if title and not row.get("title"):
            row["title"] = title
        return
    seen[key] = {
        "site_name": site_name or _name_from_url(url),
        "url": url,
        "notes": notes,
        "signals": signals or "",
        "status": status or "",
        "title": title or "",
    }


def _extract_from_text(text: str, seen: dict[str, dict]) -> None:
    for match in URL_RE.findall(text or ""):
        url = normalize_url(match)
        if url:
            _add(seen, url)
    # Markdown table cells often hold bare domains
    for line in (text or "").splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        site = cells[0] if cells else ""
        for cell in cells:
            url = normalize_url(cell)
            if url:
                _add(seen, url, site_name=site if site and "http" not in site.lower() else "")


def extract_from_md(path: Path) -> list[dict]:
    seen: dict[str, dict] = {}
    _extract_from_text(path.read_text(encoding="utf-8", errors="ignore"), seen)
    return list(seen.values())


def _signals_to_seed(signals: str, title: str = "") -> str:
    """Turn link-check style signals into research seed text for criteria/free."""
    parts: list[str] = []
    sig = (signals or "").lower()
    if "blog" in sig or "guest" in sig:
        parts.append("blog publish article guest post")
    if "listing" in sig or "directory" in sig:
        parts.append("add your business free listing business directory")
    if "site_builder" in sig or "builder" in sig:
        parts.append("website builder create a free website")
    if "signup" in sig or "upload" in sig:
        parts.append("sign up free account")
    if title and re.search(r"\bfree\b", title, re.I):
        parts.append("free forever start for free")
    return " ".join(parts)


def extract_from_csv(path: Path) -> list[dict]:
    seen: dict[str, dict] = {}
    with path.open(encoding="utf-8", errors="ignore", newline="") as handle:
        sample = handle.read(4096)
        handle.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        reader = csv.DictReader(handle, dialect=dialect)
        if reader.fieldnames:
            meta_keys = {"signals", "signal", "status", "title", "code", "error", "notes", "note"}
            url_keys = {"url", "final_url", "website", "link", "site_url"}
            for row in reader:
                site = ""
                notes = ""
                signals = ""
                status = ""
                title = ""
                preferred_url = ""
                for key, val in row.items():
                    key_l = (key or "").lower().strip()
                    val = (val or "").strip()
                    if not val:
                        continue
                    if key_l in {"site", "site name", "name"}:
                        site = site or val
                        continue
                    if key_l in {"note", "notes"}:
                        notes = val
                        continue
                    if key_l in {"signals", "signal"}:
                        signals = val
                        continue
                    if key_l == "status":
                        status = val
                        continue
                    if key_l == "title":
                        title = val
                        continue
                    if key_l in url_keys or "url" in key_l:
                        u = normalize_url(val)
                        if u and (key_l == "url" or not preferred_url):
                            preferred_url = u if key_l == "url" else (preferred_url or u)
                        continue
                    if key_l in meta_keys:
                        continue
                    # Generic cell may hold a URL or markdown with URLs
                    u = normalize_url(val)
                    if u and not preferred_url:
                        preferred_url = u
                if preferred_url:
                    seed = _signals_to_seed(signals, title)
                    combined_notes = " | ".join(
                        p for p in [notes, seed, f"signals:{signals}" if signals else ""] if p
                    )
                    _add(
                        seen,
                        preferred_url,
                        site_name=site,
                        notes=combined_notes,
                        signals=signals,
                        status=status,
                        title=title,
                    )
        else:
            handle.seek(0)
            for row in csv.reader(handle, dialect=dialect):
                for cell in row:
                    url = normalize_url(cell)
                    if url:
                        _add(seen, url)
                    else:
                        _extract_from_text(cell or "", seen)
    # Also scan raw text for any missed URLs
    _extract_from_text(path.read_text(encoding="utf-8", errors="ignore"), seen)
    return list(seen.values())


def extract_from_xlsx(path: Path) -> list[dict]:
    seen: dict[str, dict] = {}
    wb = load_workbook(path, read_only=True, data_only=True)
    for sheet in wb.worksheets:
        rows = sheet.iter_rows(values_only=True)
        headers = None
        for i, row in enumerate(rows):
            cells = [("" if c is None else str(c).strip()) for c in row]
            if i == 0 and any(cells):
                headers = [c.lower() for c in cells]
            site = ""
            notes = ""
            if headers:
                for h, val in zip(headers, cells):
                    if "site" in h or h == "name":
                        site = site or val
                    if "note" in h:
                        notes = val
            for val in cells:
                url = normalize_url(val)
                if url:
                    _add(seen, url, site_name=site, notes=notes)
                else:
                    _extract_from_text(val, seen)
    return list(seen.values())


def extract_urls_from_files(paths: list[Path]) -> list[dict]:
    seen: dict[str, dict] = {}
    for path in paths:
        suffix = path.suffix.lower()
        if suffix == ".md":
            rows = extract_from_md(path)
        elif suffix == ".csv":
            rows = extract_from_csv(path)
        elif suffix in {".xlsx", ".xls"}:
            rows = extract_from_xlsx(path)
        else:
            continue
        for row in rows:
            _add(
                seen,
                row["url"],
                row.get("site_name", ""),
                row.get("notes", ""),
                signals=row.get("signals", ""),
                status=row.get("status", ""),
                title=row.get("title", ""),
            )
    return list(seen.values())


def prioritize_extracted(rows: list[dict]) -> list[dict]:
    """Prefer Working rows with blog/listing signals before SITE_LIMIT cut."""

    def score(item: dict) -> tuple:
        status = (item.get("status") or "").lower()
        signals = (item.get("signals") or item.get("notes") or "").lower()
        working = 1 if status == "working" else 0
        blog = 1 if "blog" in signals else 0
        listing = 1 if ("listing" in signals or "directory" in signals) else 0
        signup = 1 if "signup" in signals else 0
        return (-working, -(blog + listing), -signup, (item.get("url") or "").lower())

    return sorted(rows, key=score)
