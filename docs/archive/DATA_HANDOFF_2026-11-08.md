# Data work: November 8

Mohamed committed to the data pipeline in the project Slack group on November 5.
The latest team notes favor recorded transcripts because live audio is hard to
match to individual planes. The current product scope also uses recorded clips.

## Ready for review

- Local WAV intake and integrity checks.
- Source-review records tied to an exact source revision and retained evidence.
- Session-based splits, with duplicate audio and staged script families kept together.
- Separate inference manifests and reference transcripts.
- A UWB-ATCC local-export adapter and development-only pilot selection.
- The Google Drive data folders are created in Mohamed's account. They are private for now; team access and local sync still need to be checked.

Run instructions and limits are in [DATA_PIPELINE.md](../guides/DATA_PIPELINE.md).
Tests use generated tones and invented text. They do not establish ASR quality.

## Next work

| Task | Status / owner |
| --- | --- |
| Finish UWB-ATCC upstream terms review; keep ATCO2 as fallback | Open; Mohamed coordinates, team reviews |
| Create the Drive data folders | Done; folder structure matches DATA_MANAGEMENT.md |
| Add the team and check data-root access | Open; folders are currently private to Mohamed |
| Restrict locked test references before use | Open; agree on the data owner and reviewer |
| Import permitted WAVs from a pinned source revision | Blocked on source review and local source files |
| Inspect 30 development clips for altitude/heading coverage | Open; shared annotation task after import |
| Run ten development clips through pinned ASR | Open; coordinate with the ASR owner |
| Connect one clip to extraction and the interface | Open; agree the full result contract with the team |

The repo still has unnamed A/B/C/D lane placeholders. This note does not assign
the other members to lanes or claim their agreement. The Phase 1 gate remains
open until the real-data, compute, and one-clip evidence exists.
