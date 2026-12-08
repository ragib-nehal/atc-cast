/** Which recognizer produced this result, in plain words. Unknown models get a neutral name, never a claim. */
export function modelName(result) {
  if (!result.model) return null;
  if (/us-atc/i.test(result.model)) return 'US ATC model (fine-tuned)';
  if (/uwb.*lora/i.test(result.model)) return 'Fine-tuned for ATC (Czech UWB)';
  // The registry's untuned checkpoints: stock Whisper names with no adapter or fine-tune marker.
  if (/(^|\/)whisper-[\w.-]+$/i.test(result.model) && !/lora|atc|fine-?tun/i.test(result.model)) return 'Untuned Whisper';
  return 'Speech model';
}
