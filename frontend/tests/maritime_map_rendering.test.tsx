import React from 'react';
import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { MaritimeMap } from '../src/components/route_agent/MaritimeMap';
import type { RouteCandidate } from '../src/types';

const leaflet = vi.hoisted(() => {
  const map = { fitBounds: vi.fn(), remove: vi.fn() };
  const group = { addTo: () => group, clearLayers: vi.fn() };
  const layer = () => ({ addTo: () => ({ bindTooltip: vi.fn(), on: vi.fn() }) });
  return {
    map: vi.fn(() => map), layerGroup: () => group,
    geoJSON: layer, control: { scale: layer }, divIcon: (options: unknown) => options,
    marker: vi.fn(layer), polyline: vi.fn(layer), latLngBounds: () => ({ extend: vi.fn() }),
  };
});
vi.mock('leaflet', () => ({ default: leaflet }));

const route = {
  route_id: 'TEST', origin: 'Chennai', destination: 'Mumbai', distance_nm: 100, transit_days: 2,
  transshipments: 1, route_type: 'Transshipment', base_freight_usd: 100,
  origin_coords: [10, 80], destination_coords: [18, 72],
  origin_coordinate_source: 'test fixture', destination_coordinate_source: 'test fixture',
  stops: [
    { sequence_order: 2, port_name: 'Test hub', port_role: 'TRANSSHIPMENT', latitude: 12, longitude: 75,
      is_verified: true, source: 'test fixture', details: { transfer_reference: 'test transfer' } },
  ],
} as RouteCandidate;

describe('maritime map rendering', () => {
  it('renders verified markers without connecting port calls', () => {
    render(<MaritimeMap originPort="Chennai" destinationPort="Mumbai" candidates={[route]} onSelectRoute={() => undefined} />);
    expect(leaflet.marker).toHaveBeenCalledTimes(3);
    expect(leaflet.polyline).not.toHaveBeenCalled();
    expect(screen.getByText(/No supported route geometry is available/)).toBeInTheDocument();
  });

  it('draws estimates as dashed lines and reports missing transfer details', () => {
    const estimated: RouteCandidate = { ...route, stops: [], geometry_status: 'ESTIMATED_MARITIME_ROUTE',
      estimated_geometry_source: 'test network', estimated_geometry: [[10, 80], [12, 75], [18, 72]] };
    render(<MaritimeMap originPort="Chennai" destinationPort="Mumbai" candidates={[estimated]} onSelectRoute={() => undefined} />);
    expect(leaflet.polyline).toHaveBeenCalledWith(estimated.estimated_geometry, expect.objectContaining({ dashArray: '8 9' }));
    expect(screen.getByText('Estimated Route')).toBeInTheDocument();
    expect(screen.getByText('Transfer port details unavailable')).toBeInTheDocument();
  });

  it('draws the sourced sailing track when supplied', () => {
    const tracked: RouteCandidate = { ...route, geometry_status: 'VERIFIED_SAILING_GEOMETRY',
      geometry_source: 'test fixture', sailing_geometry: [[10, 80], [12, 75], [18, 72]] };
    render(<MaritimeMap originPort="Chennai" destinationPort="Mumbai" candidates={[tracked]} onSelectRoute={() => undefined} />);
    expect(leaflet.polyline).toHaveBeenCalledTimes(1);
    expect(screen.getByText(/Sourced sailing track/)).toBeInTheDocument();
  });
});
