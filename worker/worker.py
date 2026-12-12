"""Background job worker. Survives browser close; re-queues unfinished running jobs on start."""
from __future__ import annotations

import json
import logging
import os
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from selenium import webdriver  # noqa: E402
from selenium.webdriver.chrome.options import Options  # noqa: E402
from selenium.webdriver.common.by import By  # noqa: E402
from selenium.webdriver.support import expected_conditions as EC  # noqa: E402
from selenium.webdriver.support.ui import WebDriverWait  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.db import SessionLocal, init_db  # noqa: E402
from app.models import Job, utcnow  # noqa: E402
from app.redis_client import blocking_dequeue, wait_for_action  # noqa: E402
from app.services import jobs as job_service  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("worker")


def _public_demo_url() -> str:
    settings = get_settings()
    base = os.environ.get("DEMO_BASE_URL") or settings.public_base_url
    return base.rstrip("/") + "/demo/otp"


def _selenium_url() -> str:
    settings = get_settings()
    return os.environ.get("SELENIUM_URL") or settings.selenium_url


def _make_driver():
    options = Options()
    options.add_argument("--window-size=1280,800")
    options.add_argument("--disable-dev-shm-usage")
    return webdriver.Remote(command_executor=_selenium_url(), options=options)


def run_demo_otp(job: Job) -> None:
    settings = get_settings()
    db = SessionLocal()
    driver = None
    try:
        job = db.query(Job).filter(Job.id == job.id).one()
        job.status = "running"
        job.started_at = job.started_at or utcnow()
        job.message = "Opening demo OTP page"
        job.progress = {"step": "open_page"}
        db.commit()

        demo_url = _public_demo_url()
        driver = _make_driver()
        driver.get(demo_url)
        WebDriverWait(driver, 30).until(EC.presence_of_element_located((By.ID, "otp")))

        action = job_service.create_action_needed(
            db,
            job,
            reason="otp",
            instruction=(
                "A fake OTP field is open on the Remote Screen. "
                f"Enter code {settings.demo_otp_code} in the panel (or type it on the screen), then click Done."
            ),
            panel_fields={
                "otp": {
                    "label": "One-time code",
                    "type": "text",
                    "required": True,
                    "placeholder": "6-digit code",
                }
            },
        )
        log.info("Job %s waiting for user action %s", job.id, action.id)

        timeout_sec = max(30, settings.remote_screen_timeout_min * 60)
        payload = wait_for_action(str(action.id), timeout_sec)
        db.refresh(action)
        db.refresh(job)

        if not payload:
            action.status = "timed_out"
            action.resolved_at = utcnow()
            job.status = "waiting_for_user"
            job.message = "Timed out waiting for user; marked waiting_for_user"
            job.progress = {"step": "timed_out"}
            db.commit()
            return

        data = json.loads(payload)
        decision = data.get("decision", "done")
        values = data.get("values") or {}

        if decision != "done":
            return

        otp = str(values.get("otp", "")).strip()
        if otp:
            field = driver.find_element(By.ID, "otp")
            field.clear()
            field.send_keys(otp)
        driver.find_element(By.ID, "submit").click()

        WebDriverWait(driver, 10).until(
            lambda d: "ok" in (d.find_element(By.ID, "result").get_attribute("class") or "")
            or "err" in (d.find_element(By.ID, "result").get_attribute("class") or "")
        )
        result_el = driver.find_element(By.ID, "result")
        ok = "ok" in (result_el.get_attribute("class") or "")
        if ok:
            job.status = "completed"
            job.message = "Demo OTP accepted; job continued"
            job.result = {"verified": True, "demo_url": demo_url}
            job.progress = {"step": "completed"}
            job.finished_at = utcnow()
        else:
            job.status = "failed"
            job.error = result_el.text or "OTP verification failed"
            job.message = "OTP check failed"
            job.progress = {"step": "otp_failed"}
            job.finished_at = utcnow()
        db.commit()
    except Exception as exc:  # noqa: BLE001
        log.exception("Demo job failed")
        job = db.query(Job).filter(Job.id == job.id).one()
        job.status = "failed"
        job.error = str(exc)
        job.message = "Worker error"
        job.finished_at = utcnow()
        db.commit()
    finally:
        if driver is not None:
            try:
                driver.quit()
            except Exception:  # noqa: BLE001
                pass
        db.close()


def process_job(job_id: str) -> None:
    db = SessionLocal()
    try:
        job = db.query(Job).filter(Job.id == uuid.UUID(job_id)).first()
        if not job:
            log.warning("Job %s not found", job_id)
            return
        if job.status in {"completed", "failed", "skipped", "cancelled"}:
            log.info("Skip terminal job %s (%s)", job_id, job.status)
            return
        if job.status == "waiting_for_user":
            log.info("Skip waiting job %s until user returns / new job", job_id)
            return
        # Re-check right before start (Cancel while still queued)
        db.refresh(job)
        if job.status == "cancelled":
            log.info("Skip cancelled job %s", job_id)
            return
        if job.kind == "demo_otp":
            run_demo_otp(job)
        elif job.kind == "site_finder":
            from site_finder import run_site_finder

            run_site_finder(job)
        elif job.kind == "backlink_creator":
            from backlink_creator import run_backlink_creator

            run_backlink_creator(job, _make_driver)
        else:
            job.status = "failed"
            job.error = f"Unknown job kind: {job.kind}"
            job.finished_at = utcnow()
            db.commit()
    finally:
        db.close()


def main() -> None:
    init_db()
    db = SessionLocal()
    try:
        n = job_service.reclaim_unfinished_jobs(db)
        log.info("Re-queued %s unfinished running jobs", n)
    finally:
        db.close()

    log.info("Worker started; Selenium=%s", _selenium_url())
    while True:
        job_id = blocking_dequeue(timeout=5)
        if not job_id:
            continue
        log.info("Dequeued job %s", job_id)
        process_job(job_id)
        time.sleep(0.2)


if __name__ == "__main__":
    main()
