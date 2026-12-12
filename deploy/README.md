# Running ATCCast's server on the Pi

This is the runbook for whoever runs the hosted service behind `https://atccast.app`. It assumes
no knowledge of the rest of the project. The website itself is static files on Cloudflare
(Workers static assets, deployed by GitHub Actions). This machine supplies everything else:
Live (tower audio, transcripts, explanations, aircraft positions). Recordings are not served
from here: the site carries them as a saved replay, transcribed ahead of time
([REPLAY_RELEASE.md](../docs/guides/REPLAY_RELEASE.md)). ChatGPT reading is not offered on the hosted site.

```
Visitor ─► atccast.app (Cloudflare: the website)
        └► api.atccast.app ─► Cloudflare Tunnel ─► this Pi:
              cloudflared ─► api (transcribes, serves events) ─► capture (plays LiveATC in a hidden browser)
```

The site is for the project team. Share the link only within the team; the site and the API
ask search engines not to index them.

The U.S. towers page works without this machine, FAA notices and weather included: the
site's own Cloudflare Worker serves those (see
[LIVE_DATA_INTEGRATION.md](../docs/guides/LIVE_DATA_INTEGRATION.md)).

The Pi makes no inbound connections and opens no ports. The tunnel dials out to Cloudflare.

## What you need

- A Raspberry Pi 5 with 8 GB of memory, running 64-bit Raspberry Pi OS (Bookworm), wired
  Ethernet if possible, and at least 20 GB free. Any other 64-bit Linux machine works the same.
- From the project owner, sent privately (never in chat, an issue, or Git):
  - the **tunnel token** for the `atccast-pi` Cloudflare tunnel;
  - the converted Live model folder `whisper-large-v3-turbo-us-atc-v3-ct2-int8` from the team
    drive's `pi-setup-models/` folder;
  - LiveATC's **written permission record** for the feeds you will run.
- The API hostname is `api.atccast.app` and the site is `https://atccast.app`.
- About 1 GB of disk for the model.
- Optionally, OpenSky API client credentials for aircraft positions.

## 1. Install Docker

```sh
curl -fsSL https://get.docker.com -o get-docker.sh
less get-docker.sh          # read it before running it
sudo sh get-docker.sh
sudo usermod -aG docker "$USER"   # then log out and back in
docker compose version
```

## 2. Get the code

```sh
git clone https://github.com/ragib-nehal/atc-cast.git
cd atc-cast
git switch main                   # or the branch you were told to run
```

## 3. Lay out the data folder

The API reads one folder, mounted read-only. Pick a path, for example `/srv/atc-data`:

```
/srv/atc-data/
├── 00_governance/
│   ├── permissions/liveatc_team_2026-12-11.json         # example path for LiveATC's written permission
│   └── public_feeds.json                    # which feeds run (contains the relay token: keep private)
├── 05_model_cache/
│   └── whisper-large-v3-turbo-us-atc-v3-ct2-int8/       # the Live model folder, as received
```

```sh
sudo mkdir -p /srv/atc-data/00_governance/permissions /srv/atc-data/05_model_cache
sudo chown -R "$USER" /srv/atc-data
chmod 700 /srv/atc-data/00_governance
```

**The permission record.** A feed starts only if its record lists the feed's id and approves
each use. The API refuses to start with a message naming the feed and what is missing. The
record looks like this, and its contents must match what LiveATC granted in writing; never fill
it in from memory:

```json
{
  "source": "LiveATC.net",
  "granted_by": "<name and role at LiveATC>",
  "date": "YYYY-MM-DD",
  "evidence": "<where the written grant is kept>",
  "scope": "<the grant's wording, e.g. noncommercial use by project team members>",
  "audience": "team",
  "feeds": ["kjfk-twr", "katl-twr", "kord-twr", "klax-twr", "ksfo-twr"],
  "server_transcription": "approved",
  "transcript_delivery": "approved",
  "audio_delivery": "approved"
}
```

