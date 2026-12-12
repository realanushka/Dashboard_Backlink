FROM mcr.microsoft.com/playwright/python:v1.49.1-jammy

USER root
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    xvfb \
    x11vnc \
    novnc \
    websockify \
    fluxbox \
    procps \
    curl \
    && rm -rf /var/lib/apt/lists/*

RUN CHROME=$(find /ms-playwright -type f -name chrome -path "*/chrome-linux*/chrome" | head -n1) \
    && test -n "$CHROME" \
    && ln -sf "$CHROME" /usr/local/bin/chromium \
    && chromium --version

COPY start.sh /start.sh
RUN chmod +x /start.sh

EXPOSE 9222 6080

CMD ["/start.sh"]
