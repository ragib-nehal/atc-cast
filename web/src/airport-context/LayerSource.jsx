import React from 'react';

import { formatUtc } from './client.js';

/**
 * The chips that set one layer apart from the rest of the panel: an older or last-good copy,
 * or an illustrative sample. Whether the panel is live or saved is said once, in its heading.
 */
export function LayerTags({ layer, origin }) {
  const live = origin === 'live';
  const stale = layer.state === 'stale';
  if (!stale && !layer.is_illustrative) return null;
  return (
    <p className="context-tags">
      {stale && <span className="context-tag is-stale">{live ? 'Last good update' : 'Older saved snapshot'}</span>}
      {layer.is_illustrative && <span className="context-tag is-sample">Illustrative sample</span>}
    </p>
  );
}

/**
 * Where a layer came from and when, under every layer: the source and its fetch time stay in
 * view; the data time, coverage and rejected items open from "About this source".
 */
export function LayerSource({ layer, origin }) {
  const live = origin === 'live';
  const rejected = layer.rejected_count;
  return (
    <div className="context-source">
      {live && layer.state === 'stale' && <p>Last refresh failed; showing the last good update.</p>}
      <p>
        <a href={layer.source_url}>{layer.source}</a>
        {layer.retrieved_at && <>. {live ? 'Updated' : 'Saved'} <span className="context-when">{formatUtc(layer.retrieved_at)}</span></>}.
      </p>
      <details className="context-about">
        <summary>About this source</summary>
        {layer.data_as_of && <p>Data as of {formatUtc(layer.data_as_of)}.</p>}
        <p>{layer.coverage}</p>
        {rejected > 0 && (
          <p>
            {rejected} {rejected === 1 ? 'item' : 'items'} in this source failed checks and{' '}
            {rejected === 1 ? 'is' : 'are'} left out.
          </p>
        )}
      </details>
    </div>
  );
}
