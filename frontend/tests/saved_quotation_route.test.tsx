import React from 'react';
import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { SavedQuotationRoute } from '../src/components/route_agent/SavedQuotationRoute';
import type { RouteCandidate } from '../src/types';

const baseSnapshot = {
  route_id: 'R-SAVED', origin: 'Port A', destination: 'Port B', distance_nm: 1234, transit_days: 8,
  transshipments: 1, route_type: 'Transshipment', base_freight_usd: 900, cost_score: 0, speed_score: 0,
  balanced_score: 0, score: 0, rank: 1, diff_cheapest_usd: 0, diff_fastest_days: 0,
  pct_cheapest_diff: 0, pct_fastest_diff: 0, is_cheapest: false, is_fastest: false,
  is_balanced: true, estimated_total_usd: 900,
} satisfies RouteCandidate;

describe('saved quotation route display', () => {
  it('shows saved totals without presenting an unverified hub as a transfer', () => {
    const snapshot = { ...baseSnapshot, stops: [
      { sequence_order: 1, port_name: 'Port A', port_role: 'ORIGIN', latitude: null, longitude: null, is_verified: false, source: 'saved' },
      { sequence_order: 2, port_name: 'Saved Hub', port_role: 'TRANSSHIPMENT', latitude: null, longitude: null, is_verified: false, source: 'saved' },
      { sequence_order: 3, port_name: 'Port B', port_role: 'DESTINATION', latitude: null, longitude: null, is_verified: false, source: 'saved' },
    ] } satisfies RouteCandidate;
    render(<SavedQuotationRoute snapshot={snapshot} />);
    expect(screen.getByText('Port A → Port B')).toBeInTheDocument();
    expect(screen.getByText(/1,234 NM · 8 days · 1 Transshipment/)).toBeInTheDocument();
    expect(screen.queryByText(/Saved Hub/)).not.toBeInTheDocument();
    expect(screen.getByText('Transfer port details unavailable')).toBeInTheDocument();
    expect(screen.getByText(/Verified coordinates are missing/)).toBeInTheDocument();
  });

  it('does not invent a route for historical quotations without snapshots', () => {
    render(<SavedQuotationRoute snapshot={null} />);
    expect(screen.getByText(/no saved route geometry/i)).toBeInTheDocument();
  });
});
