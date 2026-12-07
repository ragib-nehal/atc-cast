import React from 'react';

// Small line icons for the sidebar, drawn on a 20-unit grid in currentColor.
const PATHS = {
  home: <><path d="M3.5 9.2 10 4l6.5 5.2" /><path d="M5.5 8v7.5h9V8" /><path d="M8.5 15.5v-4h3v4" /></>,
  wave: <><path d="M3 10h1.5M6 7v6M9 4.5v11M12 7.5v5M15 6v8M17 10h0" /></>,
  radio: <><circle cx="10" cy="10" r="1.6" /><path d="M6.6 13.4a4.8 4.8 0 0 1 0-6.8M13.4 6.6a4.8 4.8 0 0 1 0 6.8" /><path d="M4.2 15.8a8.2 8.2 0 0 1 0-11.6M15.8 4.2a8.2 8.2 0 0 1 0 11.6" /></>,
  tower: <><path d="M9.2 3h1.6v2" /><path d="M5 5h10l-2.4 4.5H7.4L5 5Z" /><path d="M8 9.5 7 16h6l-1-6.5" /><path d="M5.5 16h9" /></>,
  menu: <><path d="M3.5 6h13M3.5 10h13M3.5 14h13" /></>,
  close: <><path d="m5 5 10 10M15 5 5 15" /></>,
};

export function Icon({ name, size = 20 }) {
  return (
    <svg className="icon" width={size} height={size} viewBox="0 0 20 20" fill="none" stroke="currentColor"
      strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
      {PATHS[name]}
    </svg>
  );
}
