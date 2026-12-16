from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    dashboard_user: str = "admin"
    dashboard_password: str = "change-me"
    secret_key: str = "dev-secret-change-me"

    database_url: str = "postgresql+psycopg2://dashboard:dashboard@db:5432/dashboard"
    redis_url: str = "redis://redis:6379/0"

    browser_cdp_url: str = "http://browser:4444"
    selenium_url: str = "http://browser:4444/wd/hub"
    novnc_public_url: str = "/novnc/vnc.html?autoconnect=1&resize=scale&path=novnc/websockify"
    remote_screen_timeout_min: int = 15
    max_browsers: int = 2
    remote_screen_token_ttl_min: int = 60

    # Agent 1: "chrome" = httpx (no Obscura). "obscura" = Obscura fetch/CDP.
    agent1_browser: str = "chrome"
    obscura_exe: str = r"D:\Market\Obscura\dist\bin\obscura.exe"
    obscura_cdp_url: str = "ws://host.docker.internal:9222/devtools/browser"
    obscura_fetch_url: str = "http://host.docker.internal:9333"

    ollama_base_url: str = "http://ollama:11434"
    searxng_url: str = "http://searxng:8080"

    site_limit: int = 10
    # How many Agent 1 URLs to research at once (Obscura fetch bridge is threaded).
    research_concurrency: int = 4
    demo_otp_code: str = "123456"

    app_host: str = "0.0.0.0"
    app_port: int = 8000
    public_base_url: str = "http://localhost:8000"

    session_cookie: str = "dashboard_session"
    session_max_age: int = 60 * 60 * 12


@lru_cache
def get_settings() -> Settings:
    return Settings()
