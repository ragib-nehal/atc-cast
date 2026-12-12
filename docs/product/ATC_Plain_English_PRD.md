# ATC Plain English Product Requirements Document

**Version:** 0.3  
**Status:** Six week interactive demo plan with researched data and compute options  
**Prepared:** October 22, 2026  
**Planning horizon:** Approximately six weeks; exact delivery date to be recorded  
**Team:** Four members; named owners and weekly availability to be assigned

## 1. Product summary

Build a working interactive educational demo for aviation enthusiasts who listen to air traffic control (ATC) recordings but struggle to understand the terminology and instructions. For a supported transmission, the product presents the audio, a machine transcript, structured instructions, a faithful plain-English explanation, and short definitions of unfamiliar terms. When a callsign, number, instruction, or speaker role is uncertain, the product makes that uncertainty visible and withholds an interpretation it cannot support.

The proposed MVP uses a curated collection of recorded English-language transmissions. Reuse an existing automatic speech recognition (ASR) model; concentrate the team's data science work on extracting and linking callsigns, commands, and values, measuring error propagation, and deciding when to abstain.

The primary research question is: **Can a structured extraction and uncertainty layer produce correct, understandable explanations at useful coverage, despite errors in the transcript?**

The team has confirmed four members, approximately a month and a half, and a working interactive demo as the deliverable. Corpus selection and free cloud access are still being researched; no specific dataset permission, GPU allocation, or paid API budget is confirmed. Plan around a six-week schedule and a zero-dollar infrastructure target, subject to account eligibility and successful trials. The primary audience remains a provisional product recommendation. Evaluation targets are proposals; this document does not report measured results.

**Recommended project shape:** Reuse pretrained ASR, curate and label a small existing speech collection, and build the original contribution in command understanding, explanation fidelity, and uncertainty handling. Create a small set of original scripted recordings only for controlled tests or a shareable demonstration. Training an ASR model from scratch or collecting a large new radio corpus is outside the six-week plan. LoRA fine-tuning of a pinned pretrained Whisper model is an optional ASR experiment, adopted only on validation evidence.

## 2. Problem and intended users

ATC audio contains compressed phraseology, specialized vocabulary, rapid speech, and critical numbers. A transcript alone can leave a beginner unsure which aircraft was addressed, what action was requested, and what the terminology means. A fluent explanation can make an incorrect transcript more convincing, especially when a heading or altitude is wrong.

**Provisional primary user:** An aviation enthusiast who already listens to ATC recordings, recognizes basic aviation concepts, and wants help understanding what was said. Plane spotters and flight simulation hobbyists may fit this audience when understanding real recordings is their goal. This is a testable audience hypothesis, not a finding from user research.

**Why start here:** Their immediate task maps directly to the planned demo: replay a short clip, identify the aircraft, understand the instruction, and learn a term. A curated recording collection can demonstrate that value without adding a training curriculum, simulated radio conversations, or live flight context. Their comprehension can be assessed with concrete questions about who was addressed and what was requested.

**Potential secondary audience:** Early student pilots using recordings for supplementary listening practice. Expanding the product into a training aid would require a separate review of learning objectives and domain validation. ATC trainees and professional operators are outside the initial audience.

**Internal stakeholder:** A team member or evaluator who needs to inspect extraction errors, compare methods, and reproduce results.

**Core user story:** As an aviation enthusiast listening to a recording, I want to replay a transmission and see who was addressed and what was requested in familiar language, so I can follow the exchange without confusing a guess with something actually stated.

**Audience validation:** Recruit approximately 5–8 people who match this listening behavior for the proposed learner pilot. Ask whether the tool resolves a real point of confusion and whether they would use it for another recording. Revisit the audience after that pilot if comprehension improves but participants see little reason to return, or if another group shows a clearer need. Keep factual correctness requirements unchanged when the audience changes.

**Intended-use boundary:** The MVP is for retrospective education and research. Operational use by pilots or controllers, clearance verification, navigation, and certified training are outside its scope.

## 3. Proposed scope

| Area | MVP proposal | Deferred |
| --- | --- | --- |
| Audio | Curated, permissioned recordings; short clips with known boundaries | Live feeds, continuous streaming, arbitrary public uploads |
| Geography | One airport or one consistent phraseology context, selected after the data audit | Claims of broad airport or international coverage |
| Language | English transmissions | Translation and mixed-language interpretation |
| Commands | Altitude changes and maintenance, plus heading changes | Contact/frequency changes are P1; runway and taxi instructions, complex clearances, and emergencies are deferred |
| Understanding | Callsign, command, value, unit, and command-to-value association; curated role metadata for the demo | Automated speaker-role recognition is P1; tracking, dialogue state, and readback compliance checking are deferred |
| Explanation | Faithful paraphrase plus reviewed terminology definitions | Unsupported claims about the controller's motive or flight phase |
| Interface | Working interactive demo, confirmed deliverable; proposed local or private web interface with clip selection and replay | Accounts, billing, public deployment, production operations |
| Research | Extraction baselines, uncertainty experiments, reproducible evaluation, and optional LoRA fine-tuning of a pinned pretrained ASR model | Training an ASR model from scratch or a large foundation model |