**The feeds list.** Project team members may use the Pi for noncommercial transcription of any
available LiveATC feed serving one of the 583 airports in the [U.S. tower catalog](../web/src/data/towers.json). Find the
actual LiveATC listen page for each feed you want to enable. Copy `deploy/public_feeds.example.json`
to `/srv/atc-data/00_governance/public_feeds.json`. For each enabled feed, set `airport` to
its ICAO code or, if the catalog has none, its FAA identifier. Set `permission` to the record's
path relative to the data folder and replace `<relay token>` with the token from step 4.
Every `id` here needs a matching listen page in `deploy/private/pages.json`.

The examples set up the demo's five towers: JFK, Atlanta, O'Hare, LAX and SFO. **Choose each
tower's feed** in `deploy/private/pages.json`: open the airport on LiveATC (the `listen_url` in
the feeds list), pick the tower feed you want, open its listen link and copy its `mount=` value
over the `<… tower mount>` placeholder. That stream is what Listen live plays for the airport;
nothing is chosen at run time. If two feeds name the same airport, the site plays the first one
listed. Five towers can be configured, but at most `ATC_MAX_ACTIVE` (default 2) play at once;
a visitor asking for another is told Live is busy and shown the towers that are on.

`audience` says who the grant covers (`team` or `public`); the API logs it for each feed at
startup. `audio_delivery` is needed only for feeds with `"rebroadcast": true` (visitors hear the
tower and can replay transmissions).

**The model.** Copy the Live model folder from the team drive's `pi-setup-models/` into
`05_model_cache/`, keeping its name and every file in it, `receipt.json` included. The API checks every file's
checksum before loading it and refuses a folder that does not match. The Recordings models and
clips are no longer needed here; a Pi set up earlier can delete
`05_model_cache/whisper-large-v3-turbo-uwb-v0.1-ct2-int8/`, `05_model_cache/whisper-large-v3-turbo-ct2-int8/`
and `app/`.

## 4. Private files and settings

```sh
cd deploy
mkdir -p private && chmod 700 private
openssl rand -hex 32 > private/relay_token        # the token the API uses to reach the capture service
cp pages.example.json private/pages.json          # feed id → LiveATC listen page
cp .env.example .env && chmod 600 .env
```

Edit `.env`:

| Setting | Value |
|---|---|
| `ATC_DATA_ROOT` | the data folder, for example `/srv/atc-data` |
| `ATC_API_HOST` | `api.atccast.app` (already set) |
| `ATC_SITE_ORIGIN` | `https://atccast.app` (already set) |
| `CLOUDFLARE_TUNNEL_TOKEN` | the tunnel token |
| `OPENSKY_CLIENT_ID`, `OPENSKY_CLIENT_SECRET` | recommended: an OpenSky API client (below) |

**OpenSky account.** Without one, aircraft positions refresh every 30 seconds on 400 credits a
day, which several towers' maps can use up. Create a free account at opensky-network.org, create an
API client on your account page, and put its client ID and secret in `.env`. Once it works,
`curl https://api.atccast.app/api/aircraft` shows `"authenticated": true` and positions refresh
every 10 seconds.

Leave the limits at their defaults for the first run. `deploy/.env` and `deploy/private/` are
ignored by Git; never commit them or paste them anywhere.

In the Cloudflare tunnel's public hostname, the service must be `http://api:8770`.
Whoever created the tunnel set this in the Cloudflare dashboard (Tunnels → `atccast-pi` → Routes).

## 5. Start it

```sh
docker compose up -d --build      # the first build takes a while on a Pi
docker compose ps                 # all three should become "healthy" or "running"
docker compose logs -f api        # Ctrl-C stops following, not the service
```

Check it from anywhere:

```sh
curl https://api.atccast.app/api/health
```

The reply lists the feeds, which are running now, and whether Live is on the air. Then open the website and press Listen live on each of the five towers once (a tower stuck on
"Connecting…" usually has a wrong mount in `pages.json`). The first transmission takes a little while: the
browser on the Pi has to open the feed first.

