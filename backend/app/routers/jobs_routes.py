from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas import JobCreateRequest, JobOut
from app.services import jobs as job_service

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


@router.get("/", response_model=list[JobOut], include_in_schema=False)
@router.get("", response_model=list[JobOut])
def list_jobs(db: Annotated[Session, Depends(get_db)]) -> list[JobOut]:
    """List jobs with slim results (avoids huge poll payloads / nginx 502s)."""
    out: list[JobOut] = []
    for job in job_service.list_jobs(db):
        out.append(
            job_service.job_to_out(
                job,
                job_service.get_open_action_for_job(db, job.id),
                summary=True,
            )
        )
    return out


@router.post("", response_model=JobOut)
def create_job(
    body: JobCreateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> JobOut:
    if body.kind == "demo_otp":
        job = job_service.create_demo_job(
            db,
            title=body.title,
            site_name=body.site_name,
            idempotency_key=body.idempotency_key,
        )
        return job_service.job_to_out(job, job_service.get_open_action_for_job(db, job.id))
    raise HTTPException(
        status_code=400,
        detail="Use POST /api/agent1/upload for Site Finder, or kind=demo_otp for the OTP demo",
    )


@router.get("/{job_id}", response_model=JobOut)
def get_job(
    job_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
) -> JobOut:
    job = job_service.get_job(db, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job_service.job_to_out(job, job_service.get_open_action_for_job(db, job.id))
