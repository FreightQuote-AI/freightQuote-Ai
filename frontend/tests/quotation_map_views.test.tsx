import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { QuotationDetailPage } from '../src/pages/customer/QuotationDetailPage';
import { MyQuotationsPage } from '../src/pages/customer/MyQuotationsPage';
import { AdminQuotationsPage } from '../src/pages/admin/AdminQuotationsPage';

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock('../src/services/api', () => ({ default: api }));
vi.mock('../src/components/route_agent/MaritimeMap', () => ({
  MaritimeMap: ({ originPort, destinationPort }: { originPort: string; destinationPort: string }) =>
    <div data-testid="quotation-map">{originPort} → {destinationPort}</div>,
}));

function quote(id: string, destination: string, distance: number, days: number, transfers: number, status: string) {
  return { id, quote_number: `FQ-${id}`, shipment_id: 'shipment', customer_id: 'customer', status,
    selected_route_id: id, origin: 'Chennai', destination, container_quantity: 1, transit_days: days,
    estimated_total_usd: 2000, base_freight_usd: 1500, currency: 'USD', display_currency: 'USD',
    base_currency: 'USD', created_at: '2026-12-29T00:00:00Z',
    route_snapshot: { route_id: id, origin: 'Chennai', destination, distance_nm: distance, transit_days: days,
      transshipments: transfers, route_type: transfers ? 'Transshipment' : 'Direct',
      origin_coords: [13.1, 80.3], destination_coords: destination === 'Singapore' ? [1.283333, 103.85] : [51.9, 4.483333],
      origin_coordinate_source: 'NGA WPI 25 #49450', destination_coordinate_source: 'NGA WPI 25',
      geometry_status: 'ESTIMATED_MARITIME_ROUTE', geography_resolved_for_display: true },
  };
}

describe('quotation map views', () => {
  const cases = [quote('R001', 'Rotterdam', 8650, 24, 1, 'GENERATED'),
    quote('R002', 'Rotterdam', 9100, 27, 2, 'ACCEPTED'), quote('R108', 'Singapore', 1617, 4.6, 0, 'GENERATED')];
  beforeEach(() => api.get.mockReset());

  it.each(cases)('opens customer details for $id', async item => {
    api.get.mockResolvedValue({ data: item });
    render(<MemoryRouter initialEntries={[`/customer/quotations/${item.id}`]}><Routes>
      <Route path="/customer/quotations/:quotationId" element={<QuotationDetailPage />} />
    </Routes></MemoryRouter>);
    expect(await screen.findByTestId('quotation-map')).toHaveTextContent(`Chennai → ${item.destination}`);
    expect(screen.getByText(item.status)).toBeInTheDocument();
    expect(screen.getByText('Estimated Route')).toBeInTheDocument();
    expect(screen.queryByText(/Base Freight|Expected Profit|Target Margin/)).not.toBeInTheDocument();
  });

  it('opens a historical customer map from the quotation list', async () => {
    api.get.mockResolvedValue({ data: [cases[0]] });
    render(<MemoryRouter><MyQuotationsPage /></MemoryRouter>);
    fireEvent.click(await screen.findByRole('button', { name: 'Open saved route map' }));
    expect(await screen.findByTestId('quotation-map')).toHaveTextContent('Chennai → Rotterdam');
  });

  it.each(cases)('opens admin inspection and history for $id', async item => {
    api.get.mockImplementation(async (url: string) => ({ data: url === '/admin/quotations' ? [item] : item }));
    render(<MemoryRouter><AdminQuotationsPage /></MemoryRouter>);
    const history = await screen.findByRole('button', { name: 'Open saved route map' });
    fireEvent.click(history);
    expect(await screen.findByTestId('quotation-map')).toHaveTextContent(`Chennai → ${item.destination}`);
    fireEvent.click(screen.getByRole('button', { name: /Breakdown/ }));
    const detail = await screen.findByText(`Internal Financial Breakdown: ${item.quote_number}`);
    expect(detail).toBeInTheDocument();
    expect(screen.getAllByText('Estimated Route').length).toBeGreaterThan(1);
  });
});
