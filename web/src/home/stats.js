// The landing page's stats band. Every figure comes from real data; a figure whose source
// did not answer is left out rather than shown as zero or guessed. Pure, for node --test.

/**
 * towers: the bundled FAA snapshot's tower list (always present).
 * clips: /api/clips, or null when the local recording service is not running.
 * feeds: /api/live/feeds, or null when it did not answer.
 */
export function landingStats({ towers, clips, feeds }) {
  const stats = [{ id: 'towers', value: towers.length, label: 'U.S. airports with an FAA control tower, on one map' }];
  if (Array.isArray(clips) && clips.length > 0) {
    stats.push({ id: 'clips', value: clips.length, label: clips.length === 1 ? 'approved recording to play and explain' : 'approved recordings to play and explain' });
  }
  const live = Array.isArray(feeds) ? feeds.filter((feed) => feed.kind === 'live') : [];
  if (live.length > 0) {
    // A feed captured from the device's audio follows whichever tower is chosen, so it has no fixed region.
    const one = live[0].capture === 'device' ? 'live channel, tuned to any U.S. tower' : `live channel: ${live[0].region || live[0].name}`;
    stats.push({ id: 'feeds', value: live.length, label: live.length === 1 ? one : 'live channels to listen to' });
  }
  return stats;
}
