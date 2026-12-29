import type { RouteCandidate, RouteStop } from '../../types';

export const validCoordinates = (latitude: unknown, longitude: unknown): boolean =>
  typeof latitude === 'number' && typeof longitude === 'number' &&
  Number.isFinite(latitude) && Number.isFinite(longitude) &&
  Math.abs(latitude) <= 90 && Math.abs(longitude) <= 180;

export const verifiedStop = (stop: RouteStop): boolean =>
  stop.is_verified && Boolean(stop.source?.trim()) && stop.source.trim() !== 'verified_port_catalog' &&
  (stop.port_role !== 'TRANSSHIPMENT' || (typeof stop.details?.transfer_reference === 'string' && Boolean(stop.details.transfer_reference.trim()))) &&
  validCoordinates(stop.latitude, stop.longitude);

export function getMapStops(candidate: RouteCandidate): RouteStop[] {
  const stops = [...(candidate.stops || [])].sort((a, b) => a.sequence_order - b.sequence_order);
  const endpoints = [
    { role: 'ORIGIN', name: candidate.origin, coords: candidate.origin_coords, source: candidate.origin_coordinate_source, sequence: 1 },
    { role: 'DESTINATION', name: candidate.destination, coords: candidate.destination_coords, source: candidate.destination_coordinate_source, sequence: Math.max(1, ...stops.map(s => s.sequence_order)) + 1 },
  ];
  for (const endpoint of endpoints) {
    const key = (name: string) => name.trim().toLowerCase().replace(/^port of /, '').replace(/ port$/, '');
    const index = stops.findIndex(s => s.port_role === endpoint.role && key(s.port_name) === key(endpoint.name));
    if ((index < 0 || !verifiedStop(stops[index])) && endpoint.source && endpoint.coords && validCoordinates(...endpoint.coords)) {
      const location: RouteStop = { sequence_order: index < 0 ? endpoint.sequence : stops[index].sequence_order,
        port_name: endpoint.name, port_role: endpoint.role, latitude: endpoint.coords[0], longitude: endpoint.coords[1],
        is_verified: true, source: endpoint.source };
      if (index < 0) stops.push(location);
      else stops[index] = { ...stops[index], ...location };
    }
  }
  return stops.filter(stop => stop.port_role === 'ORIGIN' || stop.port_role === 'DESTINATION' || verifiedStop(stop))
    .sort((a, b) => a.sequence_order - b.sequence_order);
}

export function verifiedSailingGeometry(candidate: RouteCandidate): [number, number][] | null {
  const points = candidate.sailing_geometry;
  const sourced = (source?: string | null) => Boolean(source?.trim() && source.trim() !== 'verified_port_catalog');
  if (candidate.geometry_status !== 'VERIFIED_SAILING_GEOMETRY' || !sourced(candidate.geometry_source) ||
    !sourced(candidate.origin_coordinate_source) || !sourced(candidate.destination_coordinate_source) ||
    !candidate.origin_coords || !candidate.destination_coords || !points || points.length < 2 ||
    !points.every(point => point.length === 2 && validCoordinates(...point))) return null;
  const same = (a: [number, number], b: [number, number]) => a[0] === b[0] && a[1] === b[1];
  return same(points[0], candidate.origin_coords) && same(points[points.length - 1], candidate.destination_coords) ? points : null;
}

export function estimatedSailingGeometry(candidate: RouteCandidate): [number, number][] | null {
  const points = candidate.estimated_geometry;
  if (candidate.geometry_status !== 'ESTIMATED_MARITIME_ROUTE' || !candidate.estimated_geometry_source?.trim() ||
    !candidate.origin_coordinate_source?.trim() || !candidate.destination_coordinate_source?.trim() ||
    !candidate.origin_coords || !candidate.destination_coords || !points || points.length < 2 ||
    !points.every(point => point.length === 2 && validCoordinates(...point))) return null;
  return points;
}

export function schematicConnection(candidate: RouteCandidate): [number, number][] | null {
  if (candidate.geometry_status !== 'SCHEMATIC_CONNECTION' || !candidate.origin_coordinate_source?.trim() ||
    !candidate.destination_coordinate_source?.trim() || !candidate.origin_coords || !candidate.destination_coords ||
    !validCoordinates(...candidate.origin_coords) || !validCoordinates(...candidate.destination_coords)) return null;
  return [candidate.origin_coords, candidate.destination_coords];
}

export const transferLabel = (count: number): string =>
  count === 0 ? 'Direct Route' : `${count} Transshipment${count === 1 ? '' : 's'}`;

// Leaflet draws across the world at the date line unless longitudes are unwrapped.
export function unwrapTrack(points: [number, number][]): [number, number][] {
  const result: [number, number][] = [];
  for (const [lat, lon] of points) {
    const previous = result[result.length - 1]?.[1] ?? lon;
    result.push([lat, lon + 360 * Math.round((previous - lon) / 360)]);
  }
  return result;
}

export const alignLongitude = (longitude: number, anchor: number): number =>
  longitude + 360 * Math.round((anchor - longitude) / 360);
