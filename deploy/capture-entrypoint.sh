#!/bin/sh
# Start a virtual display and a user PulseAudio server, then the tuner. Each tower gets its own
# null sink, created by the tuner when someone asks for it.
set -eu
mkdir -p "$XDG_RUNTIME_DIR" && chmod 700 "$XDG_RUNTIME_DIR"
Xvfb :99 -screen 0 1280x800x24 -nolisten tcp &
pulseaudio --daemonize=yes --exit-idle-time=-1 --disallow-exit --log-target=stderr
for _ in 1 2 3 4 5 6 7 8 9 10; do pactl info >/dev/null 2>&1 && break; sleep 0.5; done
exec python3 /app/tools/vm_capture/tuner.py --pages /config/pages.json \
    --token-file /run/secrets/relay_token --max-active "${MAX_ACTIVE:-2}" --chromium chromium \
    --chromium-flag=--no-sandbox --chromium-flag=--disable-dev-shm-usage "$@"
