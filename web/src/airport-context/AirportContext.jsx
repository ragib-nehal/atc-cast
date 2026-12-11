import React, { useState } from 'react';

import {
  advisoriesFor, aircraftFor, emptyAdvisoryText, emptyWeatherText, formatUtc, weatherFor,
} from './client.js';
import { EVENT_DEFINITIONS, eventLabel } from './definitions.js';
import { Icon } from '../shell/Icon.jsx';
import { LayerSource, LayerTags } from './LayerSource.jsx';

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

const aircraftName = (aircraft) => aircraft.callsign ?? `Transponder ${aircraft.aircraft_id}`;

function AircraftRow({ aircraft }) {
  const facts = [
    aircraft.altitude_ft === null ? 'Altitude not reported' : `${aircraft.altitude_ft.toLocaleString('en-US')} ft`,
    aircraft.ground_speed_kt === null ? null : `${Math.round(aircraft.ground_speed_kt)} knots`,
  ].filter(Boolean);
  return (
    <li>
      <span className="context-aircraft-name">{aircraftName(aircraft)}</span>
      <span className="context-aircraft-distance">{aircraft.distance_nm.toFixed(1)} NM</span>
      <span className="context-aircraft-facts">{facts.join(', ')}</span>
    </li>
  );
}

const AIRCRAFT_SHOWN = 12;

/** Aircraft near this tower, nearest first; the first twelve, with the rest a press away. */
function AircraftSection({ layer, origin, aircraft }) {
  const [all, setAll] = useState(false);
  const shown = all ? aircraft : aircraft.slice(0, AIRCRAFT_SHOWN);
  const hidden = aircraft.length - shown.length;
  return (
    <LayerSection
      title="Aircraft nearby" icon="plane" layer={layer} origin={origin} noun="aircraft positions" items={shown} list
      caption="Nearest first, with each aircraft’s distance from this airport."
      emptyText={origin === 'live' ? 'The current list has no aircraft in this area.' : 'The saved list has no aircraft in this area.'}
      render={(item) => <AircraftRow key={item.aircraft_id} aircraft={item} />}
      note={(
        <>
          {hidden > 0 && (
            <p className="context-caveat">
              The nearest {shown.length} of {aircraft.length}.{' '}
              <button type="button" className="context-more" onClick={() => setAll(true)}>Show all {aircraft.length}</button>
            </p>
          )}
          <p className="context-caveat">
            Positions are not linked to any recording or transmission, and they are not for navigation.
            {layer.source === 'adsb.lol' && ' Aircraft data © adsb.lol contributors, ODbL 1.0.'}
          </p>
        </>
      )}
    />
  );
}

function LayerSection({ title, icon, layer, origin, noun, items, emptyText, render, list = false, caption = null, note = null }) {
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
        {!items.length && <p className="context-empty">{emptyText}</p>}
        {items.length > 0 && list && caption && <p className="context-caveat">{caption}</p>}
        {items.length > 0 && (list ? <ul className="context-list">{items.map(render)}</ul> : items.map(render))}
        {note}
        <LayerSource layer={layer} origin={origin} />
      </>
    );
  }
  return (
    <section className="context-layer" aria-label={title}>
      <div className="context-layer-head">
        <h4 className="context-layer-title"><Icon name={icon} size={18} />{title}</h4>
        {layer.state !== 'invalid' && <LayerTags layer={layer} origin={origin} />}
      </div>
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
    const aircraft = aircraftFor(context.data.aircraft, place);
    const definitions = [...new Set(notices.map((a) => a.event_type))]
      .map((type) => EVENT_DEFINITIONS[type]).filter(Boolean);
    body = (
      <>
        {context.data.liveError && (
          <p className="context-missing">Live data isn’t reachable ({context.data.liveError}). Showing the saved snapshot.</p>
        )}
        <LayerSection
          title="FAA notices" icon="notice" layer={advisories} origin={origin} noun="FAA notices" items={notices}
          emptyText={emptyAdvisoryText(origin)}
          render={(item) => <AdvisoryCard key={item.event_id} advisory={item} />}
        />
        <LayerSection
          title="Weather reports" icon="cloud" layer={weather} origin={origin} noun="weather reports" items={reports}
          emptyText={emptyWeatherText(origin, weather.coverage ?? '', weather.is_illustrative)}
          render={(item) => <WeatherCard key={item.report_id} report={item} />}
        />
        {aircraft && <AircraftSection layer={context.data.aircraft} origin={origin} aircraft={aircraft} />}
        <Definitions entries={definitions} />
      </>
    );
  }
  const ready = context.state === 'ready';
  const live = ready && context.data.origin === 'live';
  // Aircraft only where the source was asked about (around New York).
  const topic = aircraftFor(null, place) === null ? 'Notices and weather' : 'Notices, weather and aircraft';
  return (
    <section className="airport-context" aria-labelledby="airport-context-title">
      <div className="context-head">
        <h3 id="airport-context-title">{topic}</h3>
        {ready && <span className={`context-origin${live ? ' is-live' : ''}`}>{live ? 'Live' : 'Saved snapshot'}</span>}
      </div>
      {body}
    </section>
  );
}