If a transmission contains an unsupported instruction, an unresolved correction, or a condition that the parser cannot preserve, the MVP abstains from explaining the complete transmission. It must not silently drop the difficult clause and present the remainder as a complete explanation.

The one-airport preference is conditional on having enough suitable, permissioned data. If it prevents a credible evaluation, choose a documented broader recording context and narrow the generalization claim accordingly.

## 4. Source findings that affect the design

1. **The linked model is a candidate baseline, not a settled dependency.** Its card marks it deprecated as of August 24, 2025, reports 15.08% WER, and lists the ATCO2 one-hour test subset among its fine-tuning sources. Treat that subset as potentially contaminated for this model's ASR evaluation. [S1]
2. **A successor is available.** The linked Whisper Large v3 ATC model reports 6.5% WER on its own test set. This is an author-reported result, not a performance promise for this project. Compare candidates on the team's permitted data and available hardware; audit the successor's training provenance too. [S2, S3]
3. **ATCO2 provides useful supervision, with access distinctions.** The paper describes a four-hour test corpus with manual transcripts and a subset with callsign, command, and value labels. The project page offers a one-hour research subset and a separate updated XML annotation download. The larger corpus is distributed through ELRA. Inspect the actual annotations and applicable terms before relying on them. [S4, S5]
4. **Entity labels do not finish the product's labeling job.** The team still needs reference command-to-value associations, normalized meanings, supported/unsupported decisions, and explanation judgments for this product.
5. **LiveATC use follows the recorded permissions.** The October review could not access the public legal page. [S6] The project confirmed on December 12 that project team members may use the Pi for noncommercial transcription of any available LiveATC feed serving one of the 583 airports in the U.S. tower catalog. Each feed's written permission record governs audio and transcript delivery. The recorded-clip MVP remains independent of live feed availability. See the [deployment decision](../project/PROJECT_PLAN.md#december-8-decision-liveatc-on-device-and-deployment).

The model's license and the rights to its underlying recordings are separate checks. Public download access does not, by itself, settle whether audio can be redistributed in a demo or sent to a third-party model API.

## 5. User experience and functional requirements

### Primary flow

1. The learner selects a recorded clip from the approved collection.
2. The interface shows its duration and permitted contextual metadata, and provides audio replay.
3. The pipeline transcribes the audio and extracts the structured meaning.
4. The learner sees one of three states: explained, uncertain, or unsupported.
5. An explained clip shows the addressed callsign, each instruction, and a plain-English paraphrase beside the transcript. Learner mode adds definitions.
6. An uncertain or unsupported clip shows a specific reason and a replay option. The user can inspect the transcript without being shown a fabricated explanation.

### Interactive demo acceptance

The demo must let a reviewer complete the main flow without editing code: choose a clip, play or replay it, inspect the transcript and explanation, and expand or collapse learner definitions. The approved demonstration collection must contain examples of supported explanations, uncertainty, and unsupported content. These examples are separate from the locked quantitative test set.

The UI must be connected to real pipeline outputs. Precomputed outputs are acceptable for the curated collection when labeled, and the team must also provide a reproducible way to run the pipeline on an approved clip. Selecting a new clip must update all displayed content consistently. Include loading and processing-failure states where inference is invoked. Public hosting, arbitrary uploads, and live inference on every click are not required for the interactive deliverable.

### Required behavior

P0 means required for the MVP. P1 means optional after P0 requirements and evaluation are complete.

| ID | Priority | Requirement | Acceptance evidence |
| --- | --- | --- | --- |
| FR01 | P0 | Load approved clips from a versioned manifest and support replay | Every demo clip resolves to an audio file, source record, and permitted-use entry |
| FR02 | P0 | Display the machine transcript with its provenance | No reference or human-corrected transcript is presented as raw model output |
| FR03 | P0 | Extract callsigns and all supported command-value pairs | Multiple instructions remain distinct and values are attached to the correct action |
| FR04 | P0 | Respect curated controller, pilot, other, or unknown role metadata | A readback is not presented as a newly issued controller instruction; unknown role causes abstention; metadata is disclosed as an input |
| FR05 | P0 | Preserve exact critical meaning in explanations | Callsign, action, direction, number, unit, qualifiers, and command order match the reference meaning |
| FR06 | P0 | Apply explicit uncertain and unsupported states | No explanation is emitted when a required field fails the selected policy; reason codes are recorded |
| FR07 | P0 | Provide reviewed terminology definitions | Definitions have a source and are visibly separate from clip-specific facts |
| FR08 | P0 | Retain traceable intermediate outputs | Each run records model revision, configuration, transcript, extracted fields, source spans, validation results, and final state |
| FR09 | P0 | Separate cached, corrected, and fresh outputs | Precomputed results are labeled; corrections cannot overwrite the outputs used for evaluation |
| FR10 | P1 | Let reviewers flag incorrect explanations | Feedback is stored separately and does not modify the locked test set |
| FR11 | P1 | Add a constrained language-model paraphraser | It must pass the same factual checks as the template baseline and earn inclusion through evaluation |
| FR12 | P0 | Complete the interactive demo flow without code changes | A reviewer can select and replay clips, inspect real outputs, toggle definitions, and observe explained, uncertain, and unsupported states |

