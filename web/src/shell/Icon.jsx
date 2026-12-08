import React from 'react';

// Small line icons for the sidebar and the tower panel, drawn on a 20-unit grid in currentColor.
const PATHS = {
  home: <><path d="M3.5 9.2 10 4l6.5 5.2" /><path d="M5.5 8v7.5h9V8" /><path d="M8.5 15.5v-4h3v4" /></>,
  wave: <><path d="M3 10h1.5M6 7v6M9 4.5v11M12 7.5v5M15 6v8M17 10h0" /></>,
  radio: <><circle cx="10" cy="10" r="1.6" /><path d="M6.6 13.4a4.8 4.8 0 0 1 0-6.8M13.4 6.6a4.8 4.8 0 0 1 0 6.8" /><path d="M4.2 15.8a8.2 8.2 0 0 1 0-11.6M15.8 4.2a8.2 8.2 0 0 1 0 11.6" /></>,
  tower: <><path d="M9.2 3h1.6v2" /><path d="M5 5h10l-2.4 4.5H7.4L5 5Z" /><path d="M8 9.5 7 16h6l-1-6.5" /><path d="M5.5 16h9" /></>,
  menu: <><path d="M3.5 6h13M3.5 10h13M3.5 14h13" /></>,
  // Transport controls are solid shapes on the same grid, so they read at button size.
  play: <path d="M6.5 4.4v11.2c0 .6.7 1 1.2.7l8.6-5.6a.8.8 0 0 0 0-1.4L7.7 3.7c-.5-.3-1.2.1-1.2.7Z" fill="currentColor" stroke="none" />,
  pause: <><rect x="5.5" y="4" width="3.2" height="12" rx="1" fill="currentColor" stroke="none" /><rect x="11.3" y="4" width="3.2" height="12" rx="1" fill="currentColor" stroke="none" /></>,
  stop: <rect x="5" y="5" width="10" height="10" rx="1.6" fill="currentColor" stroke="none" />,
  close: <><path d="m5 5 10 10M15 5 5 15" /></>,
  // Tower panel layers: an FAA notice, a weather report, aircraft nearby.
  notice: <><path d="M5.5 3.5h6l3 3v10h-9Z" /><path d="M11.5 3.5v3h3" /><path d="M8 10h4.5M8 13h4.5" /></>,
  cloud: <><path d="M6.2 15.5h7.6a3 3 0 0 0 .5-5.96A4.5 4.5 0 0 0 5.6 8.7a3.4 3.4 0 0 0 .6 6.8Z" /></>,
  plane: <><path d="M10 2.8c.8 0 1.2.9 1.2 2v3.4l5.3 3.2v1.6l-5.3-1.5v3l1.8 1.4v1.3L10 16.5l-3 .7v-1.3l1.8-1.4v-3l-5.3 1.5v-1.6l5.3-3.2V4.8c0-1.1.4-2 1.2-2Z" /></>,
};

export function Icon({ name, size = 20 }) {
  return (
    <svg className="icon" width={size} height={size} viewBox="0 0 20 20" fill="none" stroke="currentColor"
      strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
      {PATHS[name]}
    </svg>
  );
}
