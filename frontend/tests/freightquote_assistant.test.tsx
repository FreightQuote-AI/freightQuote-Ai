import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import api from '../src/services/api';
import { FreightQuoteAssistantPage } from '../src/pages/customer/FreightQuoteAssistantPage';

vi.mock('../src/services/api', () => ({ default: { post: vi.fn() } }));

const cards = [
  { id: '11111111-aaaa', reference: '11111111', origin: 'Chennai', destination: 'Rotterdam', status: 'PENDING' },
  { id: '22222222-bbbb', reference: '22222222', origin: 'Chennai', destination: 'Rotterdam', status: 'QUOTED', quotation_status: 'GENERATED' },
];

beforeEach(() => vi.clearAllMocks());

describe('FreightQuote assistant', () => {
  it('shows grouped shipment cards and real summary values', async () => {
    vi.mocked(api.post).mockResolvedValue({ data: { intent: 'shipments', reply: 'I found 2 shipments in your account.',
      data: cards, summary: { total: 2, pending: 1, quoted: 1, booked_or_completed: 0 } } });
    render(<FreightQuoteAssistantPage />);
    fireEvent.click(screen.getByRole('button', { name: 'Show my shipments.' }));
    await screen.findByText('I found 2 shipments in your account.');
    expect(screen.getByText('Shipment 11111111')).toBeTruthy();
    expect(screen.getByText('Shipment 22222222')).toBeTruthy();
    expect(screen.queryByText(/Services used|Deterministic|LLM/)).toBeNull();
    fireEvent.click(screen.getAllByRole('button', { name: 'View details' })[0]);
    expect(screen.getByText(/Cargo/)).toBeTruthy();
  });

  it('sends the selected shipment only after an explicit choice', async () => {
    vi.mocked(api.post).mockResolvedValueOnce({ data: { intent: 'selection',
      reply: 'I found multiple Chennai to Rotterdam shipments. Which shipment would you like me to check?', data: cards } })
      .mockResolvedValueOnce({ data: { intent: 'shipments', reply: 'Shipment 22222222 is quoted.', data: [cards[1]] } });
    render(<FreightQuoteAssistantPage />);
    fireEvent.change(screen.getByLabelText('Ask the assistant'), { target: { value: 'Chennai to Rotterdam shipment status' } });
    fireEvent.click(screen.getByRole('button', { name: 'Send' }));
    await screen.findByText(/Which shipment would you like/);
    fireEvent.click(screen.getAllByRole('button', { name: 'Select shipment' })[1]);
    await screen.findByText('Shipment 22222222 is quoted.');
    expect(api.post).toHaveBeenLastCalledWith('/ai/chat', { message: 'Chennai to Rotterdam shipment status', shipment_id: '22222222-bbbb' });
  });

  it('renders authorized operational details when supplied', async () => {
    vi.mocked(api.post).mockResolvedValue({ data: { intent: 'shipments', reply: 'I found 1 shipment in the workspace.',
      data: [{ ...cards[0], customer: 'Acme', customs_status: 'UNDER_ADMIN_REVIEW', weather_status: 'low' }] } });
    render(<FreightQuoteAssistantPage />);
    fireEvent.click(screen.getByRole('button', { name: 'Show my shipments.' }));
    await screen.findByText('Customer · Acme');
    expect(screen.getByText('Customs · Under admin review')).toBeTruthy();
    expect(screen.getByText('Weather risk · Low')).toBeTruthy();
  });

  it('shows a friendly error without exposing server details', async () => {
    vi.mocked(api.post).mockRejectedValue(new Error('Request failed'));
    render(<FreightQuoteAssistantPage />);
    fireEvent.click(screen.getByRole('button', { name: 'Check weather for my shipment.' }));
    await waitFor(() => expect(screen.getByText('I could not complete that request. Please try again.')).toBeTruthy());
  });
});
