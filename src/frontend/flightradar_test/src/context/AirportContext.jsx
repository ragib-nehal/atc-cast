import React from 'react';

import {
  advisoriesFor, emptyAdvisoryText, emptyWeatherText, formatUtc, weatherFor,
} from './client.js';
import { EVENT_DEFINITIONS, eventLabel } from './definitions.js';
import { LayerSource } from './LayerSource.jsx';

const WEATHER_LABELS = {
  METAR: 'Observation (METAR)',
  TAF: 'Forecast (TAF)',
  PIREP: 'Pilot report (PIREP)',
  SIGMET: 'Advisory (SIGMET)',
};

function AdvisoryCard({ advisory }) {
  const label = eventLabel(advisory.event_type);
  return (
    <article className="context-card" aria-label={label}>
      <h4>{label}</h4>
      {advisory.scope && <p className="context-scope">{advisory.scope}</p>}
      <p>{advisory.reason ? `Reason given in the FAA notice: ${advisory.reason}` : 'The FAA notice gives no reason.'}</p>
      <p className="context-time">
        {advisory.starts_at ? `Started ${formatUtc(advisory.starts_at)}` : 'Start time not published'}.{' '}
        {advisory.ends_at ? `Ends ${formatUtc(advisory.ends_at)}` : 'End time not published'}.
      </p>
      <p className="context-caveat">This notice covers the scope above. It doesn’t tell you how any one flight is affected.</p>
      <a href={advisory.advisory_url}>Read the FAA notice</a>
    </article>
  );
}

function WeatherCard({ report }) {
  const label = `${WEATHER_LABELS[report.kind]}, ${report.station_or_area}`;
  const times = [
    report.observed_at && `Observed ${formatUtc(report.observed_at)}`,
    report.issued_at && `Issued ${formatUtc(report.issued_at)}`,
    report.valid_from && (report.valid_until
      ? `Valid ${formatUtc(report.valid_from)} to ${formatUtc(report.valid_until)}`
      : `Valid from ${formatUtc(report.valid_from)}`),
  ].filter(Boolean);
  return (
    <article className="context-card" aria-label={label}>
      <h4>{label}</h4>
      <p className="context-report">{report.summary}</p>
      <p className="context-time">{times.join('. ')}.</p>
      <a href={report.report_url}>Open the source report</a>
    </article>
  );
}

function LayerSection({ title, layer, origin, noun, items, emptyText, render }) {
  const kind = origin === 'live' ? 'Live' : 'Saved';
  let body;
  if (layer.state === 'invalid') {
    body = <p className="context-missing">{kind} {noun} couldn’t be read ({layer.message}). The rest of this panel still works.</p>;
  } else if (layer.state === 'unavailable') {
    body = (
      <>
        <p className="context-missing">
          {origin === 'live' ? `Live ${noun} aren’t available right now.` : `Saved ${noun} aren’t available.`}{' '}
          That says nothing about current conditions.
        </p>
        <LayerSource layer={layer} origin={origin} />
      </>
    );
  } else {
    body = (
      <>
        {items.length ? items.map(render) : <p className="context-empty">{emptyText}</p>}
        <LayerSource layer={layer} origin={origin} />
      </>
    );
  }
  return (
    <section className="context-layer" aria-label={title}>
      <h4 className="context-layer-title">{title}</h4>
      {body}
    </section>
  );
}

function Definitions({ entries }) {
  if (!entries.length) return null;
  return (
    <aside className="context-definitions" aria-label="Definitions">
      <p className="context-caveat">General definitions, not facts about this airport.</p>
      <dl>
        {entries.map((entry) => (
          <div key={entry.term}>
            <dt>{entry.term}</dt>
            <dd>{entry.text} <a href={entry.sourceUrl}>{entry.sourceLabel}</a></dd>
          </div>
        ))}
      </dl>
    </aside>
  );
}

/**
 * FAA notices and weather for one towered airport.
 * place: { airportId, faaCode, icao }. Every layer says where it came from and when.
 */
export function AirportContext({ place, context, onRetry }) {
  let body;
  if (context.state === 'loading') {
    body = <p className="context-empty" role="status">Loading notices and weather…</p>;
  } else if (context.state === 'failed') {
    body = (
      <div className="context-missing">
        <p>Notices and weather couldn’t load ({context.message}). The rest of this panel still works.</p>
        {onRetry && <button type="button" className="context-retry" onClick={onRetry}>Try again</button>}
      </div>
    );
  } else {
    const { advisories, weather, origin } = context.data;
    const notices = advisoriesFor(advisories, place);
    const reports = weatherFor(weather, place);
    const definitions = [...new Set(notices.map((a) => a.event_type))]
      .map((type) => EVENT_DEFINITIONS[type]).filter(Boolean);
    body = (
      <>
        {context.data.liveError && (
          <p className="context-missing">Live data isn’t reachable ({context.data.liveError}). Showing the saved snapshot.</p>
        )}
        <LayerSection
          title="FAA notices" layer={advisories} origin={origin} noun="FAA notices" items={notices}
          emptyText={emptyAdvisoryText(origin)}
          render={(item) => <AdvisoryCard key={item.event_id} advisory={item} />}
        />
        <LayerSection
          title="Weather reports" layer={weather} origin={origin} noun="weather reports" items={reports}
          emptyText={emptyWeatherText(origin, weather.coverage ?? '')}
          render={(item) => <WeatherCard key={item.report_id} report={item} />}
        />
        <Definitions entries={definitions} />
      </>
    );
  }
  const live = context.state === 'ready' && context.data.origin === 'live';
  return (
    <section className="airport-context" aria-labelledby="airport-context-title">
      <h3 id="airport-context-title">{live ? 'Notices and weather' : 'Saved notices and weather'}</h3>
      {body}
    </section>
  );
}
