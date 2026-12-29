import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { DocumentUploadCard } from '../src/pages/customer/DocumentUploadCard';
import { documentStatusLabel } from '../src/pages/customer/documentUploadStatus';

describe('independent Customs document upload cards', () => {
  it('keeps selected files and document type independent between cards', () => {
    const onUpload = vi.fn().mockResolvedValue(undefined);
    render(<><DocumentUploadCard documentType="Packing List" description="Package details" required onUpload={onUpload} /><DocumentUploadCard documentType="Bill of Lading" description="Carrier record" required onUpload={onUpload} /></>);
    const file = new File(['%PDF-1.4'], 'packing.pdf', { type: 'application/pdf' });
    fireEvent.change(screen.getByLabelText('Choose Packing List file'), { target: { files: [file] } });
    expect(screen.getByText('packing.pdf')).toBeInTheDocument();
    expect(screen.getByLabelText('Choose Bill of Lading file')).toBeInTheDocument();
    fireEvent.click(screen.getAllByRole('button', { name: 'Upload document' })[0]);
    return waitFor(() => expect(onUpload).toHaveBeenCalledWith(file, 'Packing List', undefined));
  });

  it('rejects unsupported and oversized files before upload', async () => {
    const onUpload = vi.fn().mockResolvedValue(undefined);
    const { rerender } = render(<DocumentUploadCard documentType="Certificate of Origin" description="Origin proof" required onUpload={onUpload} />);
    fireEvent.change(screen.getByLabelText('Choose Certificate of Origin file'), { target: { files: [new File(['x'], 'origin.txt', { type: 'text/plain' })] } });
    fireEvent.click(screen.getByRole('button', { name: 'Upload document' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(/PDF, JPG, JPEG or PNG/);
    expect(onUpload).not.toHaveBeenCalled();
    rerender(<DocumentUploadCard documentType="Certificate of Origin" description="Origin proof" required onUpload={onUpload} />);
    fireEvent.change(screen.getByLabelText('Choose Certificate of Origin file'), { target: { files: [new File([new Uint8Array(10 * 1024 * 1024 + 1)], 'large.pdf', { type: 'application/pdf' })] } });
    fireEvent.click(screen.getByRole('button', { name: 'Upload document' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(/smaller than 10 MB/);
  });

  it('keeps approved review state separate from unavailable extraction', () => {
    const doc = { id: 'd', document_type: 'Commercial Invoice', original_filename: 'v2.pdf', version_number: 2, is_latest: true, is_submitted: true, processing_status: 'UNAVAILABLE', review_status: 'APPROVED' };
    expect(documentStatusLabel(doc)).toBe('Approved');
    render(<DocumentUploadCard documentType="Commercial Invoice" description="Value details" required currentDocument={doc} onUpload={vi.fn()} />);
    expect(screen.getByText(/Text extraction unavailable/)).toBeInTheDocument();
    expect(screen.getByText('Approved')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /upload replacement/i })).toBeDisabled();
  });

  it('uploads a correction draft as a new version while keeping the approved parent active', async () => {
    const onUpload = vi.fn().mockResolvedValue(undefined);
    const approved = { id: 'approved-v2', document_type: 'Commercial Invoice', original_filename: 'invoice-v2.pdf', version_number: 2, is_latest: true, is_submitted: true, processing_status: 'UNAVAILABLE', review_status: 'APPROVED' };
    const draft = { id: 'draft-v3', document_type: 'Commercial Invoice', original_filename: 'invoice-v3.pdf', version_number: 3, is_latest: false, is_submitted: false, processing_status: 'EXTRACTION_UNAVAILABLE', review_status: 'PENDING' };
    render(<DocumentUploadCard documentType="Commercial Invoice" description="Value details" required currentDocument={approved} draftDocument={draft} onUpload={onUpload} />);
    const file = new File(['%PDF-1.4'], 'invoice-v4.pdf', { type: 'application/pdf' });
    fireEvent.change(screen.getByLabelText('Choose Commercial Invoice file'), { target: { files: [file] } });
    fireEvent.click(screen.getByRole('button', { name: 'Replace draft' }));
    await waitFor(() => expect(onUpload).toHaveBeenCalledWith(file, 'Commercial Invoice', 'approved-v2'));
    expect(screen.getByText('Approved')).toBeInTheDocument();
    expect(screen.getByText(/Replacement draft · Version 3/)).toBeInTheDocument();
  });
});
