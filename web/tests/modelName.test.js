import assert from 'node:assert/strict';
import test from 'node:test';

import { modelName } from '../src/recordings/modelName.js';

test('each recognizer gets its own plain name', () => {
  assert.equal(modelName({ model: 'whisper-large-v3-turbo-us-atc-v3-mlx-fp16' }), 'US ATC model (fine-tuned)');
  assert.equal(modelName({ model: 'whisper-large-v3-turbo-uwb-v0.1-lora-mlx-q4' }), 'Fine-tuned for ATC (Czech UWB)');
  assert.equal(modelName({ model: 'mlx-community/whisper-large-v3-turbo-4bit' }), 'Untuned Whisper');
  assert.equal(modelName({}), null);
});

test('a model the app does not know is not called untuned', () => {
  assert.equal(modelName({ model: 'someone-else/whisper-large-v3-atc-lora' }), 'Speech model');
  assert.equal(modelName({ model: 'parakeet-tdt-0.6b' }), 'Speech model');
  assert.equal(modelName({ model: 'mlx-community/whisper-tiny.en-mlx' }), 'Untuned Whisper');
});
