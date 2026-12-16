from __future__ import annotations

import uuid
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_db
from app.models import ActionNeeded, utcnow
from app.schemas import JobOut
from app.services import jobs as job_service
from app.services.agent2_report import agent2_report_markdown
from app.services.agent2_sites import (
    demo_sites,
    lane_totals,
    list_eligible_agent2_sites,
    pick_best_criteria,
    select_agent2_sites,
    slice_sites,
)
from app.services.crypto_box import encrypt_secret
from app.services import user_profiles as profile_store
from app.redis_client import publish_action_update

router = APIRouter(prefix="/api/agent2", tags=["agent2"])

CRITERIA_VALUES = {"blog", "listing", "website", "all"}


class Agent2StartRequest(BaseModel):
    agent1_job_id: uuid.UUID
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(default="", max_length=200)
    product_name: str = Field(min_length=1, max_length=200)
    target_url: str = Field(min_length=8, max_length=1024)
    # Optional for now — defaults to product_name when empty
    anchor: str = Field(default="", max_length=200)
    keywords: str = ""
    business_name: str = ""
    phone: str = ""
    category: str = ""
    website: str = ""
    address: str = ""
    area: str = ""
    city: str = ""
    state: str = ""
    country: str = ""
    pin: str = ""
    description: str = ""
    hours: str = ""
    # Which Agent 1 bucket to run: blog | listing | website | all (blog+listing)
    criteria: str = "blog"
    # 1-based inclusive range into the eligible list (e.g. 1–7, then 8–27)
    range_from: int = Field(default=1, ge=1, le=100000)
    range_to: int = Field(default=7, ge=1, le=100000)
    all_sites: bool = False  # if true, ignore range and use every eligible site for criteria
    site_limit: int = Field(default=7, ge=1, le=100000)  # legacy; used if range_to omitted by old clients
    include_demo_sites: bool = False


class DraftApprovalRequest(BaseModel):
    approved: bool = True


class BusinessConfirmRequest(BaseModel):
    confirmed: bool = True
    extras: dict[str, str] = Field(default_factory=dict)


class UserProfileIn(BaseModel):
    id: str | None = None
    label: str = ""
    full_name: str = ""
    email: str = ""
    password: str = ""
    product_name: str = ""
    target_url: str = ""
    anchor: str = ""
    keywords: str = ""
    business_name: str = ""
    phone: str = ""
    category: str = ""
    website: str = ""
    address: str = ""
    area: str = ""
    city: str = ""
    state: str = ""
    country: str = ""
    pin: str = ""
    description: str = ""
    hours: str = ""


def _root() -> Path:
    return Path(__file__).resolve().parents[3]


@router.get("/user-profiles")
def list_user_profiles() -> list[dict[str, Any]]:
    return profile_store.list_profiles(_root())


@router.post("/user-profiles/import-from-jobs")
def import_user_profiles_from_jobs(db: Annotated[Session, Depends(get_db)]) -> dict[str, Any]:
    """Create User Profiles from past Agent 2 runs (by email). Passwords restored when still encrypted on the job."""
    imported = 0
    updated = 0
    for job in job_service.list_jobs(db, limit=200):
        if job.kind != "backlink_creator":
            continue
        result = job.result or {}
        prof = dict(result.get("profile") or {})
        biz = dict(result.get("business_details") or prof.get("business") or {})
        email = str(prof.get("email") or biz.get("contact_email") or "").strip()
        if not email:
            continue
        password = ""
        creds_enc = (job.progress or {}).get("creds_enc") or ""
        if creds_enc:
            try:
                from app.services.crypto_box import decrypt_secret

                creds = decrypt_secret(str(creds_enc))
                password = str(creds.get("password") or "")
            except ValueError:
                password = ""
        label = (
            str(prof.get("full_name") or "").strip()
            or str(prof.get("product_name") or "").strip()
            or email
        )
        payload = {
            "label": label,
            "full_name": str(prof.get("full_name") or biz.get("contact_name") or ""),
            "email": email,
            "product_name": str(prof.get("product_name") or ""),
            "target_url": str(prof.get("target_url") or biz.get("website") or ""),
            "anchor": str(prof.get("anchor") or ""),
            "keywords": str(prof.get("keywords") or ""),
            "business_name": str(biz.get("business_name") or ""),
            "phone": str(biz.get("phone") or ""),
            "category": str(biz.get("category") or ""),
            "website": str(biz.get("website") or ""),
            "address": str(biz.get("address") or ""),
            "area": str(biz.get("area") or ""),
            "city": str(biz.get("city") or ""),
            "state": str(biz.get("state") or ""),
            "country": str(biz.get("country") or ""),
            "pin": str(biz.get("pin") or ""),
            "description": str(biz.get("description") or ""),
            "hours": str(biz.get("hours") or ""),
        }
        before = profile_store.find_by_email(_root(), email)
        profile_store.upsert_profile(
            _root(),
            profile_id=None,
            payload=payload,
            password=password or None,
            match_email=True,
        )
        if before:
            updated += 1
        else:
            imported += 1
    return {
        "imported": imported,
        "updated": updated,
        "profiles": profile_store.list_profiles(_root()),
    }


