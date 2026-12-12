from __future__ import annotations

import re
import shutil
import uuid
from datetime import datetime
from pathlib import Path
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_db
from app.models import utcnow
from app.schemas import JobOut
from app.services import jobs as job_service

router = APIRouter(prefix="/api/agent1", tags=["agent1"])

ALLOWED_EXT = {".md", ".csv", ".xlsx", ".xls"}
# Strip prior day/time or _updated stamps before adding a fresh one
_STAMP_RE = re.compile(
    r"_(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)_\d{1,2}-\d{2}(?:_\d+)?$",
    re.I,
)
_UPDATED_RE = re.compile(r"_updated(?:_\d+)?$", re.I)
_IST = ZoneInfo("Asia/Kolkata")

REPORT_KEYS = {
    "extracted": "extracted_md",
    "free": "free_md",
    "blog": "blog_md",
    "listing": "listing_md",
    "website": "website_md",
    "not_cloudflare": "not_cf_md",
    "cloudflare": "cloudflare_md",
    "blog_cf": "blog_cf_md",
    "listing_cf": "listing_cf_md",
    "website_cf": "website_cf_md",
    "all": "all_md",
    # aliases with .md
    "extracted.md": "extracted_md",
    "free.md": "free_md",
    "blog.md": "blog_md",
    "listing.md": "listing_md",
    "website.md": "website_md",
    "not_cloudflare.md": "not_cf_md",
    "cloudflare.md": "cloudflare_md",
    "blog_cf.md": "blog_cf_md",
    "listing_cf.md": "listing_cf_md",
    "website_cf.md": "website_cf_md",
    "all.md": "all_md",
}


def _root() -> Path:
    return Path(__file__).resolve().parents[3]


def _prior_upload_names(db: Session) -> set[str]:
    """Filenames already used by earlier Agent 1 jobs (avoid stamp collisions)."""
    used: set[str] = set()
    for job in job_service.list_jobs(db, limit=200):
        if job.kind != "site_finder":
            continue
        names = list((job.result or {}).get("filenames") or [])
        if not names:
            names = list((job.progress or {}).get("filenames") or [])
        for n in names:
            safe = Path(str(n)).name.strip()
            if safe:
                used.add(safe.lower())
        if job.site_name:
            for part in str(job.site_name).split(","):
                safe = Path(part.strip()).name
                if safe:
                    used.add(safe.lower())
    return used


def _base_stem(stem: str) -> str:
    """abc_friday_11-38 / abc_updated_2 → abc."""
    s = stem
    s = _STAMP_RE.sub("", s)
    s = _UPDATED_RE.sub("", s)
    return s or stem


def _stamped_upload_filename(original: str, used: set[str], when: datetime | None = None) -> str:
    """abc.csv → abc_friday_11-38.csv (day + time; '-' instead of ':' for Windows)."""
    name = Path(original or "upload.bin").name
    stem = _base_stem(Path(name).stem)
    suffix = Path(name).suffix
    when = when or datetime.now(_IST)
    day = when.strftime("%A").lower()  # friday
    hm = when.strftime("%H-%M")  # 11-38
    candidate = f"{stem}_{day}_{hm}{suffix}"
    if candidate.lower() not in used:
        return candidate
    n = 2
    while True:
        candidate = f"{stem}_{day}_{hm}_{n}{suffix}"
        if candidate.lower() not in used:
            return candidate
        n += 1