Use curator-verified speaker-role metadata for the six-week MVP and disclose it as an input. Automated role prediction is P1 and requires its own evaluation before use. Do not claim autonomous role recognition from a demo supplied with known roles.

### Example of an acceptable explanation

Illustrative input, under a confirmed context in which the altitude is in feet:

> DAL412 descend and maintain 3000, turn left heading 220.

**Plain English:** The controller tells DAL412 to descend to 3,000 feet and remain at that altitude, and to turn left to a heading of 220 degrees.

**Learner note:** “Maintain” means to stay at the assigned altitude. “Heading” describes the direction the aircraft is pointed. Definitions should be reviewed against the phraseology applicable to the selected recordings; the FAA glossary is a starting reference for a US context. [S7, S8]

**Why this instruction was issued:** Not established by this transmission alone.

Keep the exact heading; a rough compass description must never replace 220 degrees. Preserve the callsign as heard unless a verified mapping supports an expansion. Do not silently convert a flight level to an ordinary altitude or infer a missing unit without a documented context rule.

For an ambiguous value, show a message such as: **“The heading could not be determined reliably. Replay the audio; a complete explanation is unavailable.”**

## 6. Processing approach and data contract

Use a modular pipeline so each stage can be evaluated independently:

1. **Input validation:** Confirm supported audio format, clip boundaries, and source permission; detect empty or unusable input.
2. **ASR:** Run a pinned pretrained model, or a LoRA adapter on one that has passed validation; preserve raw output and available diagnostic scores.
3. **Extraction:** Read the declared role metadata and extract entities, action types, and command-value associations. Automated role detection is optional.
4. **Normalization:** Convert supported spoken numbers and terms into typed fields while retaining the original spans.
5. **Validation and abstention:** Check completeness, consistency, supported grammar, and uncertainty signals.
6. **Explanation:** Render deterministic templates from validated fields, then add reviewed glossary entries.
7. **Presentation and logging:** Display the result and save the intermediate record for evaluation.

An optional language model may rewrite validated content for readability. It must not choose missing numbers, repair callsigns by guessing, introduce new facts, or supply a controller motive. If it fails validation, fall back to the template or abstain.

### Minimum record schema

| Field | Purpose |
| --- | --- |
| `clip_id`, `source_id`, `session_id`, `split` | Provenance, grouping, and reproducible evaluation |
| `audio_path`, `duration_s`, `context` | Input and explicitly allowed airport, language, and unit context |
| `transcript_raw`, `asr_revision` | Unmodified model output and model identity |
| `speaker_role`, `role_source` | Controller, pilot, other, or unknown; predicted or curated |
| `callsign_raw`, `callsign_normalized`, `callsign_span` | Exact source evidence and any documented normalization |
| `commands[]` | Ordered actions with type, value, unit, direction, qualifiers, and evidence spans |
| `uncertainty_signals`, `validation_errors` | Reasons for allowing or withholding an explanation |
| `status`, `abstention_reason` | Explained, uncertain, or unsupported |
| `explanation`, `glossary_ids` | Final wording and reviewed definitions |
| `pipeline_revision`, `run_id`, `timings` | Reproducibility and runtime analysis |

Reference transcripts and gold labels belong in a separate evaluation record and must not be read by the inference pipeline. Keep unknown values null instead of filling them with plausible guesses.

### Confidence policy

ASR scores, extractor scores, and decoder agreement are candidate signals, not automatically calibrated probabilities of correctness. Start with explicit checks for missing fields, conflicting values, uncertain roles, and unsupported constructions. Evaluate additional uncertainty signals on development data.

Select a policy on the validation split that trades explanation coverage against factual errors. Freeze it before opening the final test results. Show qualitative uncertainty reasons in the MVP; display numerical confidence only if its calibration has been measured and documented. Agreement between two models does not establish correctness.

## 7. Data acquisition and annotation

### Existing data versus a new corpus

**Recommendation:** Build a project-specific labeled corpus from existing recordings. The team's new labels should describe command-value relationships, normalized meanings, supported scope, ambiguity, and explanation correctness. This is useful original data science work even though the audio and ASR weights already exist.

| Approach | Recommended use | Reason |
| --- | --- | --- |
| Existing audio with transcripts and labels | Main development and evaluation source | Reduces transcription effort and provides realistic or documented simulated speech |
| New labels on a curated existing subset | Core team contribution | Supplies the product-specific relationships and explanation references absent from basic transcripts |
| Team members reading original scripts | Optional controlled tests and shareable demo clips | Gives known intended content and new recordings, but limited voices and scripted delivery do not represent real ATC |
| Text-to-speech or generated text | Optional development augmentation and parser tests | Can cover numbers and edge cases; human review is required, and synthetic examples are not independent real-audio evidence |
| Collecting new live radio recordings | Deferred | Acquisition, permissions, segmentation, and annotation would compete with the six-week product work |

