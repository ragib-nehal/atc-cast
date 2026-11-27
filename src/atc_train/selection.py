"""The validation rules for retaining and stopping an ASR experiment."""

import math
from dataclasses import dataclass

MIN_WER_GAIN = 0.005
PATIENCE = 2


@dataclass
class EpochSelection:
    anchor_wer: float
    best_wer: float = math.inf
    best_step: int | None = None
    stale_epochs: int = 0

    def observe(self, step: int, wer: float) -> None:
        if not math.isfinite(wer) or wer < 0:
            raise ValueError("Validation returned an invalid word error rate")
        if wer < self.best_wer:
            self.best_wer = wer
            self.best_step = step
        if wer <= self.anchor_wer - MIN_WER_GAIN + 1e-12:
            self.anchor_wer = wer
            self.stale_epochs = 0
        else:
            self.stale_epochs += 1

    @property
    def stop(self) -> bool:
        return self.stale_epochs >= PATIENCE
