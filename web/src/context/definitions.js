// General definitions shown beside saved context. Each quotes its source
// verbatim, so the wording stays the FAA's until lane C reviews a plain-English
// version (APP3/APP4 lane C item). Checked against the live glossary on Nov 27, 2026.

const PCG = 'https://www.faa.gov/air_traffic/publications/atpubs/pcg_html';

export const EVENT_DEFINITIONS = {
  ground_stop: {
    term: 'Ground stop',
    text: '“The GS is a process that requires aircraft that meet a specific criteria to remain on the ground. '
      + 'The criteria may be airport specific, airspace specific, or equipment specific.”',
    sourceLabel: 'FAA Pilot/Controller Glossary',
    sourceUrl: `${PCG}/glossary-g.html#GROUND_STOP_GS`,
  },
  ground_delay_program: {
    term: 'Ground delay program',
    text: '“A traffic management process administered by the ATCSCC, when aircraft are held on the ground. '
      + 'The purpose of the program is to support the TM mission and limit airborne holding.”',
    sourceLabel: 'FAA Pilot/Controller Glossary',
    sourceUrl: `${PCG}/glossary-g.html#GROUND_DELAY_PROGRAM_GDP`,
  },
}

export const EVENT_LABELS = {
  ground_stop: 'Ground stop',
  ground_delay_program: 'Ground delay program',
  airport_closure: 'Airport closure',
}

/** A readable label for an FAA event type the app has no wording for yet. */
export function eventLabel(eventType) {
  const known = EVENT_LABELS[eventType]
  if (known) return known
  const words = eventType.replace(/_/g, ' ')
  return words.charAt(0).toUpperCase() + words.slice(1)
}
