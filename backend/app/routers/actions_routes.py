from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_db
from app.models import ActionNeeded
from app.schemas import ActionOut, ActionSubmitRequest, StatusOut
from app.services import jobs as job_service

router = APIRouter(prefix="/api/actions", tags=["actions"])


@router.get("/open", response_model=list[ActionOut])
def open_actions(db: Annotated[Session, Depends(get_db)]) -> list[ActionOut]:
    return [job_service.action_to_out(a) for a in job_service.list_open_actions(db)]


@router.get("/status", response_model=StatusOut)
def action_status(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> StatusOut:
    return StatusOut(
        ok=True,
        user="local",
        open_actions=job_service.count_open_actions(db),
        max_browsers=settings.max_browsers,
    )


@router.post("/{action_id}/submit", response_model=ActionOut)
def submit_action(
    action_id: uuid.UUID,
    body: ActionSubmitRequest,
    db: Annotated[Session, Depends(get_db)],
) -> ActionOut:
    action = db.query(ActionNeeded).filter(ActionNeeded.id == action_id).first()
    if not action:
        raise HTTPException(status_code=404, detail="Action not found")
    if action.status != "open":
        raise HTTPException(status_code=400, detail="Action already resolved")
    if body.decision not in {"done", "skip", "cancel"}:
        raise HTTPException(status_code=400, detail="decision must be done, skip, or cancel")
    updated = job_service.resolve_action(db, action, decision=body.decision, values=body.values)
    return job_service.action_to_out(updated)
