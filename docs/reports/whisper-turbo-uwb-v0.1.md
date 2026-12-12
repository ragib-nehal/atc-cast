# Whisper Turbo validation on UWB-ATCC v0.1

Run `turbo-uwb-01` finished on November 28, 2026 at 12:01 a.m. ET. This
experiment compares the original Whisper Turbo with a LoRA adaptation on
the same 1,835 validation recordings.

## Run identity

| Item | Value |
| --- | --- |
| Training implementation | Git commit `ea4eeb4b7db47516b02103bbe6623b8f4a941ded`, recipe `whisper-uwb-lora-v3` |
| Base checkpoint | `openai/whisper-large-v3-turbo`, revision `41f01f3fe87f28c78e2fbf8b568835947dd65ed9` |
| Training clips | 5,218 used, with 375 release clips across 32 development groups excluded |
| Validation clips | 1,835 with 13,241 normalized reference words |
| Train manifest SHA-256 | `3f0e059b41b26325c4e57d53020da51dafb10f8fdd9c4ef212aa71a1e99cf266` |
| Validation manifest SHA-256 | `b8ce217f67e80593d6c37091c4704f6a0222ab28970db08ddd5ac7e9dd26ca40` |
| Training | One NVIDIA TITAN X (Pascal), FP32, seed 42, batch 1, accumulation 8, learning rate 0.0001 |
| Adaptation | LoRA rank 8, alpha 16, dropout 0.05 on query and value projections |
| Runtime | PyTorch 2.7.1+cu118, Transformers 4.57.1, PEFT 0.18.0, Accelerate 1.12.0 |

The locked project holdout and the upstream test remained closed during
selection. The same normalizer and decoding settings were used for the base
and adapter runs. The recipe is documented in [GPU training](../guides/GPU_TRAINING.md).

## Word error rate

| Model | Optimizer step | Word edits | WER |
| --- | ---: | ---: | ---: |
| Base model | 0 | 10,675 | 80.62% |
| Epoch 1 | 653 | 3,942 | 29.77% |
| Epoch 2 | 1,306 | 3,534 | 26.69% |
| Epoch 3 | 1,959 | 3,303 | **24.95%** |

The run reached its three-epoch limit. Epoch 3 was selected by validation WER,
55.68 percentage points below the base model. This is a validation-set
improvement for the PyTorch experiment. The Mac application uses a separate
quantized model.

## Automated transcript field comparison

The comparison matches simple altitude or heading commands from corpus
references and scores each eligible field against both models' transcripts.
It covered 197 altitude examples and 24 heading examples among the
751 controller-labelled clips. Callsigns are scored only when the reference
matches the comparison script's normalized callsign form.

| Field | Eligible | Base matches | Epoch 3 matches |
| --- | ---: | ---: | ---: |
| Altitude target | 197 | 22 | 194 |
| Altitude unit | 197 | 23 | 195 |
| Heading target | 24 | 10 | 22 |
| Heading direction | 22 | 6 | 16 |
| Callsign text, both command families | 74 | 1 | 49 |
| All eligible altitude fields | 197 | 17 | 177 |
| All eligible heading fields | 24 | 6 | 12 |

These counts measure agreement with corpus transcripts on the eligible
subset. Callsign errors and missed heading directions remain visible even
after the WER improvement. Listening review with independent labels and
testing a converted, quantized candidate on the Mac app are pending.

The comparison script uses the private validation manifest and the two
prediction files from the verified run. Run it in the training environment
and pass both private paths explicitly.

```sh
python scripts/compare_validation_fields.py "$validation_manifest" "$run_dir"
```

The verified adapter SHA-256 is
`91a112fe9250c7afe689f24e2d9d402238077935adbe01f5a26ff9370190dc78`.
The adapter, transcripts, run receipts, and audio belong in private project
storage.
