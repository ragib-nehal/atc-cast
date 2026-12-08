/** Which recognizer produced this result, in plain words. */
export function modelName(result) {
  if (!result.model) return null;
  if (/us-atc/i.test(result.model)) return 'US ATC model (fine-tuned)';
  if (/uwb.*lora/i.test(result.model)) return 'Fine-tuned for ATC (Czech UWB)';
  return 'Untuned Whisper';
}
