// The app's views and how the hash picks one. Pure, for node --test.

export const VIEWS = [
  { id: 'home', label: 'Home', icon: 'home' },
  { id: 'recordings', label: 'Recordings', icon: 'wave' },
  { id: 'live', label: 'Live', icon: 'radio' },
  { id: 'towers', label: 'U.S. towers', icon: 'tower' },
];
export const DEFAULT_VIEW = 'home';

/** '#live' → 'live'; anything unknown → the landing page. A '?…' after the view is ignored here. */
export function viewFromHash(hash) {
  const id = String(hash ?? '').replace(/^#/, '').split('?')[0];
  return VIEWS.some((view) => view.id === id) ? id : DEFAULT_VIEW;
}

/** '#live?tower=kden' → 'KDEN': the tower U.S. towers asked Live to tune to. Anything else → null. */
export function towerFromHash(hash) {
  const query = String(hash ?? '').split('?')[1];
  const code = new URLSearchParams(query || '').get('tower')?.trim().toUpperCase();
  return code && /^[A-Z0-9]{3,4}$/.test(code) ? code : null;
}

/** The landing page is full-bleed; every other view sits in the sidebar shell. */
export const usesShell = (view) => view !== 'home';
