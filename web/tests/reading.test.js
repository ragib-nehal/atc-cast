import assert from 'node:assert/strict';
import test from 'node:test';

import { clauseText, stripLabel } from '../src/recordings/reading.js';

test('a clause whose meaning only repeats its label shows the words heard instead', () => {
  assert.deepEqual(clauseText({ kind: 'greeting', line: 'Greeting', words: 'good morning' }, 'Greeting'),
    { text: 'good morning', heard: true });
  assert.deepEqual(clauseText({ kind: 'greeting', line: 'greeting', words: 'servus' }, 'Greeting'),
    { text: 'servus', heard: true });
});

test('a clause with its own meaning keeps it', () => {
  assert.deepEqual(clauseText({ kind: 'altitude', line: 'Descend to flight level 120', words: 'descend level one two zero' }, 'Altitude'),
    { text: 'Descend to flight level 120', heard: false });
});

test('a repeated label with no words keeps the label', () => {
  assert.deepEqual(clauseText({ kind: 'greeting', line: 'Greeting' }, 'Greeting'), { text: 'Greeting', heard: false });
});

test('a strip names its clip, and its result once there is one', () => {
  const clip = { duration_s: 6.84 };
  assert.equal(stripLabel(2, 'Czech airspace', clip, undefined), 'Recording 2, Czech airspace, 6.8 s');
  assert.equal(stripLabel(2, 'Czech airspace', clip, { status: 'uncertain' }), 'Recording 2, Czech airspace, 6.8 s, uncertain');
  assert.equal(stripLabel(1, 'Czech airspace', clip, { status: 'bogus' }), 'Recording 1, Czech airspace, 6.8 s');
});
