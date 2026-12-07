import React from 'react';

import { formatUtc } from './client.js';

/** Where a layer came from and when, shown under every context layer. */
export function LayerSource({ layer, origin }) {
  const live = origin === 'live';
  return (
    <div className="context-source">
      <p className="context-tags">
        <span className="context-tag">{live ? 'Live' : 'Saved snapshot'}</span>
        {layer.state === 'stale' && (
          <span className="context-tag is-stale">{live ? 'Last good update' : 'Older saved snapshot'}</span>
        )}
        {layer.is_illustrative && <span className="context-tag is-sample">Illustrative sample</span>}
      </p>
      {live && layer.state === 'stale' && <p>Last refresh failed; showing the last good update.</p>}
      <p>
        <a href={layer.source_url}>{layer.source}</a>
        {layer.retrieved_at && <>. {live ? 'Updated' : 'Saved'} {formatUtc(layer.retrieved_at)}</>}
        {layer.data_as_of && <>; data as of {formatUtc(layer.data_as_of)}</>}.
      </p>
      <p>{layer.coverage}</p>
      {layer.rejected_count > 0 && (
        <p>
          {layer.rejected_count} {layer.rejected_count === 1 ? 'item' : 'items'} in this source failed checks and{' '}
          {layer.rejected_count === 1 ? 'is' : 'are'} left out.
        </p>
      )}
    </div>
  );
}