@router.get("/user-profiles/{profile_id}")
def get_user_profile(profile_id: str) -> dict[str, Any]:
    row = profile_store.get_profile(_root(), profile_id, include_password=True)
    if not row:
        raise HTTPException(status_code=404, detail="Profile not found")
    return row


@router.post("/user-profiles")
def save_user_profile(body: UserProfileIn) -> dict[str, Any]:
    try:
        return profile_store.upsert_profile(
            _root(),
            profile_id=body.id,
            payload=body.model_dump(),
            password=body.password or None,
            match_email=not body.id,
        )
    except KeyError:
        raise HTTPException(status_code=404, detail="Profile not found") from None


@router.put("/user-profiles/{profile_id}")
def update_user_profile(profile_id: str, body: UserProfileIn) -> dict[str, Any]:
    try:
        return profile_store.upsert_profile(
            _root(),
            profile_id=profile_id,
            payload=body.model_dump(),
            password=body.password or None,
        )
    except KeyError:
        raise HTTPException(status_code=404, detail="Profile not found") from None


@router.delete("/user-profiles/{profile_id}")
def delete_user_profile(profile_id: str) -> dict[str, str]:
    if not profile_store.delete_profile(_root(), profile_id):
        raise HTTPException(status_code=404, detail="Profile not found")
    return {"status": "deleted"}


@router.get("/source-jobs")
def list_source_jobs(db: Annotated[Session, Depends(get_db)]) -> list[dict[str, Any]]:
    """All completed Agent 1 extracts for the Agent 2 source dropdown (newest first)."""
    out = []
    for job in job_service.list_jobs(db, limit=200):
        if job.kind != "site_finder" or job.status != "completed":
            continue
        blog = list_eligible_agent2_sites(job.result or {}, criteria="blog")
        listing = list_eligible_agent2_sites(job.result or {}, criteria="listing")
        website = list_eligible_agent2_sites(job.result or {}, criteria="website")
        filenames = list((job.result or {}).get("filenames") or [])
        if not filenames:
            filenames = list((job.progress or {}).get("filenames") or [])
        if not filenames and job.site_name:
            filenames = [p.strip() for p in str(job.site_name).split(",") if p.strip()]
        label = ", ".join(filenames) if filenames else (job.site_name or job.title)
        out.append(
            {
                "id": str(job.id),
                "title": job.title,
                "site_name": label,
                "filenames": filenames,
                "message": job.message,
                "eligible": len(blog) + len(listing),
                "blog": len(blog),
                "listing": len(listing),
                "website": len(website),
                "created_at": job.created_at.isoformat() if job.created_at else None,
                "finished_at": job.finished_at.isoformat() if job.finished_at else None,
            }
        )
    return out


def _agent1_upload_dir(job) -> Path:
    progress = job.progress or {}
    raw = progress.get("upload_dir") or ""
    path = Path(str(raw))
    if not path.is_dir():
        # Docker path fallback: /app/data/uploads/{id}
        path = Path(__file__).resolve().parents[3] / "data" / "uploads" / str(job.id)
    return path


