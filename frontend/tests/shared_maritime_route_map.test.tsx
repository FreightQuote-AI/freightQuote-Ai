import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { SharedMaritimeRouteMap } from '../src/components/route_agent/SharedMaritimeRouteMap';
import type { RouteCandidate } from '../src/types';

vi.mock('../src/components/route_agent/MaritimeMap', () => ({
  MaritimeMap: ({ originPort, destinationPort }: { originPort: string; destinationPort: string }) =>
    <div data-testid="shared-leaflet-map">{originPort} to {destinationPort}</div>,
}));

const snapshot = {
  route_id: 'R001', origin: 'Chennai', destination: 'Rotterdam', distance_nm: 8650, transit_days: 24,
  transshipments: 1, route_type: 'Transshipment', origin_coords: [13.1, 80.3], destination_coords: [51.9, 4.483333],
  origin_coordinate_source: 'NGA WPI 25 #49450', destination_coordinate_source: 'NGA WPI 25 #31140',
  geometry_status: 'ESTIMATED_MARITIME_ROUTE', geography_resolved_for_display: true,
  base_freight_usd: 123456, expected_profit_usd: 999999, target_margin_percent: 45,
} as RouteCandidate;

describe('shared quotation map', () => {
  it.each([
    ['R001', 'Rotterdam', 8650, 24, 1], ['R002', 'Rotterdam', 9100, 27, 2], ['R108', 'Singapore', 1617, 4.6, 0],
  ] as const)('shows the same route summary and map in detail views for %s', async (id, destination, distance, days, transfers) => {
    render(<SharedMaritimeRouteMap initiallyOpen snapshot={{ ...snapshot, route_id: id, destination,
      distance_nm: distance, transit_days: days, transshipments: transfers }} />);
    expect(screen.getByText(id)).toBeInTheDocument();
    expect(screen.getByText(new RegExp(`${distance.toLocaleString()} NM · ${days} days`))).toBeInTheDocument();
    expect(await screen.findByTestId('shared-leaflet-map')).toHaveTextContent(`Chennai to ${destination}`);
    expect(screen.queryByText(/123456|999999|45%/)).not.toBeInTheDocument();
    if (transfers) expect(screen.getByText('Transfer port details unavailable')).toBeInTheDocument();
    else expect(screen.queryByText('Transfer port details unavailable')).not.toBeInTheDocument();
  });

  it('opens historical maps on demand and handles unavailable, loading and error states', async () => {
    const { rerender } = render(<SharedMaritimeRouteMap snapshot={snapshot} />);
    expect(screen.getByText(/resolved for display/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Open saved route map' }));
    expect(await screen.findByTestId('shared-leaflet-map')).toBeInTheDocument();
    rerender(<SharedMaritimeRouteMap loading />);
    expect(screen.getByRole('status')).toHaveTextContent('Loading');
    rerender(<SharedMaritimeRouteMap error="Map could not be loaded" />);
    expect(screen.getByRole('alert')).toHaveTextContent('Map could not be loaded');
    rerender(<SharedMaritimeRouteMap snapshot={null} />);
    expect(screen.getByText(/no saved route geometry/)).toBeInTheDocument();
  });
});
