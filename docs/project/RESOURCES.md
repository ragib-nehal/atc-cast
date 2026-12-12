# Resource Catalog and Selection Guide

**Verified:** November 5, 2026  
**Decision owner:** Member A, reviewed by all four members at Phase 1 M1  
**Rule:** A link appearing here does not approve its data for use. Approval requires a completed source-registry entry and retained terms or permission evidence.

## 1. Recommended resource stack

The minimum project does not require every resource below. Select one primary corpus, one fallback, at most two ASR candidates for the week-one trial, one compute route, and authoritative terminology references.

| Need | Recommended starting point | Fallback | Gate before use |
| --- | --- | --- | --- |
| Main real-audio corpus | UWB-ATCC or ATCO2 1-hour subset, selected after inspection | The other candidate | Terms, intended use, redistribution, third-party processing, grouping, and model-overlap audit |
| Controlled/simulated audio | Small team-staged set after the main source is chosen | ATCOSIM, reported separately | Speaker agreement or license review; never present as real-radio generalization |
| ATC-tuned ASR | `jacktol/whisper-large-v3-finetuned-for-ATC` as a candidate | Deprecated medium model only as a historical baseline | Pin revision; test critical fields and runtime on permitted clips; audit training overlap |
| General ASR comparison | Whisper Large v3 or Turbo on available local/approved compute | Smaller local Whisper model | Same clips and downstream metrics; external transfer must be permitted |
| Fine-tuned ASR (experiment) | LoRA adapter on the pinned Whisper large-v3-turbo base, trained with `atc-train` on the team's CUDA GPU | LoRA adapter on Whisper tiny.en as a local pipeline check | Validation only; compare with the untuned base on WER plus callsign and numeric fields; holdout stays locked |
| Compute | Short Google Colab batch jobs with saved outputs | Approved local machine or verified Kaggle/Groq route | Ten-clip trial on the team's actual account; no assumed quota |
| Explanation terminology | FAA Pilot/Controller Glossary for a US context | Source appropriate to the selected recording context | Domain review and source link for each released definition |
| Demo delivery | Local/private UI with labeled cached outputs | Static hosting for redistributable assets | Demo rights review and offline fallback |

## 2. Data sources

### November 19 follow-up

