#!/usr/bin/env bash
set -euo pipefail

export DISPLAY=:99

find_chrome() {
  if command -v chromium >/dev/null 2>&1; then command -v chromium; return; fi
  if command -v chromium-browser >/dev/null 2>&1; then command -v chromium-browser; return; fi
  if command -v google-chrome >/dev/null 2>&1; then command -v google-chrome; return; fi
  find /ms-playwright -type f -name chrome -path "*/chrome-linux*/chrome" 2>/dev/null | head -n1
}

CHROME_BIN="$(find_chrome)"
if [ -z "${CHROME_BIN}" ]; then
  echo "[browser] ERROR: no Chromium binary found"
  exit 1
fi
echo "[browser] using ${CHROME_BIN}"

echo "[browser] starting Xvfb"
Xvfb :99 -screen 0 1280x800x24 -ac +extension RANDR >/tmp/xvfb.log 2>&1 &
sleep 1

echo "[browser] starting window manager"
fluxbox >/tmp/fluxbox.log 2>&1 &

echo "[browser] starting x11vnc"
x11vnc -display :99 -forever -shared -rfbport 5900 -nopw -xkb -repeat >/tmp/x11vnc.log 2>&1 &

echo "[browser] starting noVNC on :6080"
websockify --web=/usr/share/novnc 6080 localhost:5900 >/tmp/novnc.log 2>&1 &

PROFILE=/tmp/chrome-profile
mkdir -p "$PROFILE"

start_chrome() {
  "${CHROME_BIN}" \
    --no-sandbox \
    --disable-dev-shm-usage \
    --disable-gpu \
    --remote-debugging-address=0.0.0.0 \
    --remote-debugging-port=9222 \
    --user-data-dir="$PROFILE" \
    --window-size=1280,800 \
    --no-first-run \
    --no-default-browser-check \
    about:blank >/tmp/chromium.log 2>&1 &
}

echo "[browser] starting Chromium CDP on :9222"
start_chrome
sleep 2
echo "[browser] ready"

while true; do
  if ! curl -fsS "http://127.0.0.1:9222/json/version" >/dev/null 2>&1; then
    echo "[browser] CDP not healthy; restarting Chromium"
    start_chrome
    sleep 2
  fi
  sleep 5
done