No ASR training from scratch is planned. LoRA fine-tuning of a pinned pretrained Whisper model is an optional ASR experiment (issue #13). If the team trains a text model, prioritize a small extractor and compare it with the rules baseline. Generated examples may supplement development; keep generated script families and all audio variants out of the real-audio holdout.

### Dataset shortlist

| Source | What is available | Recommended role and limitation |
| --- | --- | --- |
| ATCO2 one-hour research subset | Recorded ATC speech plus a separate updated XML download with verified entity tags [S5] | First inspection and labeling pilot. Check included terms for the intended learning and evaluation workflow. The linked medium ASR lists this subset as training data [S1]. |
| UWB-ATCC via the research maintainer's dataset card | About 20 hours of transcribed controller/pilot speech; role labels; card lists CC BY-NC-SA 4.0 [S9] | Alternative source for a curated real-audio subset. Original repository could not be retrieved in this review, so verify the distributed license. Also listed among the medium model's training sources [S1]. |
| ATCOSIM from TU Graz and EUROCONTROL | Ten hours of clean, simulated controller speech with transcripts and session/speaker metadata [S10] | Development or a separately reported simulated-speech evaluation. Its license permits research and development and internal redistribution; do not assume permission to republish audio. It explicitly excludes operational personnel training/appraisal [S11]. |
| Larger ATCO2 packages | Additional data through ELRA [S4, S5] | Optional if an existing institutional license provides access; not a dependency for the zero-dollar plan |

Start with the official ATCO2 subset and its updated annotation files. If permitted use, command coverage, or sample count is insufficient, inspect UWB-ATCC next. Use ATCOSIM when clean simulated speech helps development; label those results separately. Select one main source by the end of week one rather than implementing all three.

**Independence matters:** ATCO2 and UWB-ATCC are not automatically unseen audio for an ATC-tuned model. Changing to another pretrained model or a different corpus does not prove independence either. Audit the selected pairing; if provenance remains unresolved, make the quantitative claim about the team's held-out text-understanding task and label audio results as an internal benchmark with unresolved pretraining overlap.

### Small original recording set

If useful, cap this at 20–40 short recordings and one half-day of team effort after the main data source is selected. Write original scripts from the supported grammar; include correct cases, confusing numbers, missing callsigns, and unsupported clauses. Obtain speakers' agreement to the intended use, retain the clean original, and verify the actual spoken transcript rather than treating the script as what was necessarily said.

Tag every sample as staged. If using noise or other augmentation, keep the original and all variants in the same split. A controlled holdout must also reserve script families and, where practical, speakers. Report it separately: newly recorded speech can test controlled behavior but cannot establish performance on real radio traffic. These recordings can serve a public demo if the team has permission to share them and corpus audio cannot be redistributed.

### Week one data gate

Data access is not yet confirmed. Inspect the shortlisted source, obtain its accompanying terms, and verify a small usable sample before making the airport-specific demo or model choice final. Record:

- Source, version, retrieval date, permitted uses, attribution, redistribution restrictions, and whether third-party processing is permitted.
- Audio duration, language, airport or phraseology context, recording sessions, and available annotations.
- Known or unresolved overlap with every candidate ASR model's training data.
- The command families, ambiguous cases, and speaker roles actually represented.

Use a 30-clip annotation pilot, drawn from development data, to estimate effort and settle the schema. **Target:** 300 labeled corpus transmissions, approximately 150 for development or training, 50 for validation, and 100 for a locked final test. **Reduced scope:** 200 transmissions, approximately 60 development, 40 validation, and 100 test, favoring rules or a constrained pretrained extractor over training from scratch. Select the feasible target after the pilot; confirm these counts are supported by independent recording groups. Keep staged recordings and synthetic cases separate, and label any simulated-corpus results explicitly.

Split by recording session or original recording before generating clips or augmentations. Group duplicates and related segments together; hold out speakers where identifiers make that possible. Use approximate counts rather than breaking session boundaries to hit exact proportions. Preserve a representative test distribution and report difficult cases in a separate challenge set.

### Preventing misleading evaluation

- Do not use the ATCO2 one-hour subset as an independent ASR test for the linked medium model without resolving its stated training overlap.
- A new random split of an already exposed corpus does not remove pretrained-model contamination.
- A clean split for the team's text extractor can support an extraction claim even when ASR overlap is unresolved; it cannot support an independent end-to-end ASR generalization claim.
- If a model's complete training provenance is unavailable, report independence as unresolved. Distinguish internal prototype performance from evidence of generalization.
- Keep the final test set out of prompts, few-shot examples, rule development, confidence tuning, and demo-driven fixes.

### Annotation protocol

Label each clip's reference transcript, speaker role, callsign, all commands and associated values, units, direction, qualifiers, support status, and audible ambiguities. Record a reference meaning checklist; a single preferred paraphrase is insufficient to judge semantic correctness.

Two annotators independently review the final test set. Double-label at least 20% of development data to detect inconsistent rules. Resolve disagreements through an adjudicator with relevant aviation knowledge, if available. Mark unresolved audio as ambiguous rather than forcing a gold number. If domain expertise is unavailable, restrict the explanation vocabulary and describe the validation limitation.

Create an additional small challenge suite covering number substitutions, negation, corrections, mixed supported and unsupported commands, readbacks, missing callsigns, silence, and overlapping speakers. Clearly separate synthetic tests from real-audio performance metrics.

## 8. Data science experiments

### Baselines and candidate methods

| Experiment | Comparison | What it answers |
| --- | --- | --- |
| ASR selection | At most two pretrained candidates within the compute budget, plus optionally one LoRA fine-tuned adapter compared with its untuned base | Which gives the best critical-field accuracy and runtime on suitable data? |
| Extraction | Rules and normalization versus one learned or constrained extraction method | Does the added method improve entity and command-value accuracy? |
| Error propagation | Same extractor on gold transcripts and ASR transcripts | How much downstream performance is lost because of transcription errors? |
| Uncertainty | Always explain versus the selected abstention policy | How many incorrect explanations can be avoided at a useful coverage level? |
| Explanation | Templates versus optional constrained paraphrasing | Does readability improve without losing factual correctness? |

Use the same eligible clips for paired comparisons. Select candidates and tune rules on development data. Run the final test only after freezing the pipeline. A simple method remains a valid final choice if it performs best or its complexity is easier to justify.

Record critical errors separately from aggregate WER. A lower WER does not establish that callsigns, altitudes, headings, and frequencies are more accurate.

## 9. Evaluation and proposed success criteria

### What counts as a correct explanation

An explanation is correct only if it preserves the complete reference meaning of the supported transmission. Reviewers assess it against the audio and adjudicated reference, not just against the ASR transcript.

It must:

1. Identify the correct addressed aircraft and represent the speaker's role correctly.
2. Preserve every instruction, its associated value and unit, and any direction, negation, condition, or correction.
3. Add no unsupported factual claim, including a specific reason for the controller's action.
4. Express the result in language the intended learner can understand.

Score factual fidelity and readability separately. A polished explanation with an incorrect number fails factual fidelity. An unexplained but correctly withheld ambiguous clip is useful behavior, but it is not counted as a correct explanation.

### Metric definitions

Let **E** be the locked set of clips independently labeled intelligible and within supported scope. Let **A** be the subset of E for which the system emits a complete explanation, and **C** the subset of A that passes every factual check.

| Metric | Definition | Proposed MVP target |
| --- | --- | --- |
| Explanation fidelity | `C / A`; report undefined if A is empty | At least 95% |
| Explanation coverage | `A / E` | At least 70% |
| Correct explanation yield | `C / E`; measures useful correct output across all eligible clips | At least 66.5%, implied by the two targets above |
| Unsupported or ambiguous handling | Fraction of clips outside E that are correctly withheld | At least 95%; report erroneous explanations separately |
| Critical factual errors | Answered clips with a wrong, invented, or omitted callsign, action, number, unit, qualifier, or role; report count and rate | No more than 5% of answered eligible clips; also report all errors outside E |
| Unsupported reasons | Outputs that assert an ungrounded controller motive | Zero observed in the reviewed release set |
| Entity extraction | Exact-span, per-class precision, recall, and F1 on gold transcripts | Macro F1 at least 0.90, provisional |
| Command understanding | Precision, recall, and F1 of exact normalized command tuples on ASR output | F1 at least 0.85, provisional |
| ASR quality | WER plus callsign and numeric-field accuracy | Diagnostic; select using downstream performance too |
| Learner comprehension | Accuracy on who/action/value questions versus transcript-only presentation | Directional improvement; quantify in a small pilot |

Targets are proposed product goals, not established model capabilities. Confirm or revise them after the baseline and before final testing. Do not lower them after seeing the test results and describe that as passing the original target.

Also report total output coverage over all test clips, counts of uncertain and unsupported outcomes, and results by command family, number of commands, audio quality, and role. This prevents good results on a small easy subset from hiding broad abstention or failures outside scope.

For command tuples, require the callsign, action, value, unit, direction, and applicable qualifiers to match after documented normalization. Score missing and extra commands as errors. Do not confuse finding the right entities with attaching the right number to the right command.

### Review procedure

- Reviewers score factual pass/fail without knowing which method produced the output. Track agreement before adjudication.
- Rate readability separately on a simple three-point rubric: unclear, understandable with effort, or clear.
- For learner testing, recruit approximately 5–8 representative users if available. Counterbalance transcript-only and explanation conditions across comparable clips; avoid showing the same user the same clip twice. Treat this as formative evidence, not a population-level claim.
- Report sample sizes and uncertainty intervals, preferably accounting for session grouping when enough sessions exist. A 100-clip test supports only a limited estimate; zero observed errors does not establish zero risk.
- Run the separate challenge suite as behavioral regression tests. All designated must-abstain cases must withhold explanations before the demo is released.

## 10. Nonfunctional requirements and delivery

**Reproducibility:** Pin model revisions, dataset manifests, split assignments, normalization rules, prompts if used, thresholds, and dependencies. Provide one documented command or notebook entry point that regenerates the evaluation report from authorized local data.

**Runtime and available compute:** No specific GPU allocation or API budget is confirmed. Use the options below as candidates and verify one with a 10-clip trial in week one. Precompute curated demo outputs. Proposed cached-result target: under two seconds to display after selection on the demo machine, measured separately from audio loading. Measure fresh inference latency, memory use, and processing time per audio minute on declared hardware; set a fresh-inference budget after the trial.

### Free compute and API research

Public documentation checked October 22, 2026. These are advertised options, not verified entitlements for the team's accounts. Free notebook GPUs, hosted speech APIs, text-generation APIs, and demo hosting solve different parts of the workflow.

| Option | Verified public offering or limitation | Use in this project |
| --- | --- | --- |
| Google Colab Free | Free GPU access is offered, but hardware and availability vary. Free sessions run at most 12 hours depending on usage and availability; idle sessions time out [S12]. | First choice to trial custom ATC model weights and batch transcription. Save results frequently; do not depend on a session for demo hosting. |
| Groq speech API | Supports Whisper Large v3 and Turbo. Published limits show 20 requests/minute, 2,000/day, 7,200 audio seconds/hour and 28,800/day for each; check the account's exact limits. Free-tier uploads are limited to 25 MB [S13, S14]. | General Whisper baseline or fallback when external processing is permitted. This serves Groq's listed models, not the arbitrary jacktol fine-tune. |
| Gemini Developer API | Selected models offer free input/output usage with limits. The free tier states that content is used to improve Google's products [S15]. | Optional text-extraction or paraphrase experiment with permitted content. Templates remain the MVP explanation method. |
| Hugging Face ZeroGPU | Eligible personal accounts with verified email and age over 30 days may host up to two Gradio ZeroGPU Spaces. Free users receive five minutes of GPU quota daily and queueing applies [S16]. | Optional hosted inference demo if account eligibility and model compatibility are verified. Not the batch-processing or training plan. |
| Hugging Face Static Spaces | Static Spaces are free; new ordinary Gradio/Docker compute Spaces require a paid plan, with the stated ZeroGPU exception [S17]. | Optional HTML/JavaScript demo with cached outputs and permitted audio. Static hosting cannot run a Python ASR backend. |
| Hugging Face Inference Providers | Current pricing lists no monthly inference credits for free users [S18]. | Do not budget this as a free hosted ASR service. Model downloads and hosted inference are different services. |
| Kaggle Notebooks | Candidate GPU notebook alternative. Its official documentation did not expose a verifiable current free quota in this review [S19]. | Check accelerator eligibility and the quota shown in the account before scheduling work. No fixed allowance is assumed here. |

**Recommended arrangement:** Run a pretrained ATC model in short Colab batches, store transcripts and structured results, and run the interactive demo locally from those results. If a shareable URL is required, use static hosting only for materials the team may redistribute. Try Groq's general Whisper as a comparison or compute fallback when the source permits that transfer. Do not add a generative API dependency just to rewrite deterministic command templates.

The successor ATC model's card currently shows no deployed Inference Provider, so a Hugging Face repository link alone does not provide an API endpoint [S2].

### Week one compute trial and fallback

1. Confirm an account can obtain the chosen resource and record the actual GPU, memory, or API quota.
2. Process 10 authorized development clips, including noisy and multi-command examples; record failures, runtime, and critical-value accuracy.
3. Cache transcripts by audio hash, model revision, and decoding configuration. Save outputs after each small batch so a runtime reset does not require starting over.
4. If GPU access fails, trial the allowed hosted ASR baseline or a smaller local model. Compare quality before changing the chosen pipeline; CPU speed is a measured constraint, not a guarantee.
5. Keep a runnable local UI and a fixed, labeled cache for demo day. Treat fresh inference as an optional demonstration path, not the only way to show the product.

Do not count separate teammates' accounts as a way to bypass provider quotas. Select providers based on authorized use and working access, not an assumed combined allowance. No paid subscription or cloud instance is part of this plan.

**Usability:** Keep audio controls keyboard-accessible, show uncertainty in words rather than color alone, and distinguish transcript, explanation, and glossary content visually. Error states should say what failed and whether replay or another clip is useful.

**Data handling:** Store only approved recordings and metadata. Keep credentials outside the repository. Do not send recordings or transcripts to an external API until that processing is permitted by the source terms and project policy. Public access is a separate release decision from a private research demo.

**Primary deliverable, confirmed:** A working interactive demo using approved recorded clips.

**Supporting handoff, proposed:** A reproducible pipeline; an annotation guide and permitted data manifest; a concise baseline and experiment report; an error analysis with representative failures; and a limitations statement. These support the demo and its credibility; a separate academic report or public production deployment has not been requested. The evaluation report must distinguish gold-transcript results, ASR-input results, and full explanation results.

## 11. Six week delivery plan for four members

The team has four members and approximately six weeks. Weekly hours and individual skills remain unknown, so the work allocation below is a proposal. Assign names at kickoff. Annotation and review are shared tasks; the data owner should not be expected to label the entire corpus alone.

| Member | Primary responsibility | Concrete output |
| --- | --- | --- |
| 1 | Data and evaluation | Source/permission record, annotation guide, splits, adjudication process, final metrics |
| 2 | Audio and ASR | Compute trial, model benchmark, transcription pipeline, caching and run metadata |
| 3 | Extraction and explanation | Rules baseline, one comparison method if feasible, command linking, templates, abstention |
| 4 | Application and integration | Interactive UI, audio replay, evidence views, result states, local demo package |

Use agreed interfaces for the clip manifest and structured output in week one. All four members help annotate the pilot; a reviewer should not be the sole judge of their own labels or model outputs.

| Week | Main work | Exit evidence | Suggested owner |
| --- | --- | --- | --- |
| 1 | Choose data; verify terms and model overlap; run 10-clip compute trial and 30-clip annotation pilot; agree schema | Usable data and compute route; one clip completes the pipeline; UI shell exists | All members |
| 2 | Freeze splits; finish rules/template baseline; connect cached results to UI; continue shared labeling | Select, replay, and explain a clip in the actual app; baseline metrics | Members 2, 3, 4; member 1 coordinates labels |
| 3 | Finish prioritized labels; compare extraction methods; measure gold versus ASR input; add uncertainty reasons | Chosen extraction approach and error analysis; full result states in UI | Members 1, 2, 3 |
| 4 | Tune thresholds on validation data; run challenge tests and a small learner pilot; freeze feature scope | Integrated demo; confirmed evaluation policy and final bug list | Members 3, 4; all assist review |
| 5 | Freeze pipeline; evaluate locked test; adjudicate explanation ratings; prepare report | Final metrics, sample counts, and limitations; repeatable demo package | Member 1 leads; all review |
| 6 | Fix presentation and integration blockers; rerun affected checks; rehearse without cloud GPU | Working interactive demo, saved outputs, setup instructions, and final handoff | Whole team |

If final-test findings drive model, rule, or threshold changes, record that the test is now part of development. Use a fresh holdout for new independent claims, or report the limitation explicitly.

**Scope reduction order:** Remove optional language-model paraphrasing, additional command families, and interface polish first. Keep the baseline, trustworthy evaluation, and uncertainty behavior. If independent audio is unavailable, deliver a clearly labeled text-understanding study plus a qualitative audio demo rather than an unsupported generalization claim.

## 12. Risks and release conditions

| Risk | Consequence | Mitigation and decision |
| --- | --- | --- |
| Source access or intended use is not verified | Data cannot support the chosen workflow or demonstration | Resolve a small usable sample in week one; use permitted staged audio for public demonstration if needed |
| Pretrained ASR saw the test audio | End-to-end results overstate generalization | Audit provenance; obtain an independent holdout or limit the claim |
| Critical values are mistranscribed | Explanation confidently changes the meaning | Evaluate critical fields; abstain on uncertain cases; retain replay and evidence |
| Entity-to-command links are wrong | Correct numbers are attached to the wrong actions | Label and score relations and full tuples, not just entity spans |
| Controller intent is invented | Learner receives an unsupported story | Use reviewed definitions; leave the specific reason unknown unless evidenced |
| Labels or domain expertise are insufficient | Incorrect reference meanings distort evaluation | Pilot annotation, adjudication, narrower grammar, and explicit limitations |
| Free compute is unavailable or annotation exceeds capacity | Team spends the six weeks on infrastructure or labeling | Benchmark early; use saved batch outputs; reduce to 200 corpus clips and two command families if needed |
| Abstention hides weak performance | High fidelity appears useful despite very low coverage | Report fidelity, coverage, correct yield, and rejection errors together |

The MVP is ready for a scoped research demo when P0 behavior is verified, applicable data permissions are recorded, the selected evaluation policy is frozen and reported, and the declared targets are met or the shortfall is clearly presented. Missing a target can still be a useful research result; it must not be represented as a successful product release criterion.

No claims of real-time readiness, operational suitability, or broad geographic generalization are part of this release.

## 13. Questions and decisions for the team

### Confirmed inputs and provisional decisions

| Item | Current position | Status |
| --- | --- | --- |
| Main deliverable | Working interactive demo | Confirmed by the team |
| Team | Four members | Confirmed; names, skills, and weekly hours to assign |
| Data access | Existing corpus recommended; shortlist in Section 7 | Still under research; no specific source approved for this workflow yet |
| Compute | Zero-dollar target using free notebook/API options | Candidates researched; account eligibility and actual access unverified |
| Primary audience | Aviation enthusiasts who already listen to ATC and want help understanding it | Recommended starting point; may change after testing |
| Timeline | Approximately six weeks | Confirmed approximate duration; exact delivery date to record |
| Domain reviewer | Aviation expertise for reference meanings and glossary review | Availability not confirmed |

### Remaining questions with the greatest effect on scope

1. **Capacity and assessment:** What are each member's skills and weekly hours, the exact presentation date, and any rubric the demo must satisfy?
2. **Selection outcomes:** Which shortlisted source and free compute route pass the week-one sample and access checks? These are research tasks, not assumed existing resources.
3. **Review and distribution:** Is an aviation expert available for a small reference review, and is a local/private demo sufficient or is a public URL required?

### Additional decisions to close before implementation

| Decision | Proposed default | When to resolve |
| --- | --- | --- |
| Audience checkpoint | Validate the enthusiast audience with a small listening and comprehension pilot | Week 4 |
| Learner mode | Explain terminology; do not infer a specific controller motive | Scope review |
| Audio mode | Curated recorded clips | Scope review |
| Target airport or context | Select after checking corpus suitability and permissions | Week 1 |
| ASR candidate | Benchmark a small shortlist; do not automatically adopt the deprecated model | Week 1 |
| Explanation method | Deterministic templates first | Week 2 |
| Main scientific contribution | Structured extraction and uncertainty-aware explanation | Scope review |
| Quality tradeoff | Prefer withholding doubtful explanations; target at least 70% eligible coverage | Week 2 |
| Hosting and publication | Local or private demo; distribution only when permitted | Before release |
| Annotation and adjudication owners | Named team members plus domain reviewer if available | Week 1 |

## 14. References

Sources reviewed October 22, 2026. Reported model performance belongs to the source authors and has not been reproduced by the team. Pricing and free-tier terms may change; account-specific access has not been tested. Source findings and proposed project decisions are distinguished in the relevant sections.

- **S1.** [Whisper Medium EN fine tuned for ATC model card](https://huggingface.co/jacktol/whisper-medium.en-fine-tuned-for-ATC/blob/main/README.md). Deprecation notice, reported performance, and listed training sources.
- **S2.** [Whisper Large v3 fine tuned for ATC model card](https://huggingface.co/jacktol/whisper-large-v3-finetuned-for-ATC). Successor candidate and author-reported WER.
- **S3.** [ATC ASR Dataset](https://huggingface.co/datasets/jacktol/ATC-ASR-Dataset). Dataset linked by the successor; complete training-overlap provenance remains to be established for the selected evaluation data.
- **S4.** [ATCO2 corpus paper](https://arxiv.org/abs/2211.04054). Corpus structure and available annotation types.
- **S5.** [ATCO2 official data page](https://www.atco2.org/data). Research subset, updated entity annotations, and corpus access information.
- **S6.** [LiveATC legal page](https://www.liveatc.net/legal/). Not successfully retrieved during this review; terms remain unverified.
- **S7.** [FAA Pilot Controller Glossary entry for maintain](https://www.faa.gov/air_traffic/publications/atpubs/pcg_html/glossary-m.html).
- **S8.** [FAA Pilot Controller Glossary entry for fly heading](https://www.faa.gov/air_traffic/publications/atpubs/pcg_html/glossary-f.html).
- **S9.** [Research maintainer's UWB-ATCC dataset card](https://huggingface.co/datasets/Jzuluaga/uwb_atcc). Transcripts, role labels, corpus size, and stated license; original LINDAT page could not be retrieved.
- **S10.** [ATCOSIM official corpus page](https://www.spsc.tugraz.at/databases-and-tools/atcosim-air-traffic-control-simulation-speech-corpus.html). Corpus size, simulation setting, transcripts, and metadata.
- **S11.** [ATCOSIM original license](https://www2.spsc.tugraz.at/databases/ATCOSIM/DOC/license.txt). Research/development use, internal redistribution, and operational-training exclusion.
- **S12.** [Google Colab FAQ](https://research.google.com/colaboratory/faq.html). Free resources, variability, runtime limits, and acceptable-use restrictions.
- **S13.** [Groq rate limits](https://console.groq.com/docs/rate-limits). Published speech limits and account-specific qualification.
- **S14.** [Groq speech-to-text documentation](https://console.groq.com/docs/speech-to-text). Supported speech models and free-tier upload limit.
- **S15.** [Gemini Developer API pricing](https://ai.google.dev/gemini-api/docs/pricing). Selected-model free usage and stated data-use distinction.
- **S16.** [Hugging Face ZeroGPU documentation](https://huggingface.co/docs/hub/spaces-zerogpu). Hosting eligibility, Gradio support, daily quota, and queues.
- **S17.** [Hugging Face Spaces overview](https://huggingface.co/docs/hub/spaces-overview). Static hosting and compute-Space creation requirements.
- **S18.** [Hugging Face Inference Providers pricing](https://huggingface.co/docs/inference-providers/en/pricing). Current free-account credit policy.
- **S19.** [Kaggle Notebooks documentation](https://www.kaggle.com/docs/notebooks). Current free GPU quota could not be verified from the retrieved page; no allowance is assumed.
