# Fine-tuned Whisper in the Mac app (development check)

Measured on December 3, 2026 on an Apple M3 Pro in the app's own runtime
(mlx 0.32.4, mlx-whisper 0.4.3, greedy decoding, temperature 0, fp16 compute).
This is a qualitative development check, not the locked evaluation.

## Clips

The 32 reserved app and annotation-pilot clips listed in
`data/manifests/releases/uwb-v0.1.json` (122 s of audio, 263 reference words).
Training excluded their recording groups. The corpus transcripts were read only
by `scripts/compare_app_models.py`, never by the app. Word error rate uses a
dependency-free normalizer that joins spoken digits into numbers. It is not the
training report's normalizer, so the two WER figures are not directly comparable.

## Results

| Recognizer | WER | Command fields correct | Median s / clip | Load + warm-up | App result: explained / uncertain / unsupported |
| --- | ---: | ---: | ---: | ---: | --- |
| `base-4bit` (untuned, previous default) | 70.7% | 2 of 13 | 0.79 | 5.2 s | 1 / 7 / 24 |
| `uwb-lora-fp16` (**new default**) | 12.2% | 13 of 13 | 0.79 | 2.0 s | 5 / 9 / 18 |
| `uwb-lora-q8` | 13.7% | 13 of 13 | 0.81 | 1.6 s | 5 / 9 / 18 |
| `uwb-lora-q4` | 14.4% | 13 of 13 | 0.80 | 1.1 s | 5 / 9 / 18 |

"Command fields correct" counts controller clips whose corpus transcript holds
exactly one simple altitude or heading command, scored with the field rules
from `scripts/compare_validation_fields.py`.

Of the five clips the tuned model explains, four match the explanation the corpus
transcript gives. The fifth has the right instruction (descend to flight level 90)
but a misspelled callsign ("jobir" for "jobair"). Callsigns remain the weakest
field, as the [validation report](whisper-turbo-uwb-v0.1.md) found.

## Decisions

- **Default recognizer: `uwb-lora-fp16`.** It has the lowest error and matches the
  others on speed. The quantized versions save memory and load time, but on this
  Mac they decode no faster, because 4-second clips are not limited by weight bandwidth.
- **The untuned model stays loaded as a comparison** (`ATC_DEMO_COMPARE_MODEL`), so
  the same clip can be run on both without reloading.
- **Explanation rules now read the tuned model's spoken form** ("csa eight two
  seven" becomes "CSA 827"). The raw words stay as transcript evidence. A greeting,
  the facility name, and "radar contact" may come before the instruction, and
  "radar contact" is stated in the explanation. Any other extra wording still
  withholds the explanation.

## Speed

Both models answer a 4-second clip in under a second (real-time factor of about 0.2).
The slow first request seen earlier came from loading and compiling the model on the
first click. The server now loads and warms every recognizer at startup.

Reproduce:

```sh
.venv/bin/python scripts/compare_app_models.py --data-root "$ATC_DATA_ROOT" \
  --manifest 04_splits/uwb-v0.1/development.jsonl \
  --models base-4bit uwb-lora-fp16 uwb-lora-q8 uwb-lora-q4 --out comparison.json
```

The quantized models come from `scripts/quantize_mlx_whisper.py` with group size 64.
Their checksums are pinned in `RECOGNIZERS` in `src/atc_input/local_asr.py`.
