# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Python 3.11 or later. Data intake and the local demo server use only the
standard library. Optional extras add local speech recognition on Apple
Silicon (`local-asr`, mlx-whisper), Whisper LoRA training (`train`,
transformers and PEFT) and the UWB-ATCC catalog reader (`uwb`, pyarrow).

The product frontend is **ATCCast**, a React and Vite app in
`web` that reads the local Python demo server and the
local context service (`python -m atc_api`) over loopback. The hosted site,
`https://atccast.app` (team only), is static files and a small Cloudflare Worker for
notices and weather; Live and Recordings come from the team's Pi. ChatGPT reading is
local only.

## Users

The primary-user hypothesis is an aviation enthusiast who already listens to recorded air-traffic-control communications, recognizes basic aviation concepts, and wants help understanding who was addressed and what action was requested.

Potential secondary users are plane spotters, flight-simulation hobbyists, and early student pilots using recordings for supplementary listening practice. ATC trainees, professional operators, pilots seeking clearance verification, and controllers performing operational work are outside the initial audience.

The internal user is a team member or evaluator who needs to inspect intermediate outputs, compare methods, trace errors, and reproduce results.

## Product Purpose

ATCCast is a retrospective educational and research demo for understanding English-language ATC transmissions, from approved recordings and from permitted live feeds. For a supported transmission, it combines audio replay, a machine transcript, structured instructions, a faithful plain-English explanation, and reviewed terminology definitions. ATC Plain English is the name of the research project behind it.

The product exists because a transcript alone can leave a beginner unsure which aircraft was addressed, what action was requested, and what specialized terms mean. Its central research question is whether structured extraction and explicit uncertainty can produce understandable explanations at useful coverage despite transcription errors.

The confirmed delivery outcome is a working interactive demo. Proposed success measures include factual fidelity, explanation coverage, correct explanation yield, safe handling of unsupported or ambiguous clips, critical-field accuracy, and improved learner comprehension. These are targets until measured by the project.

## Positioning

The differentiating mechanism is not transcription alone. The product links callsigns, commands, values, units, directions, qualifiers, speaker roles, and source evidence; validates the resulting meaning; and withholds a complete explanation when the evidence cannot support one.

It is intentionally designed to avoid making an incorrect transcript sound more trustworthy through fluent prose. Explanations are generated from validated structured fields, with deterministic templates as the baseline.

## Operating Context

ATCCast has three views behind a landing page. In **Recordings**, the learner selects a curated recorded clip, plays or replays it, and inspects the machine transcript and explanation. In **Live**, the learner plays an approved LiveATC feed on their device, reads each transmission as it is transcribed on that device, and follows nearby aircraft from OpenSky positions. In **U.S. towers**, the learner browses the 583 civil airports with an FAA-listed control tower, with FAA notices and weather where available, and can open Live tuned to a tower from its panel. The interface presents one of three explicit states: `explained`, `uncertain`, or `unsupported`. Definitions are separate from clip-specific facts, and cached, corrected, and fresh outputs are distinguishable.

The four-person team is working toward an approximately six-week demo. Large or restricted data, model weights, annotations, caches, and run artifacts live in a team-controlled shared drive. Git stores source registries, manifests, schemas, code, small permitted fixtures, and reports.

The demo must remain usable with precomputed labeled outputs if cloud compute is unavailable. A reproducible path for running the pipeline on an approved clip is still required.

## Capabilities and Constraints

