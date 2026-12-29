import React, { useState } from 'react';
import { X } from 'lucide-react';

export type ReviewDocument = {
  id: string;
  document_type: string;
  original_filename: string;
  version_number: number;
  review_status: string;
  shipment_id: string;
  customer_id: string;
  customer_name?: string;
  customer_email?: string;
};

type Decision = 'APPROVED' | 'NEEDS_CORRECTION' | 'REJECTED';

type Props = {
  document: ReviewDocument;
  onClose: () => void;
  onSubmit: (decision: Decision, correctionInstructions: string, internalNotes: string) => Promise<void>;
};

export const DocumentReviewModal: React.FC<Props> = ({ document, onClose, onSubmit }) => {
  const [decision, setDecision] = useState<Decision>('APPROVED');
  const [correctionInstructions, setCorrectionInstructions] = useState('');
  const [internalNotes, setInternalNotes] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (loading) return;
    if (decision !== 'APPROVED' && correctionInstructions.trim().length < 3) {
      setError(decision === 'REJECTED' ? 'Add a clear rejection reason for the customer.' : 'Add clear correction instructions for the customer.');
      return;
    }
    setLoading(true);
    setError('');
    try {
      await onSubmit(decision, decision !== 'APPROVED' ? correctionInstructions.trim() : '', internalNotes.trim());
    } catch (submitError) {
      setError(submitError instanceof Error ? submitError.message : 'The document review could not be saved. Try again.');
    } finally {
      setLoading(false);
    }
  };

  return <div className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-harbor-950/55 p-3 sm:p-6" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget && !loading) onClose(); }}>
    <section role="dialog" aria-modal="true" aria-labelledby="document-review-title" className="my-auto w-full max-w-2xl overflow-hidden rounded-2xl border border-stonegrey-300 bg-white shadow-2xl">
      <header className="flex items-start justify-between border-b border-stonegrey-200 px-5 py-4 sm:px-7">
        <div><p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-seagreen-700">Customs Administration · Document Assessment</p><h2 id="document-review-title" className="mt-1 text-xl font-bold text-harbor-900">Review Document</h2><p className="mt-1 text-sm text-harbor-600">Record a document decision and, where needed, explain the next action.</p></div>
        <button type="button" aria-label="Close review dialog" disabled={loading} onClick={onClose} className="rounded-lg border border-stonegrey-300 p-2 text-harbor-700 hover:bg-paper-50 disabled:opacity-50"><X className="h-4 w-4" /></button>
      </header>

      <form onSubmit={submit}>
        <div className="space-y-5 px-5 py-5 sm:px-7">
          <dl className="grid gap-x-4 gap-y-3 rounded-xl border border-stonegrey-200 bg-paper-50 p-4 text-sm sm:grid-cols-2">
            <div><dt className="text-xs text-harbor-500">Document type</dt><dd className="mt-0.5 font-semibold text-harbor-900">{document.document_type}</dd></div>
            <div><dt className="text-xs text-harbor-500">Version and status</dt><dd className="mt-0.5 font-semibold text-harbor-900">Version {document.version_number} · {document.review_status.replace(/_/g, ' ')}</dd></div>
            <div className="min-w-0"><dt className="text-xs text-harbor-500">Filename</dt><dd className="mt-0.5 break-all font-medium text-harbor-800">{document.original_filename}</dd></div>
            <div className="min-w-0"><dt className="text-xs text-harbor-500">Customer and shipment</dt><dd className="mt-0.5 break-all font-medium text-harbor-800">{document.customer_name || document.customer_email || `Customer ${document.customer_id}`} · {document.shipment_id}</dd></div>
          </dl>

          <fieldset><legend className="mb-2 text-sm font-semibold text-harbor-900">Review decision</legend><div className="grid gap-3 md:grid-cols-3">
            <label className={`cursor-pointer rounded-xl border p-4 transition-colors ${decision === 'APPROVED' ? 'border-seagreen-700 bg-seagreen-50 ring-1 ring-seagreen-700' : 'border-stonegrey-300 hover:border-seagreen-500'}`}><input type="radio" name="document-decision" value="APPROVED" checked={decision === 'APPROVED'} onChange={() => { setDecision('APPROVED'); setError(''); }} className="sr-only" /><span className="font-semibold text-harbor-900">Approve Document</span><span className="mt-1 block text-xs leading-5 text-harbor-600">Confirm the submitted version meets the review requirements.</span></label>
            <label className={`cursor-pointer rounded-xl border p-4 transition-colors ${decision === 'NEEDS_CORRECTION' ? 'border-amber-600 bg-amber-50 ring-1 ring-amber-600' : 'border-stonegrey-300 hover:border-amber-500'}`}><input type="radio" name="document-decision" value="NEEDS_CORRECTION" checked={decision === 'NEEDS_CORRECTION'} onChange={() => { setDecision('NEEDS_CORRECTION'); setError(''); }} className="sr-only" /><span className="font-semibold text-harbor-900">Request Correction</span><span className="mt-1 block text-xs leading-5 text-harbor-600">Return this document with specific instructions for the customer.</span></label>
            <label className={`cursor-pointer rounded-xl border p-4 transition-colors ${decision === 'REJECTED' ? 'border-rose-600 bg-rose-50 ring-1 ring-rose-600' : 'border-stonegrey-300 hover:border-rose-500'}`}><input type="radio" name="document-decision" value="REJECTED" checked={decision === 'REJECTED'} onChange={() => { setDecision('REJECTED'); setError(''); }} className="sr-only" /><span className="font-semibold text-harbor-900">Reject Document</span><span className="mt-1 block text-xs leading-5 text-harbor-600">Record a failed review with a reason visible to the customer.</span></label>
          </div></fieldset>

          {decision !== 'APPROVED' && <label className="block text-sm font-semibold text-harbor-900">{decision === 'REJECTED' ? 'Rejection reason for customer' : 'Correction explanation for customer'} <span className="text-rose-700">*</span><textarea value={correctionInstructions} onChange={(event) => setCorrectionInstructions(event.target.value)} required minLength={3} rows={3} placeholder={decision === 'REJECTED' ? 'Explain why the document did not pass review.' : 'Describe what needs to be corrected and what the customer should submit.'} className="mt-2 w-full resize-y rounded-xl border border-stonegrey-300 px-3 py-2.5 text-sm font-normal text-harbor-900 outline-none focus:border-seagreen-700 focus:ring-2 focus:ring-seagreen-100" /></label>}

          <label className="block text-sm font-semibold text-harbor-900">Optional Review Notes <span className="font-normal text-harbor-500">(internal)</span><textarea value={internalNotes} onChange={(event) => setInternalNotes(event.target.value)} rows={3} placeholder="Add context for the Customs administration team." className="mt-2 w-full resize-y rounded-xl border border-stonegrey-300 px-3 py-2.5 text-sm font-normal text-harbor-900 outline-none focus:border-seagreen-700 focus:ring-2 focus:ring-seagreen-100" /><span className="mt-1 block text-xs font-normal text-harbor-500">These notes are recorded in the administrator audit history and are not shown to customers.</span></label>
          {error && <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-800">{error}</p>}
        </div>
        <footer className="flex flex-col-reverse gap-2 border-t border-stonegrey-200 bg-paper-50 px-5 py-4 sm:flex-row sm:justify-end sm:px-7">
          <button type="button" disabled={loading} onClick={onClose} className="rounded-lg border border-stonegrey-300 bg-white px-4 py-2 text-sm font-semibold text-harbor-700 disabled:opacity-50">Cancel</button>
          <button type="submit" disabled={loading || (decision !== 'APPROVED' && correctionInstructions.trim().length < 3)} className="rounded-lg bg-harbor-900 px-4 py-2 text-sm font-semibold text-white hover:bg-harbor-800 disabled:cursor-not-allowed disabled:opacity-60">{loading ? 'Saving review…' : decision === 'APPROVED' ? 'Approve Document' : decision === 'REJECTED' ? 'Reject Document' : 'Send Correction Request'}</button>
        </footer>
      </form>
    </section>
  </div>;
};
