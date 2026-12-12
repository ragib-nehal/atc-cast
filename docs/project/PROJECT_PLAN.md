# ATC Plain English Milestone Delivery Plan

**Version:** 1.1  
**Updated:** November 26, 2026  
**Horizon:** Six weeks  
**Team:** Four members, assigned below as A–D until names are added  
**Product authority:** [ATC_Plain_English_PRD.md](../product/ATC_Plain_English_PRD.md)

## 1. Outcome and operating rule

Deliver a working interactive educational demo for approved recorded ATC clips. A user can select and replay a clip, see the machine transcript and its provenance, inspect extracted commands and a faithful plain-English explanation, expand reviewed definitions, and see explicit uncertain or unsupported states.

Each phase has a minimum exit gate. The team may move to the next phase only when every gate item is evidenced, or when the documented reduced-scope path satisfies the same permission, safety, and evaluation boundaries. Extra time goes to the phase's stretch work; stretch work never delays a minimum gate.

### November 8 implementation note

Mohamed's data-intake work now covers local audio checks, source-review records,
grouped splits, and separate inference/reference files. See
[the handoff](../archive/DATA_HANDOFF_2026-11-08.md). Real-data import, the 30-clip pilot,
the ten-clip ASR trial, and the full one-clip slice remain open. No phase gate
has closed on the strength of synthetic software tests.

### November 26 scope decision: ASR fine-tuning