The [LINDAT deposit](https://lindat.mff.cuni.cz/repository/items/9d93d166-c18f-459e-bc3e-d71d89f7adf2)
and [pinned mirror](https://huggingface.co/datasets/Jzuluaga/uwb_atcc/tree/1e8270beb8c1643c8735dddb7229fffb0e399f74)
both identify CC BY-NC-SA 4.0. UWB-ATCC is the source for the first local,
noncommercial development import. The pinned upstream training partition
passed intake with 11,291 mono 8 kHz clips. The upstream test shard was
left untouched. Retain attribution for team copies and review public demo
and external-processing uses separately.

On November 25, 2026, the team approved noncommercial redistribution of
UWB-ATCC clips and adaptations with attribution under CC BY-NC-SA 4.0.
External API processing was not approved then. On December 3, 2026 Mohamed approved one use: sending UWB-ATCC transcripts and parsed text (never audio) to OpenAI through each listener's own ChatGPT plan, for non-commercial reading. The decision record is in `00_governance/source_terms/`.

The ATCO2 official page still offers the one-hour research subset and updated
XML entity tags. The ATCOSIM original license remains available and permits
research/development and redistribution within an organization with the notice.
Neither fallback finding establishes public demo or external-processing permission.

### UWB-ATCC — primary candidate

- **Source:** [original LINDAT deposit](https://lindat.mff.cuni.cz/repository/items/9d93d166-c18f-459e-bc3e-d71d89f7adf2), [Hugging Face dataset card](https://huggingface.co/datasets/Jzuluaga/uwb_atcc)
- **What it offers:** English ATC audio with manual transcripts and pilot/controller role information. The maintainer card describes the released corpus as about 20 hours and currently labels it CC BY-NC-SA 4.0.
- **Why it fits:** realistic controller/pilot speech, role labels, and enough material for a grouped 200–300 clip subset.
- **Risks:** the deprecated ATC-tuned medium model names UWB-ATCC as training data. Check training overlap for other models before claiming independent evaluation.
- **Decision:** **Primary for noncommercial development.** Attribute the original deposit and pinned mirror. Record the terms evidence with the manifest version.

### ATCO2 — primary/fallback candidate

- **Sources:** [official data page](https://www.atco2.org/data), [corpus paper](https://arxiv.org/abs/2211.04054), and [project code](https://github.com/idiap/atco2-corpus)
- **What it offers:** the paper describes a four-hour manually transcribed test corpus, a named-entity subset, and a 5,281-hour pseudo-labeled collection. The official page offers a one-hour research subset and updated XML entity tags; larger packages go through ELRA.
- **Why it fits:** manual transcripts plus callsign, command, and value annotations can accelerate the labeling pilot.
- **Risks:** the deprecated ATC medium model explicitly lists the one-hour subset as training data; the one-hour download is described for research use; existing entity tags do not supply this product's command-to-value links, support status, normalized meaning, or explanation judgments.
- **Decision:** **Candidate main source or fallback.** Complete the actual download terms and overlap record before use.

### ATCOSIM — secondary, simulated source

- **Sources:** [official corpus page](https://www.spsc.tugraz.at/databases-and-tools/atcosim-air-traffic-control-simulation-speech-corpus.html) and [license](https://www2.spsc.tugraz.at/databases/ATCOSIM/DOC/license.txt)
- **What it offers:** roughly ten hours and 10,078 English utterances from ten non-native controller speakers in clean simulation conditions, with transcripts and session/speaker metadata.
- **Why it fits:** controlled development, parser tests, and a separately reported simulated-speech evaluation.
- **Risks:** it is controller-only simulated speech, not noisy controller/pilot radio traffic. The license permits research/development and internal redistribution but warns that the language may not follow current official phraseology and excludes operational personnel training/appraisal.
- **Decision:** **Secondary only.** Never mix its metrics into the primary real-audio result.

### Team-staged recordings — controlled demo option

- **What it offers:** 20–40 short, original scripts covering supported, ambiguous, and unsupported cases with known intended content.
- **Why it fits:** can provide clearly shareable demo media when corpus redistribution is restricted.
- **Requirements:** written participant agreement, verified spoken transcript, staged label, original and augmented variants kept in one split, and separate reporting from real audio.
- **Decision:** **Optional after M1.** Limit to one half-day and do not let it replace the main evaluation source.

### LiveATC transoceanic forum thread — discovery only

- **Source:** [Transoceanic feeds forum thread](https://forums.liveatc.net/listener-forum/transoceanic-feeds)
- **What it offers:** community discussion that may identify feeds or recording contexts.
- **Risks:** the page could not be reliably retrieved during this review, and the [LiveATC legal page](https://www.liveatc.net/legal/) returned a 403 to automated access. A forum link is not permission to record, copy, annotate, redistribute, or send audio to an API.
- **Decision:** **Reference only / blocked as data.** Do not scrape or make project delivery depend on it. Use only after written terms or permission are retained.

## 3. Models and model-related resources

### Whisper Large v3 fine-tuned for ATC — first ATC candidate

- **Source:** [model card](https://huggingface.co/jacktol/whisper-large-v3-finetuned-for-ATC)
- **Reported information:** fine-tuned from Whisper Large v3; the author reports 6.5% WER on its test set and links the combined ATC ASR Dataset.
- **Project use:** candidate for the ten-clip feasibility trial, subject to available hardware.
- **Cautions:** the result is author-reported, not a project result; training hardware was two 80 GB H100 GPUs, which says nothing about the team's inference access; overlap with the selected evaluation data must be audited.

### Whisper large-v3-turbo US ATC LoRA v3 (Eibner) — approved for US live feeds (December 3, 2026)

- **Source:** [thomaseibner/whisper-large-v3-turbo-us-atc-v3](https://huggingface.co/thomaseibner/whisper-large-v3-turbo-us-atc-v3), pinned at revision `d1ec48290647`; adapter sha256 `106d8fec…a0bbb`.
- **License:** MIT (LICENSE file in the repository). Trained by the author on 1,216 human-transcribed clips of live US ATC (KMSP terminal and five satellite fields) from the author's own VHF receivers; the card reports 20.6% WER on a 285-clip holdout with 0% overlap.
- **Use here:** merged locally in MLX onto `mlx-community/whisper-large-v3-turbo@a4aaeec0` (weights sha256 `951ed3fc…f8a6`) by [`scripts/merge_lora_mlx.py`](../../scripts/merge_lora_mlx.py); merged weights sha256 `0b2cc87d…5e8e`, registered as `us-atc-v3-fp16` with a merge receipt in the private model cache. The merge runs on MLX's CPU device: a GPU merge of the same inputs gave different weights (`0bfb411b…`), which the registry refuses. Used for the NYC feeds with station and airline names (no flight numbers) as decode-time context.
- **Measured on our audio (no references, so proxies only):** on 40 JFK clips from the Pi relay, callsigns recognised 15 vs 4 and speakers identified 7 vs 3 against the untuned model, 2.0 s vs 3.4 s per clip, no loops. The card's own caveats apply: one airport's airspace, about one word in five wrong, and the failure to fear is a different airline. Not for operational use.

### Whisper Medium EN fine-tuned for ATC — deprecated comparison

- **Source:** [model card](https://huggingface.co/jacktol/whisper-medium.en-fine-tuned-for-ATC/blob/main/README.md)
- **Reported information:** 15.08% WER; the card marks the model deprecated as of August 24, 2025 and lists ATCO2's one-hour subset and UWB-ATCC among training sources.
- **Project use:** historical or compute-lighter comparison only if the ten-clip trial justifies it.
- **Cautions:** do not select it by default and do not evaluate ASR independence on named training sources.

### ATC ASR Dataset — provenance input, not an automatic project dataset

- **Source:** [dataset card](https://huggingface.co/datasets/jacktol/ATC-ASR-Dataset)
- **Project use:** inspect it to understand the large model's training/evaluation provenance.
- **Cautions:** a combined dataset tied to a fine-tuned model is especially vulnerable to overlap. Do not adopt it as the project's locked ASR test without a documented independence argument.

### Supplied Colab notebook — reference only

- **Source:** [community Colab notebook](https://colab.research.google.com/drive/1P4ClLkPmfsaKn2tBbRp0nVjGMRKR-EWz)
- **Finding:** the [original Whisper fine-tuning discussion](https://github.com/openai/whisper/discussions/64) identifies it as an older community example initially shared for Japanese/Kana Whisper fine-tuning; other references call it `AudioWhisper_Train`. The notebook itself was not reliably retrievable without Colab UI access.
- **Decision:** **Reference only.** The project's fine-tuning workflow is `atc-train` ([TRAINING.md](../guides/TRAINING.md)), not this notebook. If the team ever uses it, first copy it to the team drive, inspect every cell, pin dependencies, replace any incompatible data loader, and record the original author/version.

## 4. Research and domain references

| Resource | Use | Boundary |
| --- | --- | --- |
| [ATCO2 paper](https://arxiv.org/pdf/2211.04054) | Corpus design, ASR/NLU framing, annotation types, and baseline context | Research description; actual data terms come from the distribution source |
| [FAA “Maintain” glossary](https://www.faa.gov/air_traffic/publications/atpubs/pcg_html/glossary-m.html) | Reviewed learner definition for US recordings | Use a context-appropriate authority for non-US phraseology |
| [FAA “Fly heading” glossary](https://www.faa.gov/air_traffic/publications/atpubs/pcg_html/glossary-f.html) | Heading terminology and related phraseology | Do not replace the exact numeric heading with a rough direction |
| PRD Sections 6–9 | Record schema, confidence policy, annotation, experiments, and evaluation | Product authority unless changed by an explicit, reviewed decision |

## 5. Compute, APIs, and hosting

These services change. Recheck official terms, pricing, quotas, model availability, data use, and account eligibility at M1 and before release.

| Resource | Suitable use | Current decision |
| --- | --- | --- |
| [Google Colab FAQ](https://research.google.com/colaboratory/faq.html) | Short interactive GPU trials and batch transcription with frequent saves | **First compute trial.** Resources are free but not guaranteed or unlimited; not demo hosting. |
| [Groq speech-to-text](https://console.groq.com/docs/speech-to-text) and [rate limits](https://console.groq.com/docs/rate-limits) | General Whisper Large v3/Turbo comparison when external processing is allowed | **Optional fallback/comparison.** It does not serve arbitrary ATC fine-tunes; verify the team's limits and data policy. |
| [Hugging Face Spaces](https://huggingface.co/docs/hub/spaces-overview) | Static or CPU-hosted demo; secrets through Space settings | **Optional after local demo.** Paid GPU assumptions are out of scope. |
| [Hugging Face ZeroGPU](https://huggingface.co/docs/hub/spaces-zerogpu) | Gradio-based GPU experiment if the account/project is eligible | **Optional stretch.** Compatibility and quota must be proven; not the batch plan. |
| [Hugging Face Inference Providers pricing](https://huggingface.co/docs/inference-providers/en/pricing) | Hosted provider access | **Not a free-plan dependency.** Official docs currently list no included monthly credits for free users. |
| [Kaggle Notebooks](https://www.kaggle.com/docs/notebooks) | Alternate notebook compute | **Unverified fallback.** Use only after confirming the actual account accelerator and quota. |
| [Gemini API pricing](https://ai.google.dev/gemini-api/docs/pricing) | Optional constrained text experiment | **Low-priority stretch.** Templates remain the baseline; verify content-use terms before sending project data. |
| Team shared Google Drive | Large/restricted data, terms evidence, annotations, caches, and release bundles | **Required storage layer for now.** Follow `DATA_MANAGEMENT.md`. |

## 6. Phase 1 selection checklist

- [ ] Choose one main corpus and one fallback; do not integrate all sources.
- [ ] Save the exact terms or permission evidence with retrieval date.
- [ ] Confirm whether the source permits local research, team sharing, public demo playback, redistribution, and third-party API processing separately.
- [ ] Record source version, row/session identifiers, checksums, and grouping keys.
- [ ] Audit overlap against each ASR candidate's stated or unresolved training data.
- [ ] Run the same ten authorized clips through at most two candidates.
- [ ] Compare callsign and numeric-field accuracy plus downstream command tuples, not WER alone.
- [ ] Select based on project evidence and available compute; preserve the losing baseline result.

## 7. Resources intentionally not required

- Training an ASR model from scratch. LoRA fine-tuning of a pinned pretrained Whisper checkpoint is an optional ASR experiment (see [PROJECT_PLAN.md](PROJECT_PLAN.md), November 26 scope decision); the MVP does not depend on it.
- A large newly recorded radio corpus.
- A generative model for explanations.
- Live feeds, arbitrary uploads, or continuous streaming. A simulated-live prototype that replays approved clips is under review; see section 8.
- Paid cloud infrastructure.
- A public URL before the local/private demo and redistribution review pass.

## 8. Live-mode and frontend resources (verified November 27, 2026)

These support the live-mode prototype proposal in
[PROJECT_PLAN.md](PROJECT_PLAN.md). Each entry gives the current decision. Terms
change, so check them again before relying on any entry.

### Bundled with the demo frontend

| Resource | Use | Terms | Decision |
| --- | --- | --- | --- |
| [Natural Earth v5.1.2](https://github.com/nvkelso/natural-earth-vector/tree/v5.1.2/geojson) 1:110m land, 1:50m admin-0 countries | World basemap. Built by `scripts/build_basemap.py` into `web/src/map/world.json` for the Recordings map; the ATCCast dotted globe, built by `tools/build_land_dots.py` into `src/data/landDots.json` | Public domain | **In use.** Credited in the app footer |
| [Atkinson Hyperlegible Next and Mono](https://github.com/googlefonts/atkinson-hyperlegible-next) | Interface text. The mono face sets callsigns, values, and raw machine text, and distinguishes 0/O and 1/l/I | SIL OFL 1.1, licences in `web/public/fonts/` | **In use.** Latin subset, WOFF2, served same-origin |
| [Figtree](https://github.com/erikdkennedy/figtree) v2.0.3, `fonts/variable/Figtree[wght].ttf` | Display type: landing headings, stats and card titles, app page titles and metric values, the ATCCast wordmark | SIL OFL 1.1 (no Reserved Font Name), licence in `web/public/fonts/OFL-Figtree.txt` | **In use.** Variable weight limited to 500-700, Latin subset, WOFF2, served same-origin as `Figtree.woff2`. SHA-256: source `6d7fb937ffd4ec82f3030857d910846c0d510eb1a0cb5b23f832a980de39c305`, served file `e4334de7429f7a7f4ad5f05438fe5a505b49bd99824c0ec21ee7c1f435d823c1`, licence `140d37233e7f3ce7313798befa9600893bcceaf41a55fa0fa5ad52f7f657a268` |
| [Source Serif 4](https://github.com/adobe-fonts/source-serif) release 4.005R, `SourceSerif4Variable-Roman.ttf.woff2` | Formerly: headlines, stats and card titles on the ATCCast landing page, and the wordmark | SIL OFL 1.1, licence in `web/public/fonts/OFL-SourceSerif.txt` | **Replaced** by Figtree on 2026-12-07 (Going-inspired pass); file removed. Was modified: instanced at weight 600 (optical-size axis kept), Latin subset, so renamed "ATCCast Serif" as the OFL's Reserved Font Name clause requires; served same-origin as `ATCCastSerif.woff2`. SHA-256: source `940a76eda1388de39d38c8e7a79bf6ea058a387faee0a9f33c8d25c6ba05e1be`, served file `179e28a8d63627939798d7ea163906aef47ee6a3fb19553848130609b67f1398`. Replaced Instrument Serif (single hairline weight, too thin beside Atkinson) |
| ["Right airplane wing over white clouds during daytime"](https://unsplash.com/photos/Q_Bseq3N5wc) by Eric Karim Cornelis (@erickarim), published 2018-03-12 | ATCCast landing-page hero photo, `web/public/img/wing-over-clouds-{2400,1200}.jpg` (Unsplash renditions at w=2400 and w=1200) | [Unsplash License](https://unsplash.com/license): free commercial and non-commercial use, attribution not required, no selling unaltered copies | **In use.** Credited in the landing footer. SHA-256: 2400 `e1ed1946a9d0cafb341345c3784193317e14ab799e64312215878cad4781f1d8`, 1200 `91e6313be0e8a3f8ce634cb029441c9d87640d7a2b3a26c85d5ed6822ff4dc93` |

### Live context, airport catalog, and basemap (added December 7, 2026)

These serve the **U.S. towers** view. Each one has a row in
`data/manifests/source_registry.csv`. None of them receives project audio or
transcripts. The context service is `python -m atc_api` locally and the site's Cloudflare
Worker (`web/worker/`) on atccast.app (brief:
[LIVE_DATA_INTEGRATION.md](../guides/LIVE_DATA_INTEGRATION.md)). FAA NAS Status and the
Aviation Weather Center were approved for the hosted, team-only site on 2026-12-12 (see
[PROJECT_PLAN.md](PROJECT_PLAN.md#december-12-decision-notices-and-weather-on-the-hosted-site)).

| Source | Use | What was verified | Open before use |
| --- | --- | --- | --- |
| [OurAirports data](https://ourairports.com/data/) ([pinned repository](https://github.com/davidmegginson/ourairports-data/tree/a9426f7711df70678dfb745ceaa3d8891bf98328)) | Airport catalog for the context service's airport links (`--airports`). Not drawn in the app, which shows only towered airports | Unlicense (public domain) at the pinned commit. `airports.csv` SHA-256 `b6ae8329691c9fc7b89d840e386fe65a9986e125c808cf885ae73e1ecb18aea8` (rechecked 2026-12-07). Built with `python -m atc_release.airports` into the ignored `data/local/app/` | Rebuild only from the pinned revision |
| [OpenFreeMap](https://openfreemap.org/) ([terms](https://openfreemap.org/tos/)) Positron style | Towers map basemap (MapLibre). The Live map keeps OpenStreetMap tiles | Free public instance, no key. Attribution is required, and MapLibre adds it. Automated bulk collection is prohibited | Keep the attribution, and do not bundle tiles |
| [FAA NAS Status](https://nasstatus.faa.gov/api/airport-status-information) | Airport status notices, nationwide | XML without a key. Closure, ground delay program and general delay elements are verified; ground stop elements are not yet seen in a capture. The FAA disclaimer (rechecked 2026-12-12) is a system-use notice and states no reuse terms; the feed is a U.S. Government work | **Approved 2026-12-12** for the hosted team site. Polled at most every 2 min, generic User-Agent, linked as the source |
| [Aviation Weather Center Data API](https://aviationweather.gov/data/api/) | METAR and TAF: KJFK, KLGA and KEWR locally; the open tower's station on the hosted site | 100 requests a minute, custom User-Agent requested, no cross-origin access. The [NWS disclaimer](https://www.weather.gov/disclaimer) (reviewed 2026-12-12) puts NWS information in the public domain, usable for any lawful purpose without claiming it, implying endorsement, or presenting modified content as official | **Approved 2026-12-12** for the hosted team site. Server-side only, at most every 5 min per station, credited, never presented as official |
| [adsb.lol API](https://www.adsb.lol/docs/open-data/api/) | **Retired 2026-12-12.** Was the tower panel's **Aircraft nearby** list for towers within 25 NM of NYC (2026-12-07 to 2026-12-12); removed as redundant with OpenSky on Live | ODbL 1.0, 500 requests a day per IP without a key, 429 with `Retry-After` | None. Not called by any code |

### Aircraft positions

| Resource | What it offers | Terms found | Decision |
| --- | --- | --- | --- |
| [OpenSky Network REST API](https://openskynetwork.github.io/opensky-api/rest.html) | `/states/all` for a bounding box. Anonymous: 400 credits a day at 10 s resolution. OAuth2 client credentials: 4,000 credits a day at 5 s resolution. A box under 25 sq° costs 1 credit | Free for research and non-commercial use according to secondary sources. The [terms page](https://opensky-network.org/about/terms-of-use) returned 403 to automated access | **Prototype source, opt-in.** The team keeps a copy of the accepted terms |
| [adsb.fi open data](https://github.com/adsbfi/opendata) | Free community ADS-B API, about 1 request/s | Personal, non-commercial use only. No resale or sublicensing. Attribution with a link | Candidate alternative |
| [adsb.lol](https://github.com/adsblol) | Community ADS-B API and history | Data described as ODbL, API code BSD-3-Clause. An API key may become required | Candidate alternative. Check the current terms first |
| [airplanes.live](https://airplanes.live/) | Free community ADS-B API, about 1 request/s | Not verified | Not reviewed |
| Team ADS-B receiver (readsb, dump1090, tar1090) | Local positions with no third-party terms | Hardware and local law | Candidate for an independent live setup |
| Flightradar24, FlightAware | Commercial flight tracking | Terms forbid scraping, and API access is commercial | **Not used** |

### Routes, airlines, and airframes

| Resource | What it offers | Terms found | Decision |
| --- | --- | --- | --- |
| [Virtual Radar Server standing data](https://github.com/vradarserver/standing-data), commit `bd5f5d5a` | Planned routes per callsign, airports, airlines, and about 17,800 airframes | CC0 1.0 | **In use.** A local pinned clone under `01_source_downloads/vrs_standing_data` in the data root. Not committed. Routes are planned per callsign and can be stale, so the app compares them with the flown track |
| OpenSky `/tracks/all` | The flown path of the aircraft's current flight. Worked anonymously on 2026-11-27 | Same as OpenSky above. The endpoint is documented as experimental | **In use, opt-in.** Fetched only when a flight is opened, cached for 2 min |
| [adsbdb](https://github.com/mrjackwills/adsbdb) | Route and airframe lookup API | Its README says the route data "may not be copied, published, or incorporated into other databases without the explicit permission of David J Taylor" | **Not used** |

### Live ATC audio

| Resource | What it offers | Terms found | Decision |
| --- | --- | --- | --- |
| [LiveATC.net](https://www.liveatc.net/legal/) NYC feeds (JFK, LGA, EWR: tower, approach, departure, ground, and related) | Live streams from volunteer receivers | Written permission received on 2026-11-27 and kept in `00_governance/permissions/`. It covers direct connection, automated transcription, local processing, and keeping short clips and transcripts. Credit LiveATC.net, use it for noncommercial testing, and avoid excessive connections. The permission excludes rebroadcast and public redistribution of audio | **Approved for on-device testing of the listed feeds.** The team also approves hosting ATCCast with a link to LiveATC for browser playback and capture and transcription on the listener's device. See the [December 8 deployment decision](PROJECT_PLAN.md#december-8-decision-liveatc-on-device-and-deployment) |
| LiveATC.net feeds serving the U.S. tower catalog | Available feeds serving any of the 583 catalog airports. Availability varies by airport | The project confirmed the feed scope for Pi transcription on 2026-12-12. Use the written grant in `00_governance/permissions/` to verify which delivery uses it covers | **Approved for noncommercial transcription on the Pi by project team members.** Map each enabled airport to its available feed IDs. Public transcript display and rebroadcast require written permission for those uses. See the [deployment decision](PROJECT_PLAN.md#december-8-decision-liveatc-on-device-and-deployment) |
| [RTLSDR-Airband](https://github.com/szpajder/RTLSDR-Airband) | Open-source multichannel AM airband receiver for RTL-SDR and other SDRs, with Icecast or file output | Software is open source. Recording and transcribing radio depends on local law | **Candidate** for a team-run live feed after a legal check |
| [ATCO2 one-hour test set](https://www.atco2.org/data) | Free real ATC audio with transcripts | Research use. The full corpus is paid through ELDA | Existing candidate. It could also drive the simulated channel |

### On-device streaming speech recognition

| Resource | Notes | Decision |
| --- | --- | --- |
| mlx-whisper (in use) | The prototype re-transcribes the audio heard so far about once a second with the pinned large-v3-turbo-4bit model. This is simple and reuses the verified model, but costs one model pass per update | **In use** for the prototype |
| [WhisperLiveKit](https://github.com/QuentinFuxa/WhisperLiveKit) | Self-hosted streaming server with LocalAgreement, Silero VAD, and an MLX backend | Candidate for continuous audio |
| [whisper.cpp stream example](https://github.com/ggml-org/whisper.cpp) | C/C++ streaming with Core ML encoder and VAD | Candidate if moving off Python |
| [WhisperKit](https://github.com/argmaxinc/WhisperKit) | On-device streaming for Apple platforms | Candidate for a native app |

Performance figures quoted in these projects' READMEs have not been measured
by this project.

### Language model reading (verified December 3, 2026)

| Resource | Use | Terms found | Decision |
| --- | --- | --- | --- |
| [Sign in with ChatGPT, open-source path](https://developers.openai.com/siwc/token-sharing-open-source) | Each listener signs in with their own ChatGPT account (Go, Plus, Pro, or Business), and the app spends that plan's included usage through `POST /v1/responses` | Self-serve for open-source and locally hosted apps. Apps hosted for others (website, phones) need OpenAI's interest form and review. The pages don't say whether plan-token requests follow API or consumer data rules | **Built for the local app, behind a permission gate.** Each recording's source must be approved for external processing |
| Driving chatgpt.com with a user's login | Not used | OpenAI's terms forbid automated or programmatic extraction of output "except through the API" | **Not used** |
