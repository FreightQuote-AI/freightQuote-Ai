import React, { useState } from 'react';
import { X } from 'lucide-react';

export type AdminDecisionContext = {
  shipmentId: string;
  route: string;
  action: string;
  customer?: string;
};

type Props = {
  context: AdminDecisionContext;
  onClose: () => void;
  onSubmit: (notes: string) => Promise<void>;
};

export const AdminDecisionNotesModal: React.FC<Props> = ({ context, onClose, onSubmit }) => {
  const [notes, setNotes] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (loading) return;
    setLoading(true); setError('');
    try { await onSubmit(notes.trim()); }
    catch (submitError) { setError(submitError instanceof Error ? submitError.message : 'The decision could not be saved. Try again.'); }
    finally { setLoading(false); }
  };

  return <div className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-harbor-950/55 p-3 sm:p-6">
    <section role="dialog" aria-modal="true" aria-labelledby="decision-notes-title" className="my-auto w-full max-w-xl overflow-hidden rounded-2xl border border-stonegrey-300 bg-white shadow-2xl">
      <header className="flex items-start justify-between border-b border-stonegrey-200 px-5 py-4 sm:px-7"><div><p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-seagreen-700">Customs Administration · Decision Record</p><h2 id="decision-notes-title" className="mt-1 text-xl font-bold text-harbor-900">Optional Review Notes</h2><p className="mt-1 text-sm text-harbor-600">Record administrator-only context with this review decision.</p></div><button type="button" aria-label="Close review notes" disabled={loading} onClick={onClose} className="rounded-lg border border-stonegrey-300 p-2 text-harbor-700 hover:bg-paper-50 disabled:opacity-50"><X className="h-4 w-4" /></button></header>
      <form onSubmit={submit}>
        <div className="space-y-4 px-5 py-5 sm:px-7"><dl className="grid gap-3 rounded-xl border border-stonegrey-200 bg-paper-50 p-4 text-sm sm:grid-cols-2"><div><dt className="text-xs text-harbor-500">Decision</dt><dd className="mt-0.5 font-semibold text-harbor-900">{context.action}</dd></div><div><dt className="text-xs text-harbor-500">Shipment</dt><dd className="mt-0.5 break-all font-semibold text-harbor-900">{context.shipmentId}</dd></div><div><dt className="text-xs text-harbor-500">Route</dt><dd className="mt-0.5 font-medium text-harbor-800">{context.route}</dd></div>{context.customer && <div><dt className="text-xs text-harbor-500">Customer</dt><dd className="mt-0.5 font-medium text-harbor-800">{context.customer}</dd></div>}</dl>
          <label className="block text-sm font-semibold text-harbor-900">Optional Review Notes<textarea value={notes} onChange={(event) => setNotes(event.target.value)} rows={4} placeholder="Add internal context for the Customs administration team." className="mt-2 w-full resize-y rounded-xl border border-stonegrey-300 px-3 py-2.5 text-sm font-normal text-harbor-900 outline-none focus:border-seagreen-700 focus:ring-2 focus:ring-seagreen-100" /><span className="mt-1 block text-xs font-normal text-harbor-500">These notes are kept in the administrator audit history and are not shown to customers.</span></label>{error && <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-800">{error}</p>}
        </div>
        <footer className="flex flex-col-reverse gap-2 border-t border-stonegrey-200 bg-paper-50 px-5 py-4 sm:flex-row sm:justify-end sm:px-7"><button type="button" disabled={loading} onClick={onClose} className="rounded-lg border border-stonegrey-300 bg-white px-4 py-2 text-sm font-semibold text-harbor-700 disabled:opacity-50">Cancel</button><button type="submit" disabled={loading} className="rounded-lg bg-harbor-900 px-4 py-2 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-60">{loading ? 'Saving decision…' : 'Save review decision'}</button></footer>
      </form>
    </section>
  </div>;
};
