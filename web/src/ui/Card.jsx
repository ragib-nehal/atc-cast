import React from 'react';

/**
 * A white card with an optional small header (title on the left, an action on the right).
 * `flush` drops the body padding, for maps and lists that run to the card's edges.
 */
export function Card({ title, titleId, action, flush = false, className = '', as: Tag = 'section', children, ...rest }) {
  return (
    <Tag className={`card${flush ? ' flush' : ''}${className ? ` ${className}` : ''}`}
      aria-labelledby={title && titleId ? titleId : undefined} {...rest}>
      {(title || action) && (
        <div className="card-head">
          {title && <h2 className="card-title" id={titleId}>{title}</h2>}
          {action && <div className="card-action">{action}</div>}
        </div>
      )}
      {children}
    </Tag>
  );
}

/** A small figure: a label, one value (a number in tabular figures, or a word), and a note. */
export function Metric({ label, value, figure = true, tone, note, children }) {
  return (
    <div className="card metric">
      <h2 className="metric-label">{label}</h2>
      <p className={`metric-value${figure ? ' figure' : ''}${tone ? ` ${tone}` : ''}`}>{value}</p>
      {note && <p className="metric-note">{note}</p>}
      {children}
    </div>
  );
}