@router.get("/history")
def agent1_history(db: Annotated[Session, Depends(get_db)]) -> list[dict]:
    """All Agent 1 Site Finder runs (files extracted so far) for the History panel."""
    rows: list[dict] = []
    for job in job_service.list_jobs(db, limit=100):
        if job.kind != "site_finder":
            continue
        # History = completed extracts + in-progress only (no cancelled/failed noise)
        if job.status not in {"completed", "running", "queued"}:
            continue
        out = job_service.job_to_out(job, summary=True)
        result = out.result or {}
        progress = out.progress or {}
        filenames = result.get("filenames") or progress.get("filenames") or []
        if not filenames and out.site_name:
            filenames = [p.strip() for p in str(out.site_name).split(",") if p.strip()]
        counts = result.get("by_criteria_counts") or {}
        checked = result.get("checked_count")
        if checked is None:
            checked = progress.get("checked")
        rows.append(
            {
                "id": str(out.id),
                "filenames": filenames,
                "status": out.status,
                "message": out.message or out.error or "",
                "extracted_count": result.get("extracted_count") or progress.get("extracted_count"),
                "checked_count": checked,
                "site_limit": result.get("site_limit") or progress.get("site_limit"),
                "blog_count": counts.get("blog_posting") or 0,
                "listing_count": counts.get("business_listing") or 0,
                "website_count": counts.get("website_creation") or 0,
                "downloads_ready": out.status == "completed",
                "created_at": out.created_at.isoformat() if out.created_at else None,
                "updated_at": out.updated_at.isoformat() if out.updated_at else None,
            }
        )
    return rows


@router.post("/upload", response_model=JobOut)
async def upload_and_start(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    files: list[UploadFile] = File(...),
    range_from: int = Form(1),
    range_to: int = Form(20),
    all_sites: str = Form("false"),
) -> JobOut:
    if not files:
        raise HTTPException(status_code=400, detail="Upload at least one .md, .csv or .xlsx file")

    use_all = str(all_sites or "").strip().lower() in {"1", "true", "yes", "on"}
    start = max(1, int(range_from or 1))
    end = max(start, int(range_to or settings.site_limit or 20))
    # site_limit kept for display / back-compat (= batch size when not all)
    site_limit = settings.site_limit if use_all else (end - start + 1)

    job_id = uuid.uuid4()
    upload_dir = _root() / "data" / "uploads" / str(job_id)
    upload_dir.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []
    # Every upload → abc_friday_11-38.csv so Agent 2 can tell which run is which
    used_names = _prior_upload_names(db)
    stamp_now = datetime.now(_IST)
    try:
        for f in files:
            original = Path(f.filename or "upload.bin").name
            ext = Path(original).suffix.lower()
            if ext not in ALLOWED_EXT:
                raise HTTPException(
                    status_code=400,
                    detail=f"Unsupported file type: {original}. Use .md, .csv, .xlsx",
                )
            name = _stamped_upload_filename(original, used_names, when=stamp_now)
            used_names.add(name.lower())
            dest = upload_dir / name
            with dest.open("wb") as out:
                shutil.copyfileobj(f.file, out)
            saved.append(str(dest))
    except HTTPException:
        shutil.rmtree(upload_dir, ignore_errors=True)
        raise
    except Exception as exc:  # noqa: BLE001
        shutil.rmtree(upload_dir, ignore_errors=True)
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    job = job_service.create_site_finder_job(
        db,
        job_id=job_id,
        filenames=[Path(p).name for p in saved],
        upload_dir=str(upload_dir),
        site_limit=site_limit,
        research_concurrency=settings.research_concurrency,
        range_from=start,
        range_to=end,
        all_sites=use_all,
    )
    return job_service.job_to_out(job)


@router.post("/jobs/{job_id}/cancel", response_model=JobOut)
def cancel_site_finder_job(
    job_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
) -> JobOut:
    """Cancel a queued or running Agent 1 job so it drops out of the History queue."""
    job = job_service.get_job(db, job_id)
    if not job or job.kind != "site_finder":
        raise HTTPException(status_code=404, detail="Site Finder job not found")
    if job.status not in {"queued", "running"}:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot cancel job in status {job.status}",
        )
    job.status = "cancelled"
    job.message = "Cancelled by user"
    job.error = ""
    job.finished_at = utcnow()
    progress = dict(job.progress or {})
    progress["step"] = "cancelled"
    job.progress = progress
    db.commit()
    db.refresh(job)
    return job_service.job_to_out(job)


