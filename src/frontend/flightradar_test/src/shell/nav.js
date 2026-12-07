// The app's views and how the hash picks one. Pure, for node --test.

export const VIEWS = [
  { id: 'home', label: 'Home', icon: 'home' },
  { id: 'recordings', label: 'Recordings', icon: 'wave' },
  { id: 'live', label: 'Live', icon: 'radio' },
  { id: 'towers', label: 'U.S. towers', icon: 'tower' },
];
export const DEFAULT_VIEW = 'home';

/** '#live' → 'live'; anything unknown → the landing page. */
export function viewFromHash(hash) {
  const id = String(hash ?? '').replace(/^#/, '');
  return VIEWS.some((view) => view.id === id) ? id : DEFAULT_VIEW;
}

/** The landing page is full-bleed; every other view sits in the sidebar shell. */
export const usesShell = (view) => view !== 'home';