@router.get("/source-jobs/{job_id}/uploads")
def list_source_uploads(job_id: uuid.UUID, db: Annotated[Session, Depends(get_db)]) -> dict[str, Any]:
    """Original files uploaded to the selected Agent 1 job (for Download)."""
    job = job_service.get_job(db, job_id)
    if not job or job.kind != "site_finder":
        raise HTTPException(status_code=404, detail="Agent 1 job not found")
    names = list((job.result or {}).get("filenames") or (job.progress or {}).get("filenames") or [])
    upload_dir = _agent1_upload_dir(job)
    files = []
    for name in names:
        safe = Path(str(name)).name
        path = upload_dir / safe
        files.append({"name": safe, "exists": path.is_file(), "size": path.stat().st_size if path.is_file() else 0})
    if not files and upload_dir.is_dir():
        for path in sorted(upload_dir.iterdir()):
            if path.is_file() and path.suffix.lower() in {".md", ".csv", ".xlsx", ".xls"}:
                files.append({"name": path.name, "exists": True, "size": path.stat().st_size})
    return {"job_id": str(job.id), "files": files}


@router.get("/source-jobs/{job_id}/uploads/{filename}")
def download_source_upload(
    job_id: uuid.UUID,
    filename: str,
    db: Annotated[Session, Depends(get_db)],
):
    """Download one original Agent 1 upload file selected in Agent 2."""
    job = job_service.get_job(db, job_id)
    if not job or job.kind != "site_finder":
        raise HTTPException(status_code=404, detail="Agent 1 job not found")
    safe = Path(filename).name
    path = _agent1_upload_dir(job) / safe
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Upload file not found")
    return FileResponse(path, filename=safe)


@router.get("/source-jobs/{job_id}/sites")
def source_sites(
    job_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    criteria: str = "blog",
    range_from: int = 1,
    range_to: int = 7,
    all_sites: bool = Query(False),
) -> dict[str, Any]:
    job = job_service.get_job(db, job_id)
    if not job or job.kind != "site_finder":
        raise HTTPException(status_code=404, detail="Agent 1 job not found")
    if job.status != "completed":
        raise HTTPException(status_code=400, detail="Agent 1 job is not completed yet")
    mode = (criteria or "blog").strip().lower()
    if mode not in CRITERIA_VALUES:
        raise HTTPException(status_code=400, detail="criteria must be blog, listing, website, or all")
    start = 1 if all_sites else max(1, int(range_from or 1))
    totals_all = lane_totals(job.result or {})
    suggested = pick_best_criteria(job.result or {}, preferred=mode)

    def _batch_for(crit: str) -> tuple[list[dict[str, Any]], int, int, int]:
        rows = list_eligible_agent2_sites(job.result or {}, criteria=crit)
        total_n = len(rows)
        if all_sites:
            end_n = total_n if total_n else 0
            batch_start = 1 if total_n else 0
        else:
            end_n = max(start, min(int(range_to or total_n or 1), total_n if total_n else start))
            batch_start = start if total_n else 0
        batch_rows = slice_sites(rows, range_from=batch_start or 1, range_to=end_n if total_n else 0)
        return batch_rows, total_n, batch_start, end_n if total_n else 0

    if mode == "all":
        # Independent numbered lists per lane (same From/To applied to each)
        blog_rows, blog_total, _, _ = _batch_for("blog")
        listing_rows, listing_total, _, _ = _batch_for("listing")
        total = blog_total + listing_total
        end = max(start, int(range_to or start))
        return {
            "job_id": str(job.id),
            "criteria": mode,
            "total": total,
            "range_from": start,
            "range_to": end,
            "batch_count": len(blog_rows) + len(listing_rows),
            "blog": blog_rows,
            "listing": listing_rows,
            "website": [],
            "all": blog_rows + listing_rows,
            "totals": {"blog": blog_total, "listing": listing_total, "website": 0},
            "suggested_criteria": suggested,
            "lane_totals": totals_all,
        }

    batch, total, shown_from, shown_to = _batch_for(mode)
    return {
        "job_id": str(job.id),
        "criteria": mode,
        "total": total,
        "range_from": shown_from,
        "range_to": shown_to,
        "batch_count": len(batch),
        "blog": batch if mode == "blog" else [],
        "listing": batch if mode == "listing" else [],
        "website": batch if mode == "website" else [],
        "all": batch,
        "totals": {
            "blog": totals_all["blog"],
            "listing": totals_all["listing"],
            "website": totals_all["website"],
        },
        "suggested_criteria": suggested,
        "lane_totals": totals_all,
    }