@router.get("/jobs/{job_id}/download/{report}")
def download_report(
    job_id: uuid.UUID,
    report: str,
    db: Annotated[Session, Depends(get_db)],
):
    job = job_service.get_job(db, job_id)
    if not job or job.kind != "site_finder":
        raise HTTPException(status_code=404, detail="Site Finder job not found")
    if job.status != "completed":
        raise HTTPException(status_code=400, detail="Reports are ready only after the job completes")

    reports = (job.result or {}).get("reports") or {}
    key = REPORT_KEYS.get(report)
    if not key:
        raise HTTPException(
            status_code=404,
            detail=(
                "Unknown report. Use: extracted, free, blog, listing, website, "
                "not_cloudflare, cloudflare, blog_cf, listing_cf, website_cf, all"
            ),
        )
    path = Path(reports.get(key) or "")
    if path.is_file():
        return FileResponse(path, media_type="text/markdown", filename=path.name)

    from app.services.reports import (
        all_reports_markdown,
        bucket_free_sites,
        cf_protected_markdown,
        cloudflare_markdown,
        criteria_markdown,
        extracted_markdown,
        free_sites_markdown,
    )

    result = job.result or {}
    free = result.get("free_sites") or []
    buckets = result.get("by_criteria") or bucket_free_sites(free)
    cf = result.get("cloudflare") or {}
    extracted = result.get("extracted_urls") or []
    filenames = result.get("filenames") or []
    jid = str(job.id)

    builders = {
        "extracted_md": (
            extracted_markdown(
                extracted, job_id=jid, total=result.get("extracted_count") or len(extracted)
            ),
            f"agent1-extracted-{job.id}.md",
        ),
        "free_md": (free_sites_markdown(free, job_id=jid), f"agent1-free-sites-{job.id}.md"),
        "blog_md": (
            criteria_markdown(
                buckets.get("blog_posting") or [],
                title="Blog Posting — free & not Cloudflare-protected",
                job_id=jid,
            ),
            f"agent1-blog-posting-{job.id}.md",
        ),
        "listing_md": (
            criteria_markdown(
                buckets.get("business_listing") or [],
                title="Business Listing — free & not Cloudflare-protected",
                job_id=jid,
            ),
            f"agent1-business-listing-{job.id}.md",
        ),
        "website_md": (
            criteria_markdown(
                buckets.get("website_creation") or [],
                title="Website Creation — free & not Cloudflare-protected",
                job_id=jid,
            ),
            f"agent1-website-creation-{job.id}.md",
        ),
        "not_cf_md": (
            criteria_markdown(
                buckets.get("not_cloudflare") or cf.get("not_protected") or [],
                title="Not Cloudflare-protected — free sites",
                job_id=jid,
            ),
            f"agent1-not-cloudflare-{job.id}.md",
        ),
        "cloudflare_md": (cloudflare_markdown(cf, job_id=jid), f"agent1-cloudflare-{job.id}.md"),
        "blog_cf_md": (
            cf_protected_markdown(
                buckets.get("blog_cf_protected") or [],
                title="Blog Posting — free but Cloudflare-protected",
                job_id=jid,
            ),
            f"agent1-blog-cf-protected-{job.id}.md",
        ),
        "listing_cf_md": (
            cf_protected_markdown(
                buckets.get("listing_cf_protected") or [],
                title="Business Listing — free but Cloudflare-protected",
                job_id=jid,
            ),
            f"agent1-listing-cf-protected-{job.id}.md",
        ),
        "website_cf_md": (
            cf_protected_markdown(
                buckets.get("website_cf_protected") or [],
                title="Website Creation — free but Cloudflare-protected",
                job_id=jid,
            ),
            f"agent1-website-cf-protected-{job.id}.md",
        ),
        "all_md": (
            all_reports_markdown(
                job_id=jid,
                filenames=filenames,
                extracted=extracted,
                extracted_count=int(result.get("extracted_count") or len(extracted)),
                free_sites=free,
                buckets=buckets,
                cloudflare=cf,
            ),
            f"agent1-full-report-{job.id}.md",
        ),
    }
    content, name = builders[key]
    return PlainTextResponse(
        content,
        media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
