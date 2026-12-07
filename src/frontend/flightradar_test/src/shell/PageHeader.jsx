import React from 'react';

/** Each app view opens with a serif title, one plain line under it, and its main controls. */
export function PageHeader({ title, subtitle, id, children }) {
  return (
    <header className="page-header">
      <div className="page-heading">
        <h1 id={id} className="page-title">{title}</h1>
        {subtitle && <p className="page-subtitle">{subtitle}</p>}
      </div>
      {children && <div className="page-actions">{children}</div>}
    </header>
  );
}