Send the project owner the `/api/health` reply and the first 50 lines of
`docker compose logs api capture`. Check the logs for tokens before sending them.

## Everyday commands

| To | Run (in `deploy/`) |
|---|---|
| See status | `docker compose ps` |
| Follow logs | `docker compose logs -f api capture` |
| Stop Live, keep everything else | `docker compose stop capture` |
| Stop everything | `docker compose down` |
| Update to new code | `git pull && docker compose up -d --build` |
| Change settings | edit `.env`, then `docker compose up -d` |

Saved transcripts and raw model output go in the `runs` volume, for the team's own review. Live
runs are deleted after `ATC_RETAIN_DAYS`. Visitors can replay a Live transmission's audio only on
feeds approved for audio delivery; transcripts on disk are never served.

## See the capture browser (VNC)

Each tower plays in its own Chromium window on the capture container's hidden screen (Xvfb `:99`).
When LiveATC shows its "Verify you are human" check there, a person has to pass it by hand. Never
automate it. The Pi's own desktop (WayVNC on port 5900, signed in with your Pi account password) is
a different screen and does not show these windows. To see them, start a temporary VNC server on
that screen, reach it through SSH, and remove it when you are done. No port is opened on the Pi.

1. On the Pi (`ssh <you>@<pi>` over Tailscale), build a throwaway image from the capture image:

   ```sh
   printf 'FROM atccast-capture:latest\nUSER root\nRUN apt-get update && apt-get install -y --no-install-recommends x11vnc && rm -rf /var/lib/apt/lists/*\nUSER atc\nENTRYPOINT []\n' \
     | docker build -q -t atc-vnc:temp -
   ```

2. Start it on the capture container's network with a fresh password. `-noshm` is required: the
   temporary container does not share the capture container's memory. Note the password; never
   reuse or commit it.

   ```sh
   PW=$(LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c 8); echo "VNC password: $PW"
   docker run -d --rm --name atc-vnc --network container:atccast-capture-1 -e DISPLAY=:99 -e PW="$PW" \
     --memory 256m atc-vnc:temp sh -c 'x11vnc -storepasswd "$PW" /tmp/p >/dev/null 2>&1 &&
       exec x11vnc -display :99 -rfbauth /tmp/p -rfbport 5901 -forever -shared -noxdamage -noshm -quiet'
   docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' atccast-capture-1
   ```

3. On your computer, open a tunnel to that address (the last command printed it, for example
   `172.18.0.2`), and leave it running:

   ```sh
   ssh -N -L 127.0.0.1:5911:<capture IP>:5901 <you>@<pi>
   ```

4. Open `vnc://localhost:5911` in a VNC viewer (on a Mac, Screen Sharing: `open vnc://localhost:5911`).
   Enter the password from step 2 and leave any username blank. Pass the check in the tower's
   window; if the page then says "playing" but stays silent, press Pause, then Play.

5. Clean up: close the viewer, stop the tunnel (Ctrl-C), then on the Pi:

   ```sh
   docker rm -f atc-vnc && docker rmi atc-vnc:temp
   ```

## Transcribe on a GPU

The Pi is far too slow for Whisper large-v3-turbo on its own: a 3-second transmission took about
200 seconds on its CPU, while a Pascal TITAN X takes about 0.9 seconds. A team GPU machine can do the
transcription instead. It runs a worker that asks the API for clips over HTTPS
(`https://api.atccast.app/api/asr/next`) and posts the transcripts back, so it needs only outbound
HTTPS: no tunnel, VPN or open port. When no worker has asked for 45 seconds, or a clip waits 15
seconds, the API transcribes on the Pi as before. Each record's `asr_backend` says which one ran.

**On the Pi:** put a token in `deploy/.env` and restart the API.

```sh
echo "ATC_ASR_WORKER_TOKEN=$(openssl rand -hex 32)" >> .env
docker compose up -d api      # the log says "Model … loaded (GPU worker first)"
```

**On the GPU machine** (Linux, NVIDIA driver for CUDA 12, Python 3.11 or newer):