- Use curated, permissioned recordings with known clip boundaries; no arbitrary public uploads.
- Use live audio only from feeds with permission on record. LiveATC.net feeds for JFK, LGA, and EWR are approved for noncommercial on-device testing under the operator's recorded conditions. Play, capture, and transcribe the audio on the same device, credit LiveATC.net, and avoid excessive connections. The permission excludes rebroadcast and public redistribution of the audio.
- Project team members may use the Pi for noncommercial transcription of any available LiveATC feed serving one of the 583 airports in the U.S. tower catalog. The permission record for each enabled feed governs audio and transcript delivery. See the [deployment decision](../project/PROJECT_PLAN.md#december-8-decision-liveatc-on-device-and-deployment).
- A live transmission is linked to an aircraft only when its explained callsign exactly matches a broadcast callsign. Recordings and stand-in or simulated feeds are never linked to aircraft flying now.
- FAA notices and weather run through one caching server: the local context service, or on the hosted site its Cloudflare Worker. Each layer states its source, fetch time, and whether it is live, stale, or unavailable; an empty list is never presented as normal operations.
- Support English transmissions in one selected recording or phraseology context before making broader claims.
- Support altitude changes or maintenance and heading changes first; additional command families are optional.
- Extract callsigns and complete command-value relationships while preserving original evidence spans and command order.
- Use curated speaker-role metadata for the MVP and disclose it as an input. Automated role recognition is optional and separately evaluated.
- Preserve critical meaning exactly: callsign, action, direction, number, unit, qualifiers, and order.
- Show specific uncertainty or unsupported reasons instead of guessing, silently dropping difficult clauses, or filling unknown values.
- Keep gold transcripts and reference labels separate from the inference path and locked test data separate from development and demo material.
- Retain model revision, configuration, intermediate outputs, validation results, run identity, and timing information.
- Use pretrained ASR rather than training a new speech recognizer within the six-week minimum. LoRA fine-tuning of a pinned pretrained model is an optional experiment, adopted only on validation evidence.
- Treat public availability, dataset licensing, media redistribution, and third-party processing permission as separate checks.
- No paid infrastructure, public deployment, or live inference on every interaction is required for the minimum demo.
- The team approves hosting ATCCast with LiveATC capture and transcription on the listener's device. Release timing follows the existing gates for audience and content. See the [deployment decision](../project/PROJECT_PLAN.md#december-8-decision-liveatc-on-device-and-deployment).

## Brand Commitments

The product name is **ATCCast**. **ATC Plain English** remains the research project's name.

The voice must be plain, precise, calm, and candid about uncertainty. It must never sound operationally authoritative, sensationalize mistakes, invent controller intent, or imply that a machine interpretation replaces replaying the source audio.

The visual system is recorded in `DESIGN.md`.

## Evidence on Hand

- `docs/product/ATC_Plain_English_PRD.md` contains the detailed product specification, proposed metrics, record contract, research basis, and intended-use boundary.
- `docs/project/PROJECT_PLAN.md` defines four delivery phases, eight milestones, four-person participation, phase gates, reduced-scope paths, and stretch work.
- `docs/project/RESOURCES.md` catalogs candidate datasets, models, research references, compute, APIs, and hosting options.
- `docs/project/DATA_MANAGEMENT.md` defines the shared-drive boundary, access model, manifests, split controls, and release review.
- `data/manifests/source_registry.csv` records the initial candidate and blocked-source decisions.
- `web/src/data/towers.json` is the bundled FAA NASR snapshot of towered airports, with its cycle date and checksum.

No dataset has been approved as the final source, no product performance has been measured, no user study has been completed. ATCCast runs locally; its visual system is recorded in `DESIGN.md`. Future work must not fabricate testimonials, measured outcomes, permissions, operational suitability, or broad geographic generalization.

## Product Principles

1. **Faithful before fluent.** A correct, literal explanation is more valuable than polished wording that changes or extends the transmission.
2. **Uncertainty is a product result.** Withholding an unsupported explanation is successful behavior, not a missing screen.
3. **Evidence stays inspectable.** Users and evaluators can trace outputs to the source clip, transcript, structured fields, validation result, and pinned pipeline revision.
4. **Scope follows evidence.** Claims stay within the permitted data, supported command grammar, and measured evaluation context.
5. **Education, never operation.** The product helps people study past recordings and must not be presented as a tool for navigation, clearance verification, or certified training.

## Accessibility & Inclusion

Audio controls must be keyboard accessible. Status and uncertainty cannot be communicated by color alone. Transcript, explanation, glossary content, and provenance must be distinguishable without relying only on visual styling. Error and abstention messages should explain what is unavailable and whether replaying the clip or choosing another clip is useful.

The product should use plain language without erasing exact aviation terms, numbers, units, or directions. Phraseology definitions must match the selected recording context rather than assuming every source uses United States terminology.