@router.post("/start", response_model=JobOut)
def start_agent2(
    body: Agent2StartRequest,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> JobOut:
    source = job_service.get_job(db, body.agent1_job_id)
    if not source or source.kind != "site_finder":
        raise HTTPException(status_code=404, detail="Agent 1 job not found")
    if source.status != "completed":
        raise HTTPException(status_code=400, detail="Finish Agent 1 first")

    mode = (body.criteria or "blog").strip().lower()
    if mode not in CRITERIA_VALUES:
        raise HTTPException(status_code=400, detail="criteria must be blog, listing, website, or all")

    totals = lane_totals(source.result or {})
    # Auto-fix wrong criteria (e.g. Listing selected but file only has Rentry/blog)
    if mode != "all":
        probe = list_eligible_agent2_sites(source.result or {}, criteria=mode)
        if not probe:
            fixed = pick_best_criteria(source.result or {}, preferred=mode)
            if fixed != mode and totals.get(fixed, 0) > 0:
                mode = fixed

    if body.all_sites:
        if mode == "all":
            sites = list_eligible_agent2_sites(source.result or {}, criteria="blog") + list_eligible_agent2_sites(
                source.result or {}, criteria="listing"
            )
            # de-dupe by url, keep first
            seen: set[str] = set()
            uniq: list[dict[str, Any]] = []
            for s in sites:
                u = s.get("url") or ""
                if u and u not in seen:
                    seen.add(u)
                    uniq.append(s)
            sites = uniq
        else:
            sites = list_eligible_agent2_sites(source.result or {}, criteria=mode)
        range_from, range_to = 1, len(sites)
    else:
        range_from = int(body.range_from or 1)
        range_to = int(body.range_to or (range_from + int(body.site_limit or 1) - 1))
        if range_to < range_from:
            raise HTTPException(status_code=400, detail="range_to must be >= range_from")
        sites = select_agent2_sites(
            source.result or {},
            criteria=mode,
            range_from=range_from,
            range_to=range_to,
        )
        # If range was past end of a tiny list, fall back to 1–N for this file
        if not sites:
            all_in_lane = list_eligible_agent2_sites(source.result or {}, criteria=mode)
            if all_in_lane:
                sites = all_in_lane[: max(1, int(body.site_limit or 1))]
                range_from, range_to = 1, len(sites)

    if body.include_demo_sites:
        # Worker uses DEMO_BASE_URL internally; UI shows public URLs
        demos = demo_sites(public_base=settings.public_base_url)
        if mode == "blog":
            demos = [d for d in demos if d.get("type") == "Blog Posting"]
        elif mode == "listing":
            demos = [d for d in demos if d.get("type") == "Business Listing"]
        elif mode == "website":
            demos = []
        # Keep demos first so STEP 4 proof always has demo path when enabled
        sites = demos + [s for s in sites if s.get("url") not in {d["url"] for d in demos}]

    if not sites:
        raise HTTPException(
            status_code=400,
            detail=(
                "No sites from this Agent 1 file are eligible. "
                f"Available in file — Blog: {totals.get('blog', 0)}, "
                f"Listing: {totals.get('listing', 0)}, Website: {totals.get('website', 0)}. "
                "Re-select the Agent 1 job that matches your CSV "
                "(Rentry/Telegraph → Blog; Brownbook → Listing)."
            ),
        )

    job_id = uuid.uuid4()
    creds_enc = encrypt_secret({"email": body.email.strip(), "password": body.password})
    full_name = (body.full_name or "").strip()
    anchor = (body.anchor or "").strip() or body.product_name.strip()
    profile = {
        "email": body.email.strip(),
        "full_name": full_name,
        "product_name": body.product_name.strip(),
        "target_url": body.target_url.strip(),
        "anchor": anchor,
        "keywords": body.keywords.strip(),
        "business": {
            "business_name": body.business_name.strip(),
            "phone": body.phone.strip(),
            "category": body.category.strip(),
            "website": body.website.strip() or body.target_url.strip(),
            "address": body.address.strip(),
            "area": body.area.strip(),
            "city": body.city.strip(),
            "state": body.state.strip(),
            "country": body.country.strip(),
            "pin": body.pin.strip(),
            "description": body.description.strip(),
            "hours": body.hours.strip(),
            # Listing signup uses the same account email/password as Blog
            "contact_email": body.email.strip(),
            "contact_name": full_name,
        },
    }
    # Target URL + form details already collected at start → skip approval waits
    biz = profile["business"]
    business_ready = bool(
        (biz.get("business_name") or body.product_name.strip())
        and (biz.get("city") or biz.get("country") or biz.get("website"))
    )
    progress = {
        "step": "queued",
        "agent1_job_id": str(source.id),
        "criteria": mode,
        "range_from": range_from,
        "range_to": range_to,
        "all_sites": bool(body.all_sites),
        "site_limit": len(sites),
        "include_demo_sites": body.include_demo_sites,
        # Auto-approve blog drafts: Target URL / product / anchor already on the form
        "drafts_approved": True,
        "auto_approved_drafts": True,
        # Auto-confirm listing details when the start form already has enough fields
        "business_confirmed": business_ready,
        "auto_confirmed_business": business_ready,
        "creds_enc": creds_enc,
    }
    result = {
        "profile": profile,
        "sites": sites,
        "drafts": [],
        "business_details": dict(profile["business"]),
        "report_ready": False,
    }
    job = job_service.create_backlink_creator_job(
        db,
        job_id=job_id,
        agent1_job_id=str(source.id),
        title=f"Backlink Creator — {body.product_name.strip()[:80]}",
        progress=progress,
        result=result,
    )
    # Auto-save / update User Profile so the account appears under User Profiles
    try:
        biz = profile["business"]
        profile_store.upsert_profile(
            _root(),
            profile_id=None,
            payload={
                "label": full_name or body.product_name.strip() or body.email.strip(),
                "full_name": full_name,
                "email": body.email.strip(),
                "product_name": body.product_name.strip(),
                "target_url": body.target_url.strip(),
                "anchor": anchor,
                "keywords": body.keywords.strip(),
                "business_name": biz.get("business_name") or "",
                "phone": biz.get("phone") or "",
                "category": biz.get("category") or "",
                "website": biz.get("website") or "",
                "address": biz.get("address") or "",
                "area": biz.get("area") or "",
                "city": biz.get("city") or "",
                "state": biz.get("state") or "",
                "country": biz.get("country") or "",
                "pin": biz.get("pin") or "",
                "description": biz.get("description") or "",
                "hours": biz.get("hours") or "",
            },
            password=body.password,
            match_email=True,
        )
    except Exception:  # noqa: BLE001
        pass
    return job_service.job_to_out(job)


@router.post("/jobs/{job_id}/cancel", response_model=JobOut)
def cancel_agent2_job(
    job_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
) -> JobOut:
    """Cancel an in-progress Agent 2 job (queued / running / waiting_for_user)."""
    job = job_service.get_job(db, job_id)
    if not job or job.kind != "backlink_creator":
        raise HTTPException(status_code=404, detail="Agent 2 job not found")
    if job.status not in {"queued", "running", "waiting_for_user"}:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot cancel job in status {job.status}",
        )

    open_actions = (
        db.query(ActionNeeded)
        .filter(ActionNeeded.job_id == job.id, ActionNeeded.status == "open")
        .all()
    )
    for action in open_actions:
        action.status = "cancelled"
        action.resolved_at = utcnow()
        try:
            import json

            publish_action_update(
                str(action.id),
                json.dumps({"decision": "cancel", "values": {}}),
            )
        except Exception:  # noqa: BLE001
            pass

    job.status = "cancelled"
    job.message = "Cancelled by user"
    job.error = ""
    job.finished_at = utcnow()
    progress = dict(job.progress or {})
    progress["step"] = "cancelled"
    # Unblock waits that check these flags
    progress["drafts_approved"] = True
    progress["business_confirmed"] = True
    job.progress = progress
    db.commit()
    db.refresh(job)
    return job_service.job_to_out(job)


