"""Agent 1 Site Finder worker logic."""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from app.models import Job, utcnow
from app.services.reports import (
    all_reports_markdown,
    bucket_free_sites,
    cf_protected_markdown,
    cloudflare_markdown,
    criteria_markdown,
    extracted_markdown,
    free_sites_markdown,
)
from app.services.site_research import research_site
from app.services.url_extract import extract_urls_from_files, prioritize_extracted
from app.db import SessionLocal

log = logging.getLogger("worker.site_finder")


def _research_one(item: dict) -> dict:
    row = research_site(item.get("site_name") or "", item.get("url") or "", item.get("notes") or "")
    if item.get("signals"):
        row["source_signals"] = item.get("signals")
    if item.get("status"):
        row["source_status"] = item.get("status")
    return row


def run_site_finder(job: Job) -> None:
    db = SessionLocal()
    try:
        job = db.query(Job).filter(Job.id == job.id).one()
        if job.status == "cancelled":
            log.info("Site Finder job %s already cancelled; not starting", job.id)
            return
        job.status = "running"
        job.started_at = job.started_at or utcnow()
        job.message = "Extracting URLs from uploads"
        progress = dict(job.progress or {})
        job.progress = {**progress, "step": "extract"}
        db.commit()

        upload_dir = Path(progress.get("upload_dir") or "")
        all_sites = bool(progress.get("all_sites"))
        range_from = max(1, int(progress.get("range_from") or 1))
        range_to = max(range_from, int(progress.get("range_to") or progress.get("site_limit") or 20))
        if not upload_dir.is_dir():
            job.status = "failed"
            job.error = f"Upload folder missing: {upload_dir}"
            job.message = "Upload folder missing"
            job.finished_at = utcnow()
            db.commit()
            return

        paths = sorted(
            p
            for p in upload_dir.iterdir()
            if p.suffix.lower() in {".md", ".csv", ".xlsx", ".xls"} and p.is_file()
        )
        extracted = prioritize_extracted(extract_urls_from_files(paths))
        extracted_preview = [
            {
                "site_name": e.get("site_name"),
                "url": e.get("url"),
                "signals": e.get("signals") or "",
                "status": e.get("status") or "",
            }
            for e in extracted[:200]
        ]
        # Slice which extracted URLs to research (1-based inclusive), or all
        if all_sites:
            to_check = list(extracted)
            range_from, range_to = (1, len(extracted)) if extracted else (0, 0)
        else:
            start_i = min(range_from, len(extracted) + 1)
            end_i = min(range_to, len(extracted))
            to_check = extracted[start_i - 1 : end_i] if extracted and end_i >= start_i else []
            range_from, range_to = (start_i, end_i) if to_check else (0, 0)
        site_limit = len(to_check)

        # Expose extract immediately so the UI shows URLs while research runs
        job.result = {
            **(job.result or {}),
            "extracted_count": len(extracted),
            "site_limit": site_limit,
            "range_from": range_from,
            "range_to": range_to,
            "all_sites": all_sites,
            "extracted_urls": extracted_preview,
            "filenames": progress.get("filenames") or [],
        }
        job.progress = {
            **progress,
            "step": "research",
            "extracted_count": len(extracted),
            "to_check": site_limit,
            "range_from": range_from,
            "range_to": range_to,
            "all_sites": all_sites,
            "site_limit": site_limit,
        }
        if all_sites:
            job.message = f"Extracted {len(extracted)} unique URLs; researching all {site_limit}"
        else:
            job.message = (
                f"Extracted {len(extracted)} unique URLs; researching #{range_from}–#{range_to} "
                f"({site_limit} sites)"
            )
        db.commit()
        workers = max(1, min(int(progress.get("research_concurrency") or 4), 8))
        researched: list[dict] = [None] * len(to_check)  # type: ignore[list-item]
        done = 0
        log.info("Researching %s URLs with concurrency=%s", len(to_check), workers)
        job.message = (
            f"Extracted {len(extracted)} URLs — researching {len(to_check)} "
            f"(×{workers} parallel)"
        )
        job.progress = {
            **(job.progress or {}),
            "step": "research",
            "checked": 0,
            "to_check": len(to_check),
            "extracted_count": len(extracted),
            "research_concurrency": workers,
        }
        db.commit()

        cancelled_mid = False
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(_research_one, item): idx for idx, item in enumerate(to_check)}
            for fut in as_completed(futures):
                # Honor Cancel from History (queued/running jobs)
                db.refresh(job)
                if job.status == "cancelled":
                    cancelled_mid = True
                    for pending in futures:
                        pending.cancel()
                    log.info("Site Finder job %s cancelled mid-research at %s/%s", job.id, done, len(to_check))
                    break
                idx = futures[fut]
                try:
                    row = fut.result()
                except Exception as exc:  # noqa: BLE001
                    item = to_check[idx]
                    row = {
                        "site_name": item.get("site_name") or "",
                        "url": item.get("url") or "",
                        "error": f"{type(exc).__name__}: {exc}",
                        "free_backlink": "Unclear",
                        "cloudflare_status": "unverified",
                        "criteria": "Other",
                    }
                researched[idx] = row
                done += 1
                log.info("Research %s/%s %s", done, len(to_check), row.get("url"))
                job.progress = {
                    **(job.progress or {}),
                    "step": "research",
                    "checked": done,
                    "to_check": len(to_check),
                    "extracted_count": len(extracted),
                    "research_concurrency": workers,
                    "current_url": row.get("url"),
                }
                job.message = (
                    f"Extracted {len(extracted)} URLs — checked {done}/{len(to_check)} "
                    f"(×{workers}): {row.get('site_name')}"
                )
                db.commit()

        if cancelled_mid:
            job.status = "cancelled"
            job.message = f"Cancelled by user after checking {done}/{len(to_check)}"
            job.finished_at = job.finished_at or utcnow()
            job.progress = {**(job.progress or {}), "step": "cancelled", "checked": done}
            db.commit()
            return

        researched = [r for r in researched if r is not None]

        # Free report: Yes and Unclear (still useful); exclude clear No
        free_sites = [r for r in researched if r.get("free_backlink") in {"Yes", "Unclear"}]

        # Cloudflare sections only for free candidates (per STEP 3: check every free site)
        cf_not, cf_yes, cf_unk = [], [], []
        for r in free_sites:
            status = r.get("cloudflare_status") or "unverified"
            if status == "not_protected":
                cf_not.append(r)
            elif status == "protected":
                cf_yes.append(r)
            else:
                cf_unk.append(r)

        cloudflare = {
            "not_protected": cf_not,
            "protected": cf_yes,
            "unverified": cf_unk,
        }
        by_criteria = bucket_free_sites(free_sites)

        out_dir = Path(__file__).resolve().parents[1] / "data" / "jobs" / str(job.id)
        out_dir.mkdir(parents=True, exist_ok=True)
        filenames = progress.get("filenames") or []
        paths = {
            "extracted_md": out_dir / "extracted-urls.md",
            "free_md": out_dir / "free-sites.md",
            "blog_md": out_dir / "blog-posting.md",
            "listing_md": out_dir / "business-listing.md",
            "website_md": out_dir / "website-creation.md",
            "not_cf_md": out_dir / "not-cloudflare.md",
            "cloudflare_md": out_dir / "cloudflare.md",
            "blog_cf_md": out_dir / "blog-cf-protected.md",
            "listing_cf_md": out_dir / "listing-cf-protected.md",
            "website_cf_md": out_dir / "website-cf-protected.md",
            "all_md": out_dir / "agent1-full-report.md",
        }
        paths["extracted_md"].write_text(
            extracted_markdown(extracted_preview, job_id=str(job.id), total=len(extracted)),
            encoding="utf-8",
        )
        paths["free_md"].write_text(free_sites_markdown(free_sites, job_id=str(job.id)), encoding="utf-8")
        paths["blog_md"].write_text(
            criteria_markdown(
                by_criteria["blog_posting"],
                title="Blog Posting — free & not Cloudflare-protected",
                job_id=str(job.id),
            ),
            encoding="utf-8",
        )
        paths["listing_md"].write_text(
            criteria_markdown(
                by_criteria["business_listing"],
                title="Business Listing — free & not Cloudflare-protected",
                job_id=str(job.id),
            ),
            encoding="utf-8",
        )
        paths["website_md"].write_text(
            criteria_markdown(
                by_criteria["website_creation"],
                title="Website Creation — free & not Cloudflare-protected",
                job_id=str(job.id),
            ),
            encoding="utf-8",
        )
        paths["not_cf_md"].write_text(
            criteria_markdown(
                by_criteria["not_cloudflare"],
                title="Not Cloudflare-protected — free sites",
                job_id=str(job.id),
            ),
            encoding="utf-8",
        )
        paths["cloudflare_md"].write_text(cloudflare_markdown(cloudflare, job_id=str(job.id)), encoding="utf-8")
        paths["blog_cf_md"].write_text(
            cf_protected_markdown(
                by_criteria["blog_cf_protected"],
                title="Blog Posting — free but Cloudflare-protected",
                job_id=str(job.id),
            ),
            encoding="utf-8",
        )
        paths["listing_cf_md"].write_text(
            cf_protected_markdown(
                by_criteria["listing_cf_protected"],
                title="Business Listing — free but Cloudflare-protected",
                job_id=str(job.id),
            ),
            encoding="utf-8",
        )
        paths["website_cf_md"].write_text(
            cf_protected_markdown(
                by_criteria["website_cf_protected"],
                title="Website Creation — free but Cloudflare-protected",
                job_id=str(job.id),
            ),
            encoding="utf-8",
        )
        paths["all_md"].write_text(
            all_reports_markdown(
                job_id=str(job.id),
                filenames=filenames,
                extracted=extracted_preview,
                extracted_count=len(extracted),
                free_sites=free_sites,
                buckets=by_criteria,
                cloudflare=cloudflare,
            ),
            encoding="utf-8",
        )

        job.result = {
            "extracted_count": len(extracted),
            "checked_count": len(researched),
            "site_limit": site_limit,
            "extracted_urls": extracted_preview,
            "sites": researched,
            "free_sites": free_sites,
            "by_criteria": by_criteria,
            "cloudflare": cloudflare,
            "reports": {k: str(v) for k, v in paths.items()},
            "filenames": filenames,
        }
        job.status = "completed"
        job.message = (
            f"Done. Extracted {len(extracted)}, checked {len(researched)}. "
            f"Blog {len(by_criteria['blog_posting'])}, "
            f"Listing {len(by_criteria['business_listing'])}, "
            f"Website {len(by_criteria['website_creation'])} (free+not-CF)."
        )
        job.progress = {**(job.progress or {}), "step": "completed", "extracted_count": len(extracted)}
        job.finished_at = utcnow()
        db.commit()
    except Exception as exc:  # noqa: BLE001
        log.exception("Site Finder failed")
        job = db.query(Job).filter(Job.id == job.id).one()
        job.status = "failed"
        job.error = str(exc)
        job.message = "Site Finder error"
        job.finished_at = utcnow()
        db.commit()
    finally:
        db.close()
