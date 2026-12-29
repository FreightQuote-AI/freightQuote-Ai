import { describe, expect, it } from 'vitest';
import { getMapStops, validCoordinates, verifiedSailingGeometry, verifiedStop, unwrapTrack, alignLongitude } from '../src/components/route_agent/routeMapData';
import type { RouteCandidate } from '../src/types';

const route = {
  route_id: 'TEST', origin: 'Chennai', destination: 'Mumbai', distance_nm: 100, transit_days: 2,
  transshipments: 1, route_type: 'Transshipment', base_freight_usd: 100, cost_score: 0, speed_score: 0,
  balanced_score: 0, score: 0, rank: 1, diff_cheapest_usd: 0, diff_fastest_days: 0,
  pct_cheapest_diff: 0, pct_fastest_diff: 0, is_cheapest: false, is_fastest: false, is_balanced: false,
  estimated_total_usd: 100, origin_coords: [10, 80], destination_coords: [18, 72],
  origin_coordinate_source: 'test fixture', destination_coordinate_source: 'test fixture',
} satisfies RouteCandidate;

describe('route map data', () => {
  it('unwraps date-line crossings for map display', () => {
    expect(unwrapTrack([[10, 170], [11, -179], [12, -150]])).toEqual([[10, 170], [11, 181], [12, 210]]);
    expect(alignLongitude(-150, 210)).toBe(210);
  });
  it('shows sourced endpoints and rejects invalid coordinates', () => {
    expect(getMapStops(route).filter(verifiedStop).map(s => s.port_role)).toEqual(['ORIGIN', 'DESTINATION']);
    expect(validCoordinates(91, 20)).toBe(false);
    expect(validCoordinates(10, NaN)).toBe(false);
  });

  it('keeps ordered intermediate and transfer calls without drawing a sailing line', () => {
    const calls: RouteCandidate = { ...route, stops: [
      { sequence_order: 3, port_name: 'Port B', port_role: 'TRANSSHIPMENT', latitude: 14, longitude: 74, is_verified: true, source: 'test fixture', details: { transfer_reference: 'test record' } },
      { sequence_order: 2, port_name: 'Port A', port_role: 'INTERMEDIATE_PORT', latitude: 12, longitude: 75, is_verified: true, source: 'test fixture' },
    ] };
    expect(getMapStops(calls).filter(verifiedStop).map(s => s.port_role)).toEqual(['ORIGIN', 'INTERMEDIATE_PORT', 'TRANSSHIPMENT', 'DESTINATION']);
    expect(verifiedSailingGeometry(calls)).toBeNull();
  });

  it('accepts only explicitly sourced sailing geometry with matching endpoints', () => {
    const geometry: RouteCandidate = { ...route, geometry_status: 'VERIFIED_SAILING_GEOMETRY',
      geometry_source: 'test fixture', sailing_geometry: [[10, 80], [12, 76], [18, 72]] };
    expect(verifiedSailingGeometry(geometry)).toEqual(geometry.sailing_geometry);
    expect(verifiedSailingGeometry({ ...geometry, geometry_source: null })).toBeNull();
    expect(verifiedSailingGeometry({ ...geometry, sailing_geometry: [[10, 80], [91, 72]] })).toBeNull();
  });

  it('does not infer verification from legacy coordinate arrays', () => {
    expect(getMapStops({ ...route, origin_coordinate_source: null, destination_coordinate_source: null }).filter(verifiedStop)).toEqual([]);
  });
});
