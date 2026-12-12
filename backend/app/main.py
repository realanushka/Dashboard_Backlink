from __future__ import annotations

import json
import uuid
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db, init_db
from app.routers import actions_routes, agent1_routes, agent2_routes, jobs_routes
from app.services import jobs as job_service

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
DEMO = ROOT / "demo"
LIVE_DIR = ROOT / "data" / "demo_live"


class DemoPublishIn(BaseModel):
    kind: str = "blog"
    title: str = ""
    body_html: str = ""
    business_name: str = ""
    city: str = ""
    country: str = ""
    website: str = ""
    description: str = Field(default="")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Backlink Dashboard", version="0.4.0")

    @app.on_event("startup")
    def _startup() -> None:
        init_db()
        LIVE_DIR.mkdir(parents=True, exist_ok=True)

    app.include_router(jobs_routes.router)
    app.include_router(actions_routes.router)
    app.include_router(agent1_routes.router)
    app.include_router(agent2_routes.router)

    if FRONTEND.exists():
        app.mount("/static", StaticFiles(directory=str(FRONTEND / "static")), name="static")

    @app.get("/health")
    def health() -> dict:
        return {"ok": True}

    @app.get("/demo/otp", response_class=HTMLResponse)
    def demo_otp_page() -> HTMLResponse:
        html = (DEMO / "otp.html").read_text(encoding="utf-8")
        html = html.replace("{{DEMO_OTP_CODE}}", settings.demo_otp_code)
        return HTMLResponse(html)

    @app.get("/demo/agent2/blog", response_class=HTMLResponse)
    def demo_agent2_blog() -> HTMLResponse:
        html = (DEMO / "agent2_blog.html").read_text(encoding="utf-8")
        html = html.replace("{{DEMO_OTP_CODE}}", settings.demo_otp_code)
        return HTMLResponse(html)

    @app.get("/demo/agent2/listing", response_class=HTMLResponse)
    def demo_agent2_listing() -> HTMLResponse:
        html = (DEMO / "agent2_listing.html").read_text(encoding="utf-8")
        html = html.replace("{{DEMO_OTP_CODE}}", settings.demo_otp_code)
        return HTMLResponse(html)

    @app.post("/demo/agent2/publish")
    def demo_agent2_publish(body: DemoPublishIn) -> dict:
        LIVE_DIR.mkdir(parents=True, exist_ok=True)
        item_id = uuid.uuid4().hex[:12]
        if body.kind == "listing":
            if not body.business_name or not body.website:
                raise HTTPException(status_code=400, detail="business_name and website required")
            html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>{body.business_name}</title></head>
<body>
<h1>{body.business_name}</h1>
<p>{body.city}, {body.country}</p>
<p>{body.description}</p>
<p>Website: <a href="{body.website}">{body.website}</a></p>
</body></html>"""
            meta = {
                "kind": "listing",
                "business_name": body.business_name,
                "website": body.website,
            }
        else:
            if not body.title or not body.body_html:
                raise HTTPException(status_code=400, detail="title and body_html required")
            html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>{body.title}</title></head>
<body>
<article>
<h1>{body.title}</h1>
{body.body_html}
</article>
</body></html>"""
            meta = {"kind": "blog", "title": body.title}

        (LIVE_DIR / f"{item_id}.html").write_text(html, encoding="utf-8")
        (LIVE_DIR / f"{item_id}.json").write_text(json.dumps(meta), encoding="utf-8")
        live_path = f"/demo/agent2/live/{item_id}"
        return {"id": item_id, "live_url": live_path, "public_url": settings.public_base_url.rstrip("/") + live_path}

    @app.get("/demo/agent2/live/{item_id}", response_class=HTMLResponse)
    def demo_agent2_live(item_id: str) -> HTMLResponse:
        safe = "".join(c for c in item_id if c.isalnum())
        path = LIVE_DIR / f"{safe}.html"
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Live page not found")
        return HTMLResponse(path.read_text(encoding="utf-8"))

    def _html(name: str) -> FileResponse:
        path = FRONTEND / name
        if not path.exists():
            raise HTTPException(status_code=404)
        return FileResponse(
            path,
            headers={
                "Cache-Control": "no-store, no-cache, must-revalidate",
                "Pragma": "no-cache",
            },
        )

    @app.get("/")
    def home():
        return _html("index.html")

    @app.get("/login")
    def login_redirect():
        return RedirectResponse("/", status_code=302)

    @app.get("/remote/{token}")
    def remote_screen(token: str, db: Session = Depends(get_db)):
        action = job_service.get_action_by_token(db, token)
        if not action or action.status != "open":
            raise HTTPException(status_code=404, detail="Remote screen link expired or invalid")
        return _html("remote.html")

    @app.get("/api/remote/{token}")
    def remote_meta(token: str, db: Session = Depends(get_db)) -> dict:
        action = job_service.get_action_by_token(db, token)
        if not action or action.status != "open":
            raise HTTPException(status_code=404, detail="Remote screen link expired or invalid")
        return {
            "action": job_service.action_to_out(action).model_dump(mode="json"),
            "novnc_url": settings.novnc_public_url,
        }

    @app.get("/api/status")
    def status() -> dict:
        return {
            "ok": True,
            "user": "local",
            "open_actions": 0,
            "max_browsers": settings.max_browsers,
            "auth_required": False,
        }

    return app


app = create_app()
