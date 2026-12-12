# ATC Plain English frontend handoff

## Start here

The CTP team is building a web experience for aviation enthusiasts who want to understand recorded air traffic control. A listener chooses a clip, hears the transmission, and learns who was addressed and what the controller asked them to do. They can inspect the exact words that support the explanation.

**Mohamed's direction for this redesign**

- Use the whole world as the map's starting view.
- Keep the interface simple and clear. Give the listener one obvious next action.
- Make the experience recognizable through its map, audio playback, and transcript evidence. Give motion a job in that sequence.
- Ground visual and copy choices in the project research below. Compare layouts with the same content so a palette change cannot stand in for a better design.

Start by reading [repository guidance](../../AGENTS.md), [product context](../product/PRODUCT.md), [the PRD](../product/ATC_Plain_English_PRD.md), and [the local demo guide](../guides/DEMO.md). The existing product scope is approved recorded audio for education and research. The team chat emphasized faithful plain-English explanations, exact critical fields, and uncertainty when the model cannot support an interpretation.

## The design problem

Compare two approaches to the same flow. In one, a world map leads to a recording and a compact player. In the other, listening takes priority and the world map opens when the listener wants to browse. Show how each works on a phone, where space is limited and a map can easily bury play or replay. Choose the approach that makes the path from finding a clip to understanding it clearest.

The first conversation preview was called Replay Studio. It showed a clip list, a Czech regional map, a waveform, a plain-English explanation, a command diagram, and transcript evidence simultaneously. Its best interaction was clicking a callsign or command value to highlight the matching words. In the descent example, flight level 180 appeared in the explanation, a chip, and a diagram. Use that duplication and the competing panels as examples of what to simplify.

The earlier preview in the design conversation uses illustrative clips and a silent waveform. The local demo is the source of real audio, transcripts, and result states.

### World map and recording coverage

- Use a world basemap. Favor quiet land, water, and borders at world scale. Reveal more map detail as people zoom.
- Display verified recording regions. The current demo manifest establishes **Czech airspace** as the available context. Treat it as a regional recording collection. Exact airport pins and aircraft tracks require location evidence at that precision.
- Use the map to find recordings and offer an accessible recordings list for the same selection. Selection works on click, touch, and keyboard. Keep playback and the explanation easy to reach on narrow screens.
- Radio Garden is a reference for the direct relationship between geography and listening. Develop an original visual treatment for this product. Natural Earth provides a public-domain world basemap. Prefer local, credited assets that work with the demo's same-origin content security policy and offline setup. [Radio Garden project](https://studiomoniker.com/projects/radio-garden) · [Natural Earth](https://www.naturalearthdata.com/) · [Map label hierarchy](https://docs.mapbox.com/help/dive-deeper/optimize-map-label-placement/)

### Hierarchy, color, typography, and motion

- Once a clip is selected, keep the selected context, playback, explanation, and result state easy to scan. Put transcript evidence and provenance one clearly labeled action away when space is tight. Keep the reason for uncertainty visible at the result.
- Give surfaces a function. Use a quieter divider between related items, an actionable boundary where a control needs one, and space where grouping is already clear. Avoid equal-weight card grids and repeated badges, headlines, summaries, or values.
- Define color by role. Separate basemap tones, active selection, textual hierarchy, interactive focus, and uncertainty. Pair a state color with a readable label and verify contrast. Choose a typeface that distinguishes callsigns, units, and place labels. Use tabular numerals when values or time change.
- Let the real audio position drive the waveform or playhead. Make map movement and selection transitions respond to user actions. A compass or altitude diagram earns space when it makes a specific supported instruction easier to understand. Respect reduced motion and preserve the same information in the static state.
- Write direct interface copy. Good examples are **Play recording**, **Read transcript**, and **Heading unclear. Replay the recording.** Use the backend's actual status and reason. Preserve exact callsigns, commands, units, values, and direction. Keep curated role, terminology definitions, and raw machine text identifiable. An explanation cannot supply a guessed intent or silently resolve a missing field.

## Use the existing app

