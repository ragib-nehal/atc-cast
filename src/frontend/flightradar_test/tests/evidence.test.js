import assert from 'node:assert/strict';
import test from 'node:test';

import { explanationParts, instructionValueParts, transcriptPieces } from '../src/recordings/evidence.js';

const result = {
  status: 'explained',
  transcript_raw: '✈️🛫 CSA 827 descend flight level 180.',
  explanation: 'The controller tells CSA 827 to descend to flight level 180.',
  callsign: { raw: 'CSA 827', span: [4, 11] },
  commands: [{ span: [12, 36], value: 180, value_span: [33, 36] }],
};

test('transcript evidence uses backend code-point offsets and preserves every raw character', () => {
  for (const [kind, expected] of [['callsign', 'CSA 827'], ['instruction', 'descend flight level 180'], ['value', '180']]) {
    const pieces = transcriptPieces(result, kind);
    assert.equal(pieces.map(({ text }) => text).join(''), result.transcript_raw);
    assert.equal(pieces.filter(({ highlighted }) => highlighted).map(({ text }) => text).join(''), expected);
  }
});

test('the value control keeps the backend wording, commas, and leading zeroes', () => {
  assert.deepEqual(instructionValueParts('turn left to heading 090°', { value: 90 }), ['turn left to heading ', '090°', '']);
  assert.deepEqual(instructionValueParts('descend to 12,000 feet', { value: 12000 }), ['descend to ', '12,000', ' feet']);
  assert.equal(instructionValueParts('descend to 12,000 feet', { value: 1200 }), null);
  assert.equal(instructionValueParts('turn from 090° to 100°', { value: 90 }), null);
});

test('only explained results expose verified evidence and original explanation wording', () => {
  assert.equal(explanationParts(result).join(''), result.explanation);
  assert.equal(explanationParts({ ...result, callsign: { raw: 'CSA 828' } }), null);
  for (const status of ['uncertain', 'unsupported']) {
    const withheld = { ...result, status };
    assert.equal(explanationParts(withheld), null);
    assert.equal(transcriptPieces(withheld, 'callsign').some(({ highlighted }) => highlighted), false);
  }
});

test('spoken-form callsigns match the written form in the sentence and the raw span in the transcript', () => {
  const spoken = {
    status: 'explained',
    transcript_raw: 'csa two nine six praha radar radar contact climb to flight level three three zero',
    explanation: 'The controller confirms radar contact and tells CSA 296 to climb to flight level 330.',
    callsign: { raw: 'csa two nine six', written: 'CSA 296', span: [0, 16] },
    commands: [{ span: [43, 81], value: 330, value_span: [66, 81] }],
  };
  assert.equal(explanationParts(spoken).join(''), spoken.explanation);
  assert.equal(explanationParts(spoken)[1], 'CSA 296');
  const highlighted = transcriptPieces(spoken, 'callsign').filter(({ highlighted }) => highlighted);
  assert.equal(highlighted.map(({ text }) => text).join(''), 'csa two nine six');
});
