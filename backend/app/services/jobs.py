from __future__ import annotations

import datetime as dt
import secrets
import uuid

from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.models import ActionNeeded, Job, utcnow
from app.redis_client import enqueue_job, publish_action_update
from app.schemas import ActionOut, JobOut


def _screen_path(token: str) -> str:
    return f"/remote/{token}"


def action_to_out(action: ActionNeeded) -> ActionOut:
    return ActionOut(
        id=action.id,
        job_id=action.job_id,
        status=action.status,
        reason=action.reason,
        instruction=action.instruction,
        site_name=action.site_name,
        panel_fields=action.panel_fields or {},
        screen_path=_screen_path(action.screen_token),
        timeout_at=action.timeout_at,
        created_at=action.created_at,
    )


def _slim_site_finder_result(result: dict) -> dict:
    """Drop heavy arrays from poll/list payloads — full detail via GET /api/jobs/{id}."""
    if not result:
        return {}
    buckets = result.get("by_criteria") or {}
    counts = result.get("by_criteria_counts") or {}

    def _count(key: str) -> int:
        if key in counts:
            return int(counts.get(key) or 0)
        return len(buckets.get(key) or [])

    return {
        "extracted_count": result.get("extracted_count"),
        "checked_count": result.get("checked_count"),
        "site_limit": result.get("site_limit"),
        "filenames": result.get("filenames") or [],
        "by_criteria_counts": {
            "blog_posting": _count("blog_posting"),
            "business_listing": _count("business_listing"),
            "website_creation": _count("website_creation"),
            "blog_cf_protected": _count("blog_cf_protected"),
            "listing_cf_protected": _count("listing_cf_protected"),
            "website_cf_protected": _count("website_cf_protected"),
        },
        "reports": result.get("reports") or {},
        "_summary": True,
    }


def _slim_agent2_result(result: dict) -> dict:
    if not result:
        return {}
    sites = result.get("sites") or []
    return {
        "report_ready": result.get("report_ready"),
        "site_count": len(sites),
        "verified_count": sum(1 for s in sites if s.get("backlink_status") == "Created"),
        "profile": {
            k: v
            for k, v in (result.get("profile") or {}).items()
            if k != "password"
        },
        "_summary": True,
    }


def job_to_out(job: Job, open_action: ActionNeeded | None = None, *, summary: bool = False) -> JobOut:
    result = job.result or {}
    if summary and job.kind == "site_finder":
        result = _slim_site_finder_result(result)
    elif summary and job.kind == "backlink_creator":
        result = _slim_agent2_result(result)
    # Never expose encrypted credentials via API
    progress = {k: v for k, v in dict(job.progress or {}).items() if k != "creds_enc"}
    return JobOut(
        id=job.id,
        agent=job.agent,
        kind=job.kind,
        status=job.status,
        title=job.title,
        site_name=job.site_name,
        site_url=job.site_url,
        message=job.message,
        error=job.error,
        result=result,
        progress=progress,
        created_at=job.created_at,
        updated_at=job.updated_at,
        open_action=action_to_out(open_action) if open_action else None,
    )


def get_open_action_for_job(db: Session, job_id: uuid.UUID) -> ActionNeeded | None:
    return (
        db.query(ActionNeeded)
        .filter(ActionNeeded.job_id == job_id, ActionNeeded.status == "open")
        .order_by(ActionNeeded.created_at.desc())
        .first()
    )


def count_open_actions(db: Session) -> int:
    return db.query(ActionNeeded).filter(ActionNeeded.status == "open").count()