Work from the repository root on a frontend branch based on `main`. The experimental Whisper changes are on `mohamed/atc-whisper-validation` in [PR #27](https://github.com/ragib-nehal/atc-cast/pull/27). Use the demo's pinned local recognizer for frontend verification.

The current frontend is HTML, CSS, and browser JavaScript in `src/atc_input/demo_assets/` (removed December 8, 2026; see git history). The Python server in [web.py](../../src/atc_input/web.py) serves explicitly named assets and binds to loopback. Reuse this setup for the first frontend pass. If a map needs another asset, give it an explicit same-origin route and preserve the existing content security policy.

| Endpoint | Use |
| --- | --- |
| `GET /api/clips` | List approved clips, duration, dataset context, and curated speaker role |
| `GET /audio/{clip_id}` | Play, replay, and seek in the source WAV |
| `POST /api/clips/{clip_id}/process` | Run local recognition and return the result and its provenance |

Read [the result schema](../../data/schemas/demo_result.schema.json) before rendering states. The current parser supports one heading or altitude instruction at a time. Results include `transcript_raw`, `status`, `reason`, `callsign.span`, and `commands[].value_span` when available. Those spans are text offsets. Click-to-highlight can use them now. Word-by-word audio synchronization needs aligned word timing in the browser contract.

The demo guide lists three real clips that cover an explained descent, an unclear heading, and an unsupported direct-to. The explained heading used in the earlier preview was illustrative. Label placeholders and synthetic cases and use the three existing recordings to verify the real flow locally. Use synthetic examples for screenshots or inputs sent to external design services. Keep private data and generated outputs local, keep the locked test closed, and keep the Python loader's data and provenance boundaries.

For local review, the existing ignored `.env` configures the demo. From the checkout, run `./scripts/dev demo --port 8770` and open `http://127.0.0.1:8770/`. Use `./scripts/dev test` for the repository tests. Pick another free loopback port if needed. See the [demo guide](../guides/DEMO.md) for setup on a fresh checkout.

## How to work with Claude Code

1. **Ground the work in one task.** Use the same three recordings in both layouts. Sketch which element has priority before selection, during listening, and after a result appears. Show how the hierarchy changes on mobile.
2. **Choose a direction based on the task.** Compare which version makes it easiest to find a clip, play it, tell who was addressed and what was requested, and recognize an uncertain result. Explain the tradeoff in a few sentences. Once selected, save a concise `DESIGN.md` with semantic colors, type roles, spacing, component examples, exact copy, and motion rules. Point it to the real player and other reusable components.
3. **Review it in separate passes.** Check hierarchy and component reuse, edit copy, then exercise audio, map selection, evidence, and accessibility in the browser. Compare screenshots with the chosen direction and remove anything that adds work for the listener.
4. **Verify real states before review.** Exercise the explained, uncertain, and unsupported clips, keyboard playback and selection, small-screen layout, reduced motion, and an unavailable-audio or processing error. An unfamiliar listener should be able to complete the core task without a walkthrough.

### Skills and evidence

- **Anthropic frontend-design** helps establish direction from real subject matter and challenges generic layouts before coding. Its design review is more valuable here than a fixed list of colors or fonts. Check whether the skill is enabled in Claude Code or read the source directly. [Skill source](https://github.com/anthropics/skills/blob/main/skills/frontend-design/SKILL.md) · [Anthropic's frontend design research](https://claude.com/resources/articles/improving-frontend-design-through-skills)
- **Impeccable** is a useful reference for focused critique. Its `distill`, `clarify`, and `audit` guidance matches this brief. Prefer a review pass and ordinary browser verification. Its live-edit fallback can run another agent with approval and permission checks disabled. [Impeccable documentation](https://github.com/pbakaus/impeccable)
- **A small design brief plus actual component examples** helps keep future agents on the same design. Atlassian reports that a portable `DESIGN.md` helped with a prototype, while richer component guidance performed better in its internal production test. [Google's design brief specification](https://github.com/google-labs-code/design.md/blob/main/docs/spec.md) · [Atlassian case study](https://www.atlassian.com/blog/ai-at-work/atlassians-design-md-is-here-what-we-learned-testing-portable-design-context-in-practice)
- **Read the Reddit feedback as qualitative evidence.** Repeated complaints include kit defaults, gradient headings, equal-weight cards, and filler labels. People also describe projects improving through a clear brief, intentional references, and real use. A community analysis sampled 3,033 comments across 125 selected threads. The HTTP Archive found no noticeable surge in the often cited purple colors among Tailwind pages. Evaluate hierarchy and relevance instead of trying to infer authorship from a single style. [Design discussion](https://www.reddit.com/r/UI_Design/comments/1tvb91q/ai_fatigue_from_seeing_same_designs/) · [Design critique discussion](https://www.reddit.com/r/UI_Design/comments/1w70kqb/question_about_websites_looking_like_ai_slop/) · [Comment analysis](https://github.com/JCarterJohnson/vibecoded-design-tells) · [HTTP Archive](https://almanac.httparchive.org/en/2025/generative-ai)
- **Check copy and actual use.** Pew measured changes in recurring wording and sentence patterns across web pages. Use GOV.UK's direct interface writing guidance for labels and feedback. Use Playwright or another existing browser workflow to test behavior alongside visual review. [Pew web writing analysis](https://www.pewresearch.org/data-labs/2026/08/20/how-much-of-the-internet-is-written-with-ai/) · [GOV.UK interface writing](https://www.gov.uk/service-manual/design/writing-for-user-interfaces) · [Playwright accessibility testing](https://playwright.dev/docs/accessibility-testing)

## Starting prompt

> Read `docs/FRONTEND_DESIGN_HANDOFF.md` first and follow the linked repo guidance. Redesign ATC Plain English as a simple, distinctive listening app with a world map. Compare a map-first and a listening-first layout using the same real demo clips, choose the one that makes replay and understanding easiest, and build that direction locally on a frontend branch. Reuse the existing demo API, keep map markers grounded in verified recording coverage, and make transcript evidence easy to inspect. Apply the research to hierarchy, type, color, components, copy, and motion. Show me the working desktop and phone layouts, the design choices you made, and what you verified with the real recordings.
