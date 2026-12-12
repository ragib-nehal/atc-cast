# The Pi's on-demand LiveATC player: Xvfb + Chromium + PulseAudio + ffmpeg, served by tuner.py.
FROM debian:bookworm-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        chromium ffmpeg pulseaudio pulseaudio-utils xvfb python3 ca-certificates fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10002 atc

WORKDIR /app
COPY tools/pi_relay/atc_relay.py ./tools/pi_relay/atc_relay.py
COPY tools/pi_capture/tuner.py ./tools/pi_capture/tuner.py
COPY deploy/capture-entrypoint.sh ./capture-entrypoint.sh

ENV XDG_RUNTIME_DIR=/tmp/runtime DISPLAY=:99 PYTHONUNBUFFERED=1
USER atc
EXPOSE 8790
ENTRYPOINT ["/bin/sh", "/app/capture-entrypoint.sh"]
