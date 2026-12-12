# The public ATCCast Live service: python -m atc_input.public with CTranslate2 Whisper on the CPU.
# Build from the repository root: docker compose -f deploy/docker-compose.yml build
FROM python:3.12-slim-bookworm

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
# The tower catalog the service reads for each feed's area (src/atc_input/web.py: TOWERS_PATH).
COPY web/src/data/towers.json ./web/src/data/towers.json
RUN pip install --no-cache-dir ".[server]" \
    && useradd --create-home --uid 10001 atc

# Run from the source tree so the catalog path above resolves; the installed copy only brings the extras.
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1
USER atc
EXPOSE 8770
ENTRYPOINT ["python", "-m", "atc_input.public"]
