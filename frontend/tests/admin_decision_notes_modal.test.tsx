import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { AdminDecisionNotesModal } from '../src/pages/admin/AdminDecisionNotesModal';

describe('Customs admin decision notes dialog', () => {
  it('shows decision context and submits optional internal notes', async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(<AdminDecisionNotesModal context={{ shipmentId: 'ship-22', route: 'Chennai → Rotterdam', action: 'HS classification · ESCALATED', customer: 'Harbor Imports' }} onClose={vi.fn()} onSubmit={onSubmit} />);
    expect(screen.getByRole('heading', { name: 'Optional Review Notes' })).toBeInTheDocument();
    expect(screen.getByText('Chennai → Rotterdam')).toBeInTheDocument();
    fireEvent.change(screen.getByPlaceholderText(/internal context for the customs administration team/i), { target: { value: 'Specialist review requested.' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save review decision' }));
    await waitFor(() => expect(onSubmit).toHaveBeenCalledWith('Specialist review requested.'));
  });
});
