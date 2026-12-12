from __future__ import annotations

import datetime as dt
import uuid

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    agent: Mapped[str] = mapped_column(String(64), default="demo")
    kind: Mapped[str] = mapped_column(String(64), default="demo_otp")
    status: Mapped[str] = mapped_column(String(32), default="queued", index=True)
    # queued | running | waiting_for_user | completed | failed | skipped | cancelled
    title: Mapped[str] = mapped_column(String(255), default="Demo OTP job")
    site_name: Mapped[str] = mapped_column(String(255), default="Demo Site")
    site_url: Mapped[str] = mapped_column(String(1024), default="")
    message: Mapped[str] = mapped_column(Text, default="")
    error: Mapped[str] = mapped_column(Text, default="")
    result: Mapped[dict] = mapped_column(JSONB, default=dict)
    progress: Mapped[dict] = mapped_column(JSONB, default=dict)
    idempotency_key: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    browser_slot: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    started_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    actions: Mapped[list[ActionNeeded]] = relationship(back_populates="job", cascade="all, delete-orphan")


class ActionNeeded(Base):
    __tablename__ = "actions_needed"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("jobs.id"), index=True)
    status: Mapped[str] = mapped_column(String(32), default="open", index=True)
    # open | done | skipped | cancelled | timed_out
    reason: Mapped[str] = mapped_column(String(64), default="otp")
    instruction: Mapped[str] = mapped_column(Text, default="Enter the OTP shown on the page.")
    site_name: Mapped[str] = mapped_column(String(255), default="")
    panel_fields: Mapped[dict] = mapped_column(JSONB, default=dict)
    submitted_values: Mapped[dict] = mapped_column(JSONB, default=dict)
    # Never store OTPs long-term: worker clears after use; API redacts in responses after consume.
    screen_token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    screen_token_expires_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    timeout_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    resolved_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    job: Mapped[Job] = relationship(back_populates="actions")
