import React, { useEffect, useRef, useState } from 'react';

import { Icon } from './Icon.jsx';
import { VIEWS } from './nav.js';

function NavLinks({ view, onNavigate, transitionable = false }) {
  return (
    <ul className="side-nav">
      {VIEWS.map((item) => (
        <li key={item.id}>
          <a
            href={`#${item.id}`}
            aria-current={view === item.id ? 'page' : undefined}
            onClick={onNavigate}
            style={transitionable ? { viewTransitionName: `nav-link-${item.id}` } : undefined}
          >
            <Icon name={item.icon} />
            <span>{item.label}</span>
          </a>
        </li>
      ))}
    </ul>
  );
}

/**
 * Navigation for the app views. A fixed navy sidebar on wide screens; on narrow ones a top
 * bar whose menu button opens the same links in a sheet (Escape or a link closes it).
 */
export function Sidebar({ view }) {
  const [open, setOpen] = useState(false);
  const toggle = useRef(null);
  const sheet = useRef(null);

  useEffect(() => { setOpen(false); }, [view]);
  useEffect(() => {
    if (!open) return undefined;
    sheet.current?.querySelector('a')?.focus();
    const close = (event) => {
      if (event.key === 'Escape') {
        setOpen(false);
        toggle.current?.focus();
      }
    };
    window.addEventListener('keydown', close);
    return () => window.removeEventListener('keydown', close);
  }, [open]);

  return (
    <>
      <aside className="sidebar" aria-label="ATCCast">
        <a className="side-brand" href="#home">ATCCast</a>
        <nav aria-label="Views"><NavLinks view={view} transitionable /></nav>
        <div className="side-foot">
          <p>For learning and research. Not for flying or controlling aircraft.</p>
        </div>
      </aside>

      <header className="mobile-bar">
        <a className="side-brand" href="#home">ATCCast</a>
        <button type="button" className="menu-button" ref={toggle} aria-expanded={open} aria-controls="mobile-sheet"
          onClick={() => setOpen((value) => !value)}>
          <Icon name={open ? 'close' : 'menu'} />
          <span className="sr-only">{open ? 'Close menu' : 'Menu'}</span>
        </button>
      </header>
      <div className={open ? 'mobile-sheet open' : 'mobile-sheet'} id="mobile-sheet" ref={sheet} inert={!open} aria-hidden={!open}>
        <nav aria-label="Views"><NavLinks view={view} onNavigate={() => setOpen(false)} /></nav>
        <p className="side-note">For learning and research. Not for flying or controlling aircraft.</p>
      </div>
    </>
  );
}
