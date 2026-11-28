import L from 'leaflet';
import { feature } from 'topojson-client';
import world from 'world-atlas/countries-110m.json';
import usa from 'us-atlas/states-10m.json';

const countries = feature(world, world.objects.countries);
const states = feature(usa, usa.objects.states);

export function addBaseMap(map) {
  L.geoJSON(countries, {
    interactive: false,
    filter: (country) => country.id !== '010',
    style: { color: '#344650', weight: 1, fillColor: '#25373d', fillOpacity: 1 },
  }).addTo(map);

  // Translate western Aleutian polygons past the antimeridian for the Alaska view.
  const stateBoundaries = {
    ...states,
    features: states.features.map((state) => {
      if (state.properties.name !== 'Alaska') return state;
      return {
        ...state,
        geometry: {
          ...state.geometry,
          coordinates: state.geometry.coordinates.map((polygon) =>
            polygon.map((ring) => ring.map(([lon, lat]) => [lon > 0 ? lon - 360 : lon, lat])),
          ),
        },
      };
    }),
  };

  L.geoJSON(stateBoundaries, {
    interactive: false,
    style: { color: '#4a6168', weight: 0.8, fillColor: '#30464c', fillOpacity: 1 },
  }).addTo(map);

  for (let longitude = -180; longitude <= 180; longitude += 10) {
    L.polyline([[-75, longitude], [80, longitude]], gridStyle).addTo(map);
  }
  for (let latitude = -70; latitude <= 80; latitude += 10) {
    L.polyline([[latitude, -190], [latitude, 180]], gridStyle).addTo(map);
  }
}

const gridStyle = { color: '#819da3', opacity: 0.19, weight: 1, dashArray: '2 6', interactive: false };