```sh
uv venv -p 3.12 ~/atc-asr-venv
uv pip install -p ~/atc-asr-venv/bin/python "faster-whisper==1.2.1" "ctranslate2==4.9.2" "av==18.1.1" \
  nvidia-cublas-cu12 "nvidia-cudnn-cu12==9.*"
mkdir -p ~/atc-data/05_model_cache            # copy the model folders here, unchanged
# put the same token in ~/atc-data/worker_token (chmod 600), and the repo's src/ in ~/atc-cast-src
export LD_LIBRARY_PATH=$(~/atc-asr-venv/bin/python -c "import os,nvidia.cublas,nvidia.cudnn;print(os.path.dirname(nvidia.cublas.__path__[0])+'/cublas/lib:'+os.path.dirname(nvidia.cudnn.__path__[0])+'/cudnn/lib')")
CUDA_DEVICE_ORDER=PCI_BUS_ID PYTHONPATH=~/atc-cast-src/src ~/atc-asr-venv/bin/python -m atc_input.remote_asr \
  --api https://api.atccast.app --data-root ~/atc-data --token-file ~/atc-data/worker_token \
  --model us-atc-v3-ct2-int8 --model uwb-ct2-int8 --device cuda --device-index 2 --compute-type float32
```

The worker checks every model file's checksum like the API does, and only gets clips for the
models it loaded. Pick a card CTranslate2 supports (`--device-index`, in PCI order): Maxwell cards
fail with "invalid device ordinal"; Pascal cards run only `float32`, newer cards also `int8`.
Keep it running with cron (`*/2 * * * *` a script that starts it when `pgrep` finds none), since
user services stop at logout.

## Measure before raising limits

The Pi is slow for speech recognition, and each transmission costs a full pass of the model.
Before raising `ATC_MAX_ACTIVE`, watch a busy hour with two towers on:

- In `docker compose logs api`, the time from a transmission's end to its transcript should stay
  well under the gap between transmissions. If transcripts fall further and further behind,
  stay at one tower.
- `docker stats` shows memory. If the API nears its limit, lower the tower count, not the limit.
- Each listener of the relayed audio uses about 256 kbit/s of upload. Set
  `ATC_AUDIO_LISTENERS` to what your upload carries, leaving room for everything else.

Write what you measured in the team's report before changing a limit.

## When something is wrong

| You see | Likely cause |
|---|---|
| The API exits at startup, naming a feed and permission | the record doesn't list the feed or doesn't approve a use: fix the record, never the check |
| The API exits with a checksum error | the model folder is incomplete or a different version: copy it again |
| Health works but a tower stays on "Connecting…" | `docker compose logs capture`: the LiveATC page may have changed or the feed is down |
| The site says "busy" | the tower limit is reached; that is working as intended |
| The site says "off the air" | outside `ATC_ON_AIR_HOURS` (Recordings still work; they don't use this machine) |
| `curl` to the API times out | `docker compose logs cloudflared`; check the tunnel token and hostname |
| The API exits with `Permission denied` on `/data/…` or `/runs/…` | the containers run as uid 10001 (api) and 10002 (capture): give them read access, e.g. `setfacl -m u:10001:rx /srv/atc-data/00_governance`, `setfacl -m u:10001:r` on the feeds list and record, `chmod -R a+rX` on the model and recording folders, and `setfacl -m u:10002:r deploy/private/pages.json deploy/private/relay_token` |
| Every tower stays silent; the capture screen shows "Verify you are human" | LiveATC's Cloudflare check. A person must pass it in that browser (see [See the capture browser (VNC)](#see-the-capture-browser-vnc)); never automate it. It returns whenever a tower's browser starts fresh. Ask LiveATC for direct stream access to remove it |
| The LiveATC page says "playing" but the tower is silent | the player stalled after the check: press Pause, then Play in that browser |
| Transcripts arrive minutes late | the Pi is transcribing on its CPU: start the GPU worker (above), or stay at one tower |
