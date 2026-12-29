import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { DocumentReviewModal, type ReviewDocument } from '../src/pages/admin/DocumentReviewModal';

const document: ReviewDocument = {
  id: 'doc-1', document_type: 'Commercial Invoice', original_filename: 'invoice-v2.pdf', version_number: 2,
  review_status: 'PENDING', shipment_id: 'ship-7', customer_id: 'customer-4', customer_name: 'Harbor Imports',
};

describe('Customs document review dialog', () => {
  it('shows document context and submits internal notes separately on approval', async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(<DocumentReviewModal document={document} onClose={vi.fn()} onSubmit={onSubmit} />);
    expect(screen.getByRole('heading', { name: 'Review Document' })).toBeInTheDocument();
    expect(screen.getByText(/invoice-v2\.pdf/)).toBeInTheDocument();
    fireEvent.change(screen.getByPlaceholderText(/context for the customs administration team/i), { target: { value: 'Check the signed copy.' } });
    fireEvent.click(screen.getByRole('button', { name: 'Approve Document' }));
    await waitFor(() => expect(onSubmit).toHaveBeenCalledWith('APPROVED', '', 'Check the signed copy.'));
  });

  it('requires customer instructions for corrections and changes the primary action', async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(<DocumentReviewModal document={document} onClose={vi.fn()} onSubmit={onSubmit} />);
    fireEvent.click(screen.getByLabelText(/request correction/i));
    expect(screen.getByRole('button', { name: 'Send Correction Request' })).toBeDisabled();
    fireEvent.change(screen.getByPlaceholderText(/describe what needs to be corrected/i), { target: { value: 'Add the seller address.' } });
    fireEvent.click(screen.getByRole('button', { name: 'Send Correction Request' }));
    await waitFor(() => expect(onSubmit).toHaveBeenCalledWith('NEEDS_CORRECTION', 'Add the seller address.', ''));
  });
});
