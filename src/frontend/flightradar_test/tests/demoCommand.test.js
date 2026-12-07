import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

import { DEMO_COMMAND, DEMO_PORT } from '../src/shell/demoCommand.js';

test('the offline instructions start the service on the port the Vite proxy uses', () => {
  const config = readFileSync(new URL('../vite.config.js', import.meta.url), 'utf8');
  const match = config.match(/ATC_RECORDING_PORT'?\)? \|\| (\d+)/);
  assert.ok(match, 'vite.config.js names a default recording port');
  assert.equal(DEMO_PORT, Number(match[1]));
  assert.match(DEMO_COMMAND, new RegExp(`--port ${DEMO_PORT}$`));
});