def create_demo_job(db: Session, *, title: str, site_name: str, idempotency_key: str | None) -> Job:
    key = idempotency_key or f"demo-otp-{uuid.uuid4()}"
    existing = db.query(Job).filter(Job.idempotency_key == key).first()
    if existing:
        return existing

    job = Job(
        agent="demo",
        kind="demo_otp",
        status="queued",
        title=title,
        site_name=site_name,
        site_url="/demo/otp",
        message="Queued demo OTP job",
        idempotency_key=key,
        progress={"step": "queued"},
        result={},
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    enqueue_job(str(job.id))
    return job


def create_backlink_creator_job(
    db: Session,
    *,
    job_id: uuid.UUID,
    agent1_job_id: str,
    title: str,
    progress: dict,
    result: dict,
) -> Job:
    key = f"backlink-creator-{job_id}"
    job = Job(
        id=job_id,
        agent="agent2",
        kind="backlink_creator",
        status="queued",
        title=title or "Backlink Creator",
        site_name=f"from Agent 1 {agent1_job_id[:8]}",
        site_url="",
        message="Queued Agent 2 job",
        idempotency_key=key,
        progress=progress,
        result=result,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    enqueue_job(str(job.id))
    return job


def create_site_finder_job(
    db: Session,
    *,
    job_id: uuid.UUID,
    filenames: list[str],
    upload_dir: str,
    site_limit: int,
    research_concurrency: int = 4,
    range_from: int = 1,
    range_to: int = 20,
    all_sites: bool = False,
) -> Job:
    key = f"site-finder-{job_id}"
    job = Job(
        id=job_id,
        agent="agent1",
        kind="site_finder",
        status="queued",
        title="Site Finder",
        site_name=", ".join(filenames)[:240] or "upload",
        site_url="",
        message="Queued Site Finder job",
        idempotency_key=key,
        progress={
            "step": "queued",
            "upload_dir": upload_dir,
            "filenames": filenames,
            "site_limit": site_limit,
            "range_from": max(1, int(range_from or 1)),
            "range_to": max(1, int(range_to or site_limit or 20)),
            "all_sites": bool(all_sites),
            "research_concurrency": max(1, min(int(research_concurrency or 4), 8)),
        },
        result={},
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    enqueue_job(str(job.id))
    return job


def list_jobs(db: Session, limit: int = 50) -> list[Job]:
    return db.query(Job).order_by(Job.created_at.desc()).limit(limit).all()


def get_job(db: Session, job_id: uuid.UUID) -> Job | None:
    return db.query(Job).filter(Job.id == job_id).first()


def create_action_needed(
    db: Session,
    job: Job,
    *,
    reason: str,
    instruction: str,
    panel_fields: dict,
    site_name: str | None = None,
    settings: Settings | None = None,
) -> ActionNeeded:
    settings = settings or get_settings()
    now = utcnow()
    action = ActionNeeded(
        job_id=job.id,
        status="open",
        reason=reason,
        instruction=instruction,
        site_name=(site_name or job.site_name or "")[:240],
        panel_fields=panel_fields,
        submitted_values={},
        screen_token=secrets.token_urlsafe(24),
        screen_token_expires_at=now + dt.timedelta(minutes=settings.remote_screen_token_ttl_min),
        timeout_at=now + dt.timedelta(minutes=settings.remote_screen_timeout_min),
    )
    job.status = "waiting_for_user"
    job.message = f"Action needed: {reason}"
    job.progress = {**(job.progress or {}), "step": "waiting_for_user", "reason": reason}
    db.add(action)
    db.commit()
    db.refresh(action)
    return action


def resolve_action(
    db: Session,
    action: ActionNeeded,
    *,
    decision: str,
    values: dict[str, str],
) -> ActionNeeded:
    if action.status != "open":
        return action

    # Keep OTP only in Redis-notified payload for the waiting worker; clear DB after handoff.
    safe_values = {k: v for k, v in values.items() if k != "otp"}
    action.submitted_values = safe_values
    action.status = {
        "done": "done",
        "skip": "skipped",
        "cancel": "cancelled",
    }.get(decision, "done")
    action.resolved_at = utcnow()

    job = action.job
    if decision == "skip":
        job.status = "skipped"
        job.message = "Skipped by user"
        job.finished_at = utcnow()
    elif decision == "cancel":
        job.status = "cancelled"
        job.message = "Cancelled by user"
        job.finished_at = utcnow()
    else:
        job.status = "running"
        job.message = "User submitted details; resuming"
        job.progress = {**(job.progress or {}), "step": "resuming"}

    db.commit()
    db.refresh(action)

    # Notify worker with values including otp (ephemeral over Redis, not stored).
    import json

    publish_action_update(
        str(action.id),
        json.dumps({"decision": decision, "values": values}),
    )
    return action


def get_action_by_token(db: Session, token: str) -> ActionNeeded | None:
    action = db.query(ActionNeeded).filter(ActionNeeded.screen_token == token).first()
    if not action:
        return None
    if action.screen_token_expires_at < utcnow():
        return None
    return action


def list_open_actions(db: Session) -> list[ActionNeeded]:
    return (
        db.query(ActionNeeded)
        .filter(ActionNeeded.status == "open")
        .order_by(ActionNeeded.created_at.asc())
        .all()
    )


def reclaim_unfinished_jobs(db: Session) -> int:
    """On worker/API start: re-queue running jobs that died mid-flight; keep waiting_for_user."""
    count = 0
    running = db.query(Job).filter(Job.status == "running").all()
    for job in running:
        job.status = "queued"
        job.message = "Re-queued after restart"
        job.progress = {**(job.progress or {}), "step": "requeued"}
        enqueue_job(str(job.id))
        count += 1
    db.commit()
    return count