The team added LoRA fine-tuning of a pinned, pretrained Whisper checkpoint
as an ASR candidate experiment (issue #13). The workflow is in
[TRAINING.md](../guides/TRAINING.md) and [GPU_TRAINING.md](../guides/GPU_TRAINING.md). Mohamed
runs the Whisper large-v3-turbo experiment on the team's CUDA GPU. The
tiny.en profile is a local pipeline check.

- The pretrained model remains the default. A fine-tuned adapter is one more
  ASR candidate in M5. It is adopted only if validation evidence supports it:
  word error rate plus callsign and numeric-field accuracy against the
  untuned base on the same clips.
- Training an ASR model from scratch remains out of scope.
- Fine-tuning does not close or replace a Phase 1 gate. The ten-clip ASR
  trial (issue #4) and the one-clip slice (issue #5) stay open on their own
  evidence.
- Training uses the `uwb-v0.1` development split without the app and
  annotation-pilot recording groups. Model selection uses validation only.
  The project holdout stays locked until Phase 4 (issue #12).
- The holdout comes from the same corpus as the training data, separated by
  recording group. A fine-tuned result on it measures performance on unseen
  UWB-ATCC recordings, not other airports or phraseology. Report it as such.

### December 3 scope decision: clause-level understanding

Mohamed asked for the app to understand whole transmissions, not only altitude
and heading. `atc_input.understand` now splits every transcript into clauses:
- callsign and station
- altitude, heading, speed, direct-to, contact and frequency
- squawk, QNH, runway and approach clearances, ground
- report, expect, and request
- radar contact, acknowledgements, greetings, and dialogue

Each clause keeps its exact span and gets a plain-English line.

- **Nothing is dropped.** Words that match no clause are listed as "not matched
  to standard phraseology". Tone, jokes, and intent are not inferred.
- **Problems are flagged in their own words.** Mayday, pan-pan, emergency
  squawks, go-around, "unable", engine or fuel issues, and "negative" are flagged.
  Severity and cause are never guessed.
- **A full explanation is given only when** every word is covered, a controller
  addresses a callsign, there is at least one instruction, and nothing is flagged.
  Otherwise the strict altitude and heading status stands, and the clauses are still shown.
- **Bare altitudes count as feet only in US phraseology.**
- **Development coverage.** On the 5,593 development reference transcripts, 53% of
  controller and 31% of pilot transmissions are fully covered, and 73% of words
  overall. These are rule-development numbers, not an evaluation.

### December 3 decision: a second reading from the listener's ChatGPT plan

Mohamed chose to let each listener use their own ChatGPT plan, with no paid API,
for a second, language-model reading of a transmission. `atc_input.chatgpt`
implements OpenAI's open-source "Sign in with ChatGPT" flow:
- **Sign-in:** PKCE, loopback callback, `urn:uuid` host ID.
- **Tokens:** stored in `~/.config/atc-cast/` with owner-only permissions.
- **Requests:** go only to `/v1/responses`.

Guardrails:

- **Fails closed.** Nothing is sent unless the recording's manifest row says
  `external_processing_status: approved`. On December 3 Mohamed approved this for UWB-ATCC
  transcripts only (never audio). The source review was updated, the old one
  kept in `permissions/history/`, and the app honours a later approved review
  when its evidence checksum is intact. LiveATC audio never leaves the Mac.
  On 2026-12-03 the project lead decided that NYC live transcript text (never
  audio) may be read with the listener's own ChatGPT account, for internal
  testing only, with ChatGPT storage off. LiveATC's conditions restrict the
  original audio, not transcript text. The decision is retained in
  `permissions/liveatc_nyc_chatgpt_text_2026-12-03.txt`, and a feed must opt in
  with `external_processing` pointing at it.
- **Validated.** A part is dropped if its quoted words aren't in the transcript,
  if it has a number the words don't contain, or if it states a reason, mood, or
  intent. The raw reply is saved next to the run record. The rule-based clause
  reading stays the primary explanation.
- **Scope.** The self-serve path covers the local app. Phones and a hosted website
  need OpenAI's interest form and review.

### December 7 decision: live notices and weather in ATCCast, local only

> Superseded for the hosted site by the
> [December 12 decision](#december-12-decision-notices-and-weather-on-the-hosted-site).

The live context service from the `app-demo` branch now backs ATCCast's
**U.S. towers** view. The brief is [LIVE_DATA_INTEGRATION.md](../guides/LIVE_DATA_INTEGRATION.md),
and its Option A was chosen: run the tested Python service and read its one endpoint.

- **What it shows.** Tower details show FAA NAS Status notices
  (nationwide) and METAR/TAF weather (KJFK, KLGA, KEWR). Each layer shows
  where it came from, when it was fetched, and whether it is live, stale, or
  unavailable. An empty list is never presented as normal operations.
- **Local only.** `python -m atc_api` binds to 127.0.0.1 and answers only its
  loopback Host. The browser never calls the upstream APIs. Live mode is opt-in
  (`VITE_ATC_CONTEXT_API`). Without it, or when the service fails, the page
  shows the saved `data/context.json` and gives the reason. The source terms
  (FAA, NWS) are not cleared for sharing, so nothing here is deployed or shared.
- **Aircraft.** Not part of the context service since 2026-12-12 (see below).
- **Airports.** The map and search show only civil airports with an FAA
  control tower (583 in the 2026-11-26 NASR cycle). Airports without a tower
  are out of scope: no controllers means no ATC audio to explain, and LiveATC
  is organized by tower feeds too. The cycle lists 723 towers; the ~520 often
  quoted counts only FAA-run and contract towers. `tools/import_towers.py`
  drops the 140 military-owned fields closed to the public and keeps
  joint-use fields such as Charleston (CHS). The OurAirports catalog is used
  only by the context service, not drawn. The header Live/Saved pill was
  removed; each section in the details says whether it is live or saved.
- **Map.** The Towers map moved from Leaflet/OpenStreetMap to MapLibre with
  OpenFreeMap's Positron style. The Live map then moved to the dotted globe
  (`DotGlobe`), with Positron fading in from zoom 6, and Leaflet was removed.
- **Redesign (December 7).** ATCCast moved to an aviation palette, a navy
  sidebar shell, and card layouts on Recordings, Live and U.S. towers, after the
  team's Shopify admin reference. Home became a full-bleed photo landing page
  after the Aerive reference. Serif type is used for Home and page titles. Flight
  strips stay. See [DESIGN.md](../product/DESIGN.md), "ATCCast redesign".

### December 12 decision: notices and weather on the hosted site

The project owner approved FAA NAS Status and the Aviation Weather Center data API for
the hosted, team-only site at `https://atccast.app`. The site now has every feature
except ChatGPT reading (local only): notices and weather from its own Worker, and Live
and Recordings from the Pi.

- **Terms reviewed 2026-12-12.** The [NWS disclaimer](https://www.weather.gov/disclaimer)
  puts NWS information in the public domain for any lawful use, provided it isn't
  claimed as one's own, doesn't imply NOAA/NWS endorsement, and isn't modified and then
  presented as official. The [FAA disclaimer](https://www.faa.gov/web_policies/disclaimer)
  is a system-use notice and states no reuse terms; the feed is a U.S. Government work.
  The AWC asks for a custom User-Agent and at most 100 requests a minute.
- **How it runs.** A Cloudflare Worker (`web/worker/`) answers
  `/api/context?station=<ICAO>` on the site's own origin, so it works without the Pi.
  It ports the Python parsers (checked item for item against them) and keeps the
  service's rules: refresh floors (FAA 2 min, weather 5 min per station) per Cloudflare
  data center, Retry-After, last-good data marked stale, unavailable with no items,
  and a generic User-Agent. The browser never calls the upstream APIs.
- **What changes for visitors.** Every tower with an ICAO code gets its own METAR and
  TAF, not just the three New York airports. Each layer still names its source and
  fetch time, and the decoded weather keeps the original report.
- **Still local only.** ChatGPT reading, and the saved `data/context.json` snapshot
  (the hosted page shows an error rather than an old snapshot when the Worker fails).

### December 7 decision: replay releases, and one aircraft source per view

- **Replay export and bundle.** `atc_release.replay` and `atc_release.bundle`
  came over from `app-demo`, adapted to this branch's result record: the
  clause-by-clause `understanding` is exported, an `explained` run with no
  altitude or heading command is accepted only when its reading is complete,
  and a run saved before the reading existed is refused. The catalog also
  carries the manifest's public `context` and `manifest_version`, which the
  Recordings page shows. Steps: [REPLAY_RELEASE.md](../guides/REPLAY_RELEASE.md).
  `app-demo`'s APP0–APP6 milestone pages were not ported; this section and the
  runbook replace them.
- **Saved recordings.** When the recording service isn't running, Recordings
  and Home read a replay export (`ATC_APP_REPLAY_DIR` in development, or the
  bundle's own `data/clips.json`). A saved result is shown as it was saved and
  labelled; it is never re-transcribed or sent for a second reading.
- **Aircraft.** Live keeps OpenSky (positions in a region box and the flown
  track). It is not linked to a recording.
- **Aircraft nearby removed, 2026-12-12.** The tower panel's adsb.lol list covered
  only towers within 25 NM of New York, refreshed every 5 minutes, and repeated
  what Live shows for every tower every 10 seconds. The panel section, the
  service's aircraft layer and its fixture were removed; the context contract is
  now schema version 2 (notices and weather). The page still reads a version 1
  file and ignores its aircraft. Dropping adsb.lol also drops its ODbL question.
- **First real export, measured on 2026-12-07.** All 30 clips of
  `02_working/exports/uwb-v0.1/app/development.jsonl` were run with the untuned
  `mlx-community/whisper-large-v3-turbo-4bit` (revision `0f058d3`). None
  explained: 23 unsupported and 7 uncertain (12 `no_supported_command`, 11
  `additional_content`, 6 `asr_signal`, 1 `incomplete_instruction`). This is a
  qualitative development-split observation, not an evaluation result.
- **Replay in the app, untuned model for now.** On 2026-12-07 the release review
  was written with audience `team` (the narrowest audience; team sharing for
  UWB-ATCC is still recorded as unknown, so nothing is hosted or shared) and the
  30 runs were exported to the data root. The local dev server plays that export
  through `ATC_APP_REPLAY_DIR`, and `./scripts/dev demo` transcribes live with
  the same untuned model. The fine-tuned model replaces it once it is trained and
  evaluated; that needs fresh runs, a new review and a new export.

### December 8 decision: LiveATC on-device and deployment

- **Approved now.** Use the recorded JFK, LGA, and EWR permissions for
  noncommercial testing. Play, capture, and transcribe the LiveATC feed on the
  same device. Credit LiveATC.net and avoid excessive connections. The permission
  excludes rebroadcast and public redistribution of the audio.
- [x] **Team approval to host ATCCast.** The hosted app can link listeners to
  LiveATC for ordinary browser playback. Capture and transcription run on the
  listener's device. The hosted backend makes no LiveATC API or stream requests
  and receives no LiveATC audio or transcripts.
- **Release when ready.** Apply the existing release gates to the intended
  audience and bundled content. The recorded LiveATC permissions govern which
  users and feeds can use on-device transcription. Server-side processing or
  sharing of LiveATC audio or transcripts requires its own recorded source
  permission.

Track the source decision in [RESOURCES.md](RESOURCES.md#live-atc-audio) and
the [source registry](../../data/manifests/source_registry.csv).

**December 11 update.** ATCCast approves the following uses for the hosted
deployment, subject to written permission from LiveATC for each use and the
existing release review:

- Ingest the covered feeds and transcribe their audio on a server.
- Display transcripts from the covered feeds publicly.
- Rebroadcast audio from the covered feeds to the approved audience.

The coverage target for broader deployment is all 583 airports in ATCCast's
U.S. tower catalog (FAA NASR cycle 2026-11-26). Record the written grant, feed
IDs, audience, and any conditions in `00_governance/permissions/` before
enabling each broader use.

**December 11 Pi staging decision.** The project owner approves deployment
testing with ATCCast-generated synthetic audio. A staging feed can exercise
server transcription, transcript delivery, and audio playback using its own
feed-specific project permission record. Use a local or access-restricted
test service. The LiveATC production permission gate still applies to
LiveATC feeds.

**LiveATC on the Pi for project team members (scope confirmed December 12).**

- [x] **ATCCast project approval granted.** The project owner approves
  noncommercial use by signed-in project team members. The Pi plays and
  transcribes covered LiveATC feeds and delivers approved audio and transcripts
  to team members through an access-controlled tunnel.
- [x] **LiveATC feed scope confirmed.** Project team members may use the Pi
  to transcribe any available LiveATC feed serving one of the 583 airports in
  ATCCast's U.S. tower catalog. An airport may have multiple feeds or none.
- For each feed enabled on the Pi, map the airport's catalog code (ICAO or FAA
  identifier) to the actual LiveATC feed ID. Record the grant and the uses it
  covers in `00_governance/permissions/`. Audio and transcript delivery to the team
  require the corresponding permissions in the record. Public transcript
  display and rebroadcast require written permission for those uses.

### December 10 decision on the Czech model release

- **Approved for public, noncommercial distribution on Hugging Face.** The
  approval covers the merged UWB v0.1 MLX FP16 checkpoint used by Recordings
  (`uwb-lora-fp16`). The release includes the verified `config.json`,
  `weights.safetensors`, and `receipt.json`, with the model card and license
  notices. See the [demo guide](../guides/DEMO.md#the-czech-fine-tune) for the checksums.
- **License the ATCCast fine-tune under CC BY-NC-SA 4.0.** Use
  `cc-by-nc-sa-4.0` in the model card and credit the [UWB-ATCC corpus and its
  maintainers](https://huggingface.co/datasets/Jzuluaga/uwb_atcc#citation-information).
  This follows [Creative Commons' conservative guidance for models trained on
  ShareAlike data](https://creativecommons.org/using-cc-licensed-works-for-ai-training-2/).
  Include [OpenAI's MIT copyright and permission
  notice](https://github.com/openai/whisper/blob/main/LICENSE) for the
  [pinned Whisper base](https://huggingface.co/openai/whisper-large-v3-turbo/blob/41f01f3fe87f28c78e2fbf8b568835947dd65ed9/README.md).
- **Keep the release scoped to this checkpoint.** The standalone adapter,
  other model variants, and recordings have separate release decisions. Pin
  the Hub commit for any setup instructions that download this release.

### December 11 decision on the recording dataset release

- **Approved for public, noncommercial distribution on Hugging Face.** The
  release contains the 30 controller clips from the UWB-ATCC development
  export and the app manifest. Each WAV matches the pinned corpus bytes.
  The dataset card credits UWB-ATCC and its contributors and records the
  CC BY-NC-SA 4.0 license.
- The clip-level review is in
  `00_governance/releases/hf-recordings-v0.1-review.json`. This decision
  covers the recording dataset ZIP and its manifest. The December 12 decision
  below covers the saved replay. Reference transcripts require separate approval.

### December 12 decision: Recordings served as a saved replay; the Pi runs Live only

- **Decided.** The hosted site no longer transcribes recordings on the team's
  Pi. The 30 clips are transcribed once, on a team member's computer, with
  the fine-tuned model (`uwb-ct2-int8`) and the untuned model it is compared
  with (`base-ct2-int8`). The exported replay (`data/clips.json` with each
  clip's `comparison`, plus the WAVs) is copied into the site's build at
  deploy time and served by Cloudflare beside the app. The Pi keeps Live and
  holds only the Live model. Saved results are labeled as saved; nothing is
  transcribed in the visitor's session. Runbook:
  [REPLAY_RELEASE.md](../guides/REPLAY_RELEASE.md#6-publish-the-replay-for-atccastapp).
- **Where the replay is stored.** Audio stays out of Git. The replay zip is
  pinned by commit and SHA-256 in
  `data/manifests/releases/recordings-replay.json`, and the Site workflow
  checks it before deploying.
- [x] **Team approval for public, noncommercial release of the saved replay.**
  The team approves publishing the Recordings replay ZIP in the public Hugging
  Face dataset. It includes the 30 approved UWB-ATCC WAVs and the saved machine
  transcripts from both the fine-tuned and untuned models. Before uploading the
  ZIP, record the public audience, clip-level clearance, UWB-ATCC attribution,
  and CC BY-NC-SA 4.0 license in the replay review in
  `00_governance/releases/`.

### November 27 proposal: live-mode prototype (pending team review)

Mohamed asked for a live, map-led experience: aircraft on a clickable map,
live ATC audio with on-device transcription, and per-aircraft history. The
`mohamed/frontend-listening-map` branch adds a **prototype** that stays inside
current permissions. The MVP scope in [PRODUCT.md](../product/PRODUCT.md) is unchanged until the team
approves this proposal.

- **The default channel simulates live audio.** It replays approved `uwb-v0.1` app
  clips on a wall-clock timeline. The pinned local Whisper model transcribes
  the audio heard so far about once a second, then the normal recorded-clip
  pipeline produces and saves the result. A real feed needs a source with
  retained terms that allow capture and machine transcription. The NYC
  exception and pending access are documented below. A team-run SDR receiver
  (RTLSDR-Airband) remains a candidate, subject to local law.
- **Aircraft positions come from OpenSky Network, off by default.** They are
  enabled with `ATC_OPENSKY=1`. Requests send only a bounding box. Positions
  stay in memory and are not stored. Mohamed confirmed the team accepts
  OpenSky's research and non-commercial terms. The terms page refused
  automated reading on 2026-11-27, so the team should keep a copy of the
  accepted terms in `00_governance/` before relying on this.
- **Linking rule.** A transmission is linked to an aircraft only when it was
  heard live and its validated callsign exactly matches the broadcast
  callsign after removing spaces. Simulated replays are never linked to
  aircraft flying now. Partial transcripts are never explained or linked.
- **Flight view.** Opening an aircraft shows its flown track from OpenSky and
  its *planned* route from CC0 Virtual Radar Server standing data. The app
  checks the planned origin against where the flown track starts and says
  when they disagree. Live ATC for a flight stays empty until a permitted
  live audio source exists.
- **Live NYC audio (permission received 2026-11-27).** LiveATC gave written
  permission to connect to its JFK, LGA, and EWR feeds, transcribe them
  locally, and keep short clips and transcripts. The conditions: credit
  LiveATC.net, no public redistribution, non-commercial use only, no
  excessive connections. The engine (`atc_input.live_stream`) opens one
  upstream connection per feed, only while someone listens, and closes it
  after 60 s idle. It splits the audio into transmissions by energy, then
  transcribes and explains each one locally using US phraseology (spoken
  airline names, bare altitudes in feet). The speaker role comes from a
  disclosed, unverified rule: a transmission that opens with a callsign is
  treated as the controller. That rule needs evaluation before any accuracy
  claim. **Chosen route (2026-12-03):** the listener plays the feed in a
  browser and the app captures it through BlackHole. We are no longer pursuing
  LiveATC server access; we improve this route while looking for better
  options (for example our own receivers). Stand-in feeds built
  from approved recordings use the same engine and are never linked to
  aircraft.
- **Out of scope until approved.** Sector or frequency assignment per
  aircraft, stored position history, and any claim about live accuracy.
  Deployment follows the December 8 decision above.

## 2. Team model

The letters are placeholders. Add names, weekly availability, and relevant strengths at kickoff.

| Member | Anchor lane | Cross-functional obligation in every milestone |
| --- | --- | --- |
| A — _name_ | Data, permissions, annotation, and evaluation | Implement or label; review one technical artifact outside the data lane |
| B — _name_ | Audio, ASR, compute, and reproducibility | Implement pipeline work; review one app or evaluation artifact |
| C — _name_ | Extraction, normalization, validation, and explanation | Implement meaning logic; review one data or UX artifact |
| D — _name_ | Application, integration, UX, and demo delivery | Implement UI/integration; review one pipeline or evaluation artifact |

Anchors coordinate a lane; they do not work alone. Every milestone below assigns a concrete contribution to all four members. Pair the milestone driver with a reviewer from another lane, and rotate who presents evidence at the gate review.

## 3. Gate policy

At each gate, place the evidence links in the milestone issue or project board and classify the phase:

- **Green:** all minimum items pass; proceed and use remaining capacity for stretch work or the next phase.
- **Yellow:** proceed only through the written reduced-scope path, with the missing item, impact, owner, and due date recorded.
- **Red:** stop expansion and resolve the blocker. Data rights, test leakage, a missing vertical slice, or fabricated/unsafe explanations cannot be waived.

The locked final test is opened only in Phase 4. A change made after viewing it converts that test into development evidence and must be disclosed.

## 4. Schedule at a glance

| Phase | Timing | Milestones | Minimum result |
| --- | --- | --- | --- |
| 1. Feasibility and foundation | Week 1 | M1 source/compute gate; M2 vertical slice | One permitted data path and one clip through the real contract |
| 2. Trusted baseline | Week 2 | M3 data baseline; M4 product baseline | Versioned splits and a usable deterministic baseline in the app |
| 3. Evidence and integrated beta | Weeks 3–4 | M5 method/policy selection; M6 beta gate | Chosen pipeline, frozen policy, complete P0 demo flow |
| 4. Locked evaluation and release | Weeks 5–6 | M7 final evaluation; M8 demo/handoff | Credible results, offline-safe demo, reproducible handoff |

---

## Phase 1 — Feasibility and foundation (Week 1)

### M1. Source, permission, and compute gate

**Shared outcome:** Select one primary corpus candidate and one working compute path without creating an unreviewed data liability.

| Member | Required contribution |
| --- | --- |
| A | Complete source/terms records for the top two corpus candidates; propose the primary source and a fallback. |
| B | Run ten authorized clips on at most two ASR candidates; record hardware, model revision, runtime, failures, WER where references permit it, and critical-field accuracy. |
| C | After A records approval for the exact source and research use, inspect thirty authorized development clips for altitude and heading coverage, ambiguities, roles, and label feasibility; draft the command/value annotation examples. |
| D | Verify shared-drive access and the manifest-to-audio lookup on two machines; sketch the three output states using fixture data. |

**Evidence:** updated source registry, copied terms/permission evidence in the shared drive, 10-clip compute note, 30-clip pilot note, and an access check from each member.

### M2. One-clip vertical slice

**Shared outcome:** Move one approved clip through input validation, pinned ASR or a clearly labeled cached ASR output, extraction, validation, deterministic explanation, and the actual interface contract.

| Member | Required contribution |
| --- | --- |
| A | Create the clip manifest entry and a separate reference record; verify the inference path cannot read gold fields. |
| B | Produce the raw transcript and run metadata from a pinned model/configuration; add cache identity based on audio hash, revision, and decoding configuration. |
| C | Produce the structured command record, evidence spans, validation result, status, and template explanation. |
| D | Render clip selection, replay, transcript provenance, structured result, explanation/abstention reason, and glossary toggle from the shared record. |

**Evidence:** one traceable record from manifest to UI, reviewed by all four members, plus a documented command or notebook entry point that reproduces it.

### Phase 1 minimum exit gate

- [ ] A primary dataset and fallback have recorded access, intended-use, attribution, redistribution, third-party-processing, and model-overlap findings.
- [ ] All four members can reach the agreed shared-drive root; access is least-privilege and no credential is in Git.
- [ ] Ten authorized clips complete the compute trial on a confirmed route.
- [ ] Thirty development clips complete the annotation pilot and yield a feasible 200- or 300-clip target.
- [ ] One approved clip completes the real data contract and UI flow with provenance.
- [ ] A test or inspection proves gold/reference fields are not available to inference.

**Reduced scope:** If independent real audio is unavailable, use explicitly permitted simulated or team-staged audio for the demo and narrow claims to text understanding or internal prototype performance. Unverified LiveATC material is not a fallback.

**Stretch only after the gate:** compare a second ASR candidate, add a second command family to the slice, or prototype fresh inference in the UI.

---

## Phase 2 — Trusted baseline (Week 2)

### M3. Versioned data and evaluation baseline

**Shared outcome:** Establish the corpus subset, annotation rules, grouping-aware splits, and evaluation harness before optimization.

| Member | Required contribution |
| --- | --- |
| A | Freeze manifest v0.1 and group-aware development/validation/test assignments; coordinate shared labeling and adjudication. |
| B | Batch-transcribe development clips; retain raw outputs, revisions, timings, and failure records without overwriting corrections. |
| C | Implement or specify the rules baseline for callsigns, altitude/heading commands, values, units, directions, qualifiers, and unsupported clauses. |
| D | Build the evaluation/result inspection view and verify every displayed clip resolves to its manifest, source, and output revision. |

**Evidence:** versioned manifest and schema, annotation guide, split audit, baseline report on development data, and a sample trace from UI back to source metadata.

### M4. Deterministic product baseline

**Shared outcome:** Demonstrate the minimum user experience with deterministic explanations and all three statuses.

| Member | Required contribution |
| --- | --- |
| A | Review reference meanings and glossary citations; double-label the planned share of development data. |
| B | Make cached outputs reproducible and add explicit processing-failure records; measure cache and fresh-inference latency separately. |
| C | Add validation and abstention reason codes; ensure a mixed supported/unsupported transmission does not become a partial “complete” explanation. |
| D | Complete selection, replay, loading/failure states, transcript provenance, definitions, and explained/uncertain/unsupported presentation. |

**Evidence:** a reviewer completes the primary flow without editing code, using real pipeline records for at least one example of each state.

### Phase 2 minimum exit gate

- [ ] A manifest version and grouping-aware splits exist; the locked test contents are access-controlled and unused.
- [ ] The feasible 200- or 300-clip plan is accepted and labeling progress is sufficient to finish in Phase 3.
- [ ] The baseline handles altitude change/maintenance and heading change, including multiple commands in order.
- [ ] Every run retains the PRD minimum record schema or a documented equivalent.
- [ ] Deterministic templates preserve all critical fields and never invent a motive.
- [ ] The app shows real explained, uncertain, unsupported, loading, and processing-failure states.
- [ ] Development baseline metrics and representative failures are reproducible.

**Reduced scope:** Keep the two command families, deterministic templates, and a 200-clip plan. Remove learned extraction, automatic role prediction, arbitrary upload, and hosted fresh inference.

**Stretch only after the gate:** contact/frequency commands, reviewer feedback capture, richer evidence highlighting, or an additional small ASR comparison.

---

## Phase 3 — Evidence and integrated beta (Weeks 3–4)

### M5. Method and uncertainty-policy selection

**Shared outcome:** Choose methods on development/validation evidence and freeze what will face the locked test.

| Member | Required contribution |
| --- | --- |
| A | Finish prioritized labels, coordinate adjudication, and report results by command family, role, audio quality, and number of commands. |
| B | Compare downstream critical-field results for the eligible ASR candidates, including any fine-tuned adapter from issue #13 against its untuned base, and measure gold-transcript versus ASR-input error propagation. |
| C | Compare rules with at most one learned/constrained extractor if capacity allows; tune and document the abstention policy on validation data only. |
| D | Add error inspection and stable integration for the selected pipeline; ensure cache, corrected, and fresh results are visibly distinct. |

**Evidence:** method-selection note, validation metrics, error taxonomy, frozen model/config/normalization/threshold record, and rejected-alternative rationale.

### M6. Integrated beta and challenge gate

**Shared outcome:** Complete P0 behavior, challenge tests, accessibility basics, and a small formative learner check.

| Member | Required contribution |
| --- | --- |
| A | Prepare challenge cases and coordinate 5–8 representative learner sessions if recruitment is feasible; keep findings formative. |
| B | Package repeatable local inference and a cached demo fallback; test on the intended demo machine without relying on a persistent cloud session. |
| C | Close failures for number substitutions, negation, corrections, readbacks, missing callsigns, silence, overlapping speech, and mixed-scope commands. |
| D | Complete keyboard-usable replay, non-color-only statuses, consistent clip switching, definitions, and concise recovery messages. |

**Evidence:** beta checklist mapped to FR01–FR09 and FR12, challenge-suite report, usability notes, and a rehearsed offline/cached demo.

### Phase 3 minimum exit gate

- [ ] The planned corpus target is complete, or the 200-clip reduced scope is documented before final evaluation.
- [ ] Required double-labeling and final-test independent review assignments are complete.
- [ ] One extraction approach, one explanation approach, and one uncertainty policy are frozen.
- [ ] All P0 functional requirements pass in the integrated app.
- [ ] All designated must-abstain challenge cases withhold a complete explanation.
- [ ] The team can run the demo with cached outputs and reproduce fresh inference on an approved clip.
- [ ] No final-test result has been inspected.

**Reduced scope:** Skip learned extraction, language-model paraphrasing, automated role prediction, and learner recruitment. Preserve the challenge suite, full P0 flow, locked test, and limitations report.

**Stretch only after the gate:** learner feedback storage, constrained paraphrasing behind the same validator, automated role prediction as a separately measured experiment, or public hosting of redistributable material.

---

## Phase 4 — Locked evaluation and release (Weeks 5–6)

### M7. Locked final evaluation

**Shared outcome:** Run the frozen pipeline once on the locked test, adjudicate outputs, and report the result whether or not targets are met.

| Member | Required contribution |
| --- | --- |
| A | Control test access, run metric generation, coordinate blinded factual/readability review, and document confidence intervals and limitations. |
| B | Verify revisions, hashes, environment, run logs, and hardware; reproduce the report from the authorized local data root. |
| C | Classify extraction, association, validation, and explanation failures without changing the frozen system. |
| D | Verify the release collection uses separate demo clips and accurately labels cached, corrected, and fresh outputs. |

**Evidence:** immutable run record, final metric report, adjudication record, complete error inventory, and disclosure of all target shortfalls or test-driven changes.

### M8. Demo release and handoff

**Shared outcome:** Deliver a stable demo and a repository another team member can run and audit.

| Member | Required contribution |
| --- | --- |
| A | Finalize the data card, source/permission record, evaluation summary, and limitations statement. |
| B | Finalize setup, pinned dependencies, model retrieval instructions, cache regeneration, and offline fallback. |
| C | Finalize supported grammar, normalization, glossary provenance, abstention reasons, and known failure cases. |
| D | Finalize the demo runbook, presentation path, accessibility check, and clean-machine rehearsal. |

**Evidence:** two successful rehearsals by different members, one clean setup or recovery test, final docs, and a release checklist signed by all four.

### Phase 4 minimum exit gate

- [ ] The final report separates gold-transcript, ASR-input, and end-to-end results.
- [ ] Fidelity, coverage, correct yield, unsupported/ambiguous handling, critical errors, and per-slice results are reported together.
- [ ] Proposed targets are met, or every shortfall is plainly presented as a research result rather than a passed release criterion.
- [ ] Zero ungrounded controller motives are observed in the reviewed release set.
- [ ] Demo clips have permission for the actual presentation/distribution context and are separate from the locked test.
- [ ] A second member can set up or recover the demo from the handoff instructions.
- [ ] The demo works without live cloud GPU availability.
- [ ] The team can state the intended-use boundary and key limitations during the presentation.

**Reduced scope:** If product targets are missed but permissions, test integrity, P0 behavior, explicit abstention, and factual-safety checks pass, deliver a clearly labeled research demo and report every shortfall without claiming MVP success. If media permission, gold/inference separation, P0 behavior, or factual-safety checks fail, do not release the affected demo; hand off an internal prototype and blocker report instead. A post-test model or policy change may support a revised demonstration, but it cannot retain the original test's status as untouched final evidence.

**Stretch only after the gate:** a permitted public URL, additional command families, visual polish, more user sessions, or a post-project roadmap.

## 5. Definition of done for any milestone

A milestone is done only when its minimum behavior works, evidence is linked, another member has reviewed it, relevant tests pass, provenance is retained, and documentation reflects the decision. A notebook output, verbal report, or screenshot without reproducible inputs and revisions is not sufficient evidence.

## 6. Scope-protection order

When time is short, remove work in this order:

1. Language-model paraphrasing.
2. ASR fine-tuning runs beyond the first completed run; keep the pretrained baseline and every completed run's results.
3. Automatic role prediction and reviewer feedback features.
4. Extra command families beyond altitude and heading.
5. Public hosting and fresh inference during every interaction.
6. Visual polish beyond usability/accessibility basics.

Never remove permission review, provenance, gold/inference separation, explicit abstention, critical-field checks, locked evaluation discipline, the cached demo fallback, or honest limitations.
