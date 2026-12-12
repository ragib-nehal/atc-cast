// The hosted site's Worker (web/wrangler.jsonc). It runs only for /api/*; every other path is
// the static site. An entry module may export only handlers, so the logic is in context.js.

import { handle } from './context.js';

export default {
  async fetch(request) {
    return handle(request, { cache: caches.default });
  },
};