@router.post("/jobs/{job_id}/approve-drafts", response_model=JobOut)
def approve_drafts(
    job_id: uuid.UUID,
    body: DraftApprovalRequest,
    db: Annotated[Session, Depends(get_db)],
) -> JobOut:
    job = job_service.get_job(db, job_id)
    if not job or job.kind != "backlink_creator":
        raise HTTPException(status_code=404, detail="Agent 2 job not found")
    progress = dict(job.progress or {})
    result = dict(job.result or {})
    if not body.approved:
        job.status = "cancelled"
        job.message = "Drafts rejected by user"
        job.finished_at = utcnow()
        db.commit()
        db.refresh(job)
        return job_service.job_to_out(job)

    progress["drafts_approved"] = True
    for s in result.get("sites") or []:
        if s.get("draft") and s.get("type") == "Blog Posting":
            s["draft"]["approved"] = True
            if s.get("backlink_status") == "Waiting approval":
                s["backlink_status"] = "Approved"
    if job.status == "waiting_for_user" and (progress.get("step") == "awaiting_draft_approval"):
        job.status = "running"
        job.message = "Drafts approved; continuing"
        progress["step"] = "execute"
    job.progress = progress
    job.result = result
    db.commit()
    db.refresh(job)
    return job_service.job_to_out(job)


