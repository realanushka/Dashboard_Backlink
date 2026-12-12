# Browser service

Compose uses the prebuilt image `selenium/standalone-chrome` (WebDriver `:4444`, noVNC `:7900`).

A custom Dockerfile that installs Xvfb/noVNC via `apt` is **not** used by default, because some networks block Ubuntu package mirrors (HTTP 403). Keep this folder for a future custom browser image if needed.