@router.post("/jobs/{job_id}/confirm-business", response_model=JobOut)
def confirm_business(
    job_id: uuid.UUID,
    body: BusinessConfirmRequest,
    db: Annotated[Session, Depends(get_db)],
) -> JobOut:
    job = job_service.get_job(db, job_id)
    if not job or job.kind != "backlink_creator":
        raise HTTPException(status_code=404, detail="Agent 2 job not found")
    progress = dict(job.progress or {})
    result = dict(job.result or {})
    details = dict(result.get("business_details") or {})
    details.update({k: v for k, v in (body.extras or {}).items() if v})
    result["business_details"] = details
    if not body.confirmed:
        raise HTTPException(status_code=400, detail="Set confirmed=true after reviewing details")
    progress["business_confirmed"] = True
    if job.status == "waiting_for_user" and progress.get("step") == "awaiting_business_confirm":
        job.status = "running"
        job.message = "Business details confirmed; continuing"
        progress["step"] = "drafts"
    job.progress = progress
    job.result = result
    db.commit()
    db.refresh(job)
    return job_service.job_to_out(job)


@router.get("/jobs/{job_id}/download/report")
def download_report(job_id: uuid.UUID, db: Annotated[Session, Depends(get_db)]):
    job = job_service.get_job(db, job_id)
    if not job or job.kind != "backlink_creator":
        raise HTTPException(status_code=404, detail="Agent 2 job not found")
    result = job.result or {}
    reports = result.get("reports") or {}
    filename = reports.get("report_filename") or f"agent2-report-{job.id}.md"
    # Always regenerate so Download .md has latest Live URLs + Name—Status
    content = agent2_report_markdown(
        result.get("sites") or [],
        job_id=str(job.id),
        profile=result.get("profile") or {},
        created_links=result.get("created_links") or None,
        report_filename=filename,
    )
    raw_path = (reports.get("report_md") or "").strip()
    if raw_path:
        path = Path(raw_path)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            return FileResponse(path, media_type="text/markdown", filename=filename)
        except OSError:
            pass
    return PlainTextResponse(
        content,
        media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
