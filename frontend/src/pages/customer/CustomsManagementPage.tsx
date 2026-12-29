import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { AlertCircle, CheckCircle2, Download, FileCheck2, Search, Trash2 } from 'lucide-react';
import api from '../../services/api';
import { DocumentUploadCard } from './DocumentUploadCard';
import { documentStatusLabel, type CustomerDocument } from './documentUploadStatus';
import { buildCustomsUpdatePayload } from './customsPayload';

type Doc = CustomerDocument & { parent_document_id?: string | null; submitted_at?: string | null; created_at?: string; workflow_status?: string; extracted_fields: Record<string, unknown>; extraction_results?: Record<string, { value: unknown; source_document: string; extraction_status: string; confidence: number | null; validation_result: { status: string; message?: string }; review_status: string }>; verification_result: { warnings?: string[] }; admin_comments?: string | null };
type HistoryItem = { id: string; action: string; actor_email?: string | null; actor_role?: string | null; previous?: Record<string, unknown> | null; current?: Record<string, unknown> | null; notes?: string | null; document_id?: string | null; created_at: string };
type Row = { shipment: { id: string; origin: string; destination: string; cargo_type: string; cargo_description?: string | null; container_quantity: number; cargo_weight: number; country_of_origin?: string | null; origin_country?: string | null; destination_country?: string | null; declared_hs_code?: string | null; status: string }; assessment: { workflow_stage: string; verification_status: string; risk_level: string; clearance_readiness: string; admin_decision: string; correction_instructions?: string | null; correction_requirements: Array<{ type: string; value: string; label: string }>; updated_at?: string; hs_verification_status: string; hs_evidence: Record<string, unknown>; applied_rules: Array<{ rule_code: string; title: string; version: number; mandatory_documents?: string[] }>; required_documents: string[]; missing_documents: string[]; missing_fields: string[]; discrepancies: Array<{ field: string; explanation: string; values: Record<string, unknown>; recommended_correction: string }>; risk_reasons: string[] }; documents: Doc[] };
type Dashboard = { total_shipments: number; documents_submitted: number; documents_pending: number; documents_requiring_correction: number; pending_admin_review: number; ready_for_clearance: number; high_risk_shipments: number; shipments: Row[] };
const errorMessage = (error: unknown, fallback: string) => {
  if (typeof error === 'object' && error !== null && 'response' in error) {
    const detail = (error as { response?: { data?: { detail?: unknown } } }).response?.data?.detail;
    if (typeof detail === 'string') return detail;
    if (typeof detail === 'object' && detail !== null && 'message' in detail && typeof detail.message === 'string') return detail.message;
  }
  return fallback;
};
const documentCards = [
  { type: 'Commercial Invoice', description: 'Itemized value, seller, buyer and goods details for this shipment.' },
  { type: 'Packing List', description: 'Packages, contents, weights and dimensions included in the shipment.' },
  { type: 'Certificate of Origin', description: 'Document identifying where the exported goods were produced.' },
  { type: 'Bill of Lading', description: 'Carrier transport record for the booked cargo.' },
  { type: 'HS Code Supporting Document', description: 'Supporting classification material for the declared HS Code.' },
  { type: 'Other', title: 'Other Supporting Documents', description: 'Additional supporting material requested for this shipment.' },
];

export const CustomsManagementPage: React.FC = () => {
  const [dashboard, setDashboard] = useState<Dashboard | null>(null);
  const [shipmentId, setShipmentId] = useState('');
  const [uploadingTypes, setUploadingTypes] = useState<Record<string, boolean>>({});
  const [uploadProgress, setUploadProgress] = useState<Record<string, number>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [hsQuery, setHsQuery] = useState('');
  const [hsResults, setHsResults] = useState<Array<{ hs_code: string; description: string; category: string; source: string; restricted_flag: boolean; restriction_note?: string | null }>>([]);
  const [preview, setPreview] = useState<{ url: string; type: string; name: string } | null>(null);
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const current = useMemo(() => dashboard?.shipments.find((x) => x.shipment.id === shipmentId) || null, [dashboard, shipmentId]);
  const pendingDocumentDrafts = current?.documents.filter((doc) => !doc.is_submitted && (doc.is_latest || current.documents.some((parent) => parent.id === doc.parent_document_id && parent.is_latest && parent.review_status === 'APPROVED'))) || [];
  const latestCorrection = history.find((item) => item.action === 'CUSTOMS_CORRECTION_REQUESTED');
  const requestedFieldValues = (latestCorrection?.current?.field_values_at_request || {}) as Record<string, unknown>;
  const unresolvedCorrectionFields = current?.assessment.correction_requirements.filter((item) => item.type === 'field' &&
    Object.prototype.hasOwnProperty.call(requestedFieldValues, item.value) &&
    String(current.shipment[item.value as keyof typeof current.shipment] ?? '').trim() === String(requestedFieldValues[item.value] ?? '').trim()) || [];
  const unresolvedCorrectionDocuments = current?.assessment.correction_requirements.filter((item) => item.type === 'document' &&
    !current.documents.some((doc) => doc.document_type === item.value && doc.is_latest && doc.is_submitted && doc.review_status === 'PENDING')) || [];

  const refresh = useCallback(async (selectId?: string) => {
    const res = await api.get('/customs/dashboard');
    setDashboard(res.data);
    const selected = selectId || shipmentId || res.data.shipments[0]?.shipment.id;
    if (selected) {
      setShipmentId(selected);
      const trail = await api.get(`/customs/shipments/${selected}/history`);
      setHistory(trail.data.history || []);
    }
  }, [shipmentId]);
  useEffect(() => { const timer = window.setTimeout(() => { void refresh().catch(() => setError('Customs shipment data could not be loaded.')); }, 0); return () => window.clearTimeout(timer); }, [refresh]);

  const updateInformation = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault(); if (!current) return;
    const form = new FormData(event.currentTarget);
    setBusy(true); setError('');
    try {
      await api.put(`/customs/shipments/${shipmentId}`, buildCustomsUpdatePayload(Object.fromEntries(form.entries())));
      await refresh(shipmentId); setNotice('Shipment customs information saved.');
    } catch (err: unknown) { setError(errorMessage(err, 'Shipment information could not be saved.')); }
    finally { setBusy(false); }
  };

  const uploadDocument = async (file: File, type: string, replaceDocumentId?: string) => {
    if (!shipmentId || uploadingTypes[type]) return;
    setUploadingTypes((current) => ({ ...current, [type]: true }));
    setUploadProgress((current) => ({ ...current, [type]: 0 }));
    setError(''); setNotice('');
    try {
      const form = new FormData(); form.append('file', file); form.append('document_type', type); form.append('shipment_id', shipmentId);
      if (replaceDocumentId) form.append('replace_document_id', replaceDocumentId);
      await api.post('/documents/upload', form, { headers: { 'Content-Type': 'multipart/form-data' }, onUploadProgress: (event) => setUploadProgress((current) => ({ ...current, [type]: event.total ? Math.round(event.loaded / event.total * 100) : 0 })) });
      await refresh(shipmentId); setNotice(`${type} uploaded as a new version. Review the status, then submit it for review.`);
    } catch (err: unknown) { throw Object.assign(new Error(errorMessage(err, `${type} could not be uploaded.`)), { cause: err }); }
    finally { setUploadingTypes((current) => ({ ...current, [type]: false })); }
  };

  const submitDocuments = async () => {
    setBusy(true); setError('');
    try { await api.post(`/documents/shipments/${shipmentId}/submit`); await refresh(shipmentId); setNotice('Documents submitted for verification and administrator review.'); }
    catch (err: unknown) { setError(errorMessage(err, 'Document submission failed.')); }
    finally { setBusy(false); }
  };

  const resubmitApplication = async () => {
    setBusy(true); setError('');
    try { await api.post(`/customs/shipments/${shipmentId}/resubmit`); await refresh(shipmentId); setNotice('Corrected customs information was resubmitted for review.'); }
    catch (err: unknown) { setError(errorMessage(err, 'Customs resubmission failed.')); }
    finally { setBusy(false); }
  };

  const previewDocument = async (doc: CustomerDocument) => {
    try {
      const response = await api.get(`/documents/${doc.id}/file`, { responseType: 'blob' });
      if (preview) URL.revokeObjectURL(preview.url);
      setPreview({ url: URL.createObjectURL(response.data), type: response.data.type, name: doc.original_filename });
    } catch { setError('The original document could not be opened.'); }
  };

  const deleteDraft = async (doc: Doc) => {
    try { await api.delete(`/documents/${doc.id}`); await refresh(shipmentId); }
    catch (err: unknown) { setError(errorMessage(err, 'Draft document could not be removed.')); }
  };

  const searchHs = async () => {
    if (hsQuery.trim().length < 2) return;
    try { const response = await api.get('/customs/hs-codes', { params: { q: hsQuery.trim() } }); setHsResults(response.data); }
    catch { setError('HS Code reference search is unavailable.'); }
  };

  const downloadReport = async (kind: string) => {
    try {
      const res = await api.get(`/customs/shipments/${shipmentId}/report`, { params: { kind }, responseType: 'blob' });
      const url = URL.createObjectURL(res.data); const a = document.createElement('a'); a.href = url; a.download = `customs_${kind}_${shipmentId}.pdf`; a.click(); URL.revokeObjectURL(url);
    } catch { setError('Report generation failed.'); }
  };

  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview.url); }, [preview]);
  if (!dashboard) return <div role="status" className="p-8 text-center text-sm text-harbor-500">Loading customs records…</div>;

  const metrics = [['Total shipments', dashboard.total_shipments], ['Documents submitted', dashboard.documents_submitted], ['Awaiting review', dashboard.documents_pending], ['Correction required', dashboard.documents_requiring_correction], ['Admin review', dashboard.pending_admin_review], ['High risk', dashboard.high_risk_shipments], ['Internally ready', dashboard.ready_for_clearance]] as const;
  return <div className="space-y-5">
    <header className="border-b border-stonegrey-300 pb-4"><div className="text-[11px] font-mono font-bold uppercase tracking-widest text-brass-700">Customer compliance desk</div><h1 className="mt-1 text-2xl font-bold text-harbor-900">Customs Management</h1><p className="mt-1 text-sm text-harbor-600">Upload shipment documents, inspect extracted text and track internal verification. AI extraction is never an approval.</p></header>
    <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">{metrics.map(([label, count]) => <div key={label} className="rounded-xl border border-stonegrey-300 bg-white p-4"><div className="text-xs uppercase text-harbor-500">{label}</div><div className="mt-1 text-2xl font-bold text-harbor-900">{count}</div></div>)}</section>
    {error && <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{error}</div>}{notice && <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800">{notice}</div>}
    <section className="rounded-xl border border-stonegrey-300 bg-white p-4"><label className="block text-xs font-semibold text-harbor-700">Shipment<select aria-label="Shipment" value={shipmentId} onChange={(e) => setShipmentId(e.target.value)} className="mt-1 w-full rounded-lg border border-stonegrey-300 px-3 py-2 text-sm">{dashboard.shipments.map((x) => <option key={x.shipment.id} value={x.shipment.id}>{x.shipment.origin} → {x.shipment.destination} · {x.shipment.id.slice(0, 8)}</option>)}</select></label></section>
    {current && <>
      <section className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(300px,0.8fr)]">
        <form key={shipmentId} onSubmit={updateInformation} className="space-y-3 rounded-xl border border-stonegrey-300 bg-white p-4"><h2 className="font-semibold text-harbor-900">Shipment customs information</h2><div className="grid gap-3 sm:grid-cols-2"><label className="text-xs text-harbor-700">Cargo description<textarea name="cargo_description" defaultValue={current.shipment.cargo_description || ''} rows={3} className="mt-1 w-full rounded border border-stonegrey-300 p-2 text-sm" /></label><label className="text-xs text-harbor-700">Country of origin<input name="country_of_origin" defaultValue={current.shipment.country_of_origin || ''} className="mt-1 w-full rounded border border-stonegrey-300 p-2 text-sm" /></label><label className="text-xs text-harbor-700">Origin port country<input name="origin_country" defaultValue={current.shipment.origin_country || ''} className="mt-1 w-full rounded border border-stonegrey-300 p-2 text-sm" /></label><label className="text-xs text-harbor-700">Destination country<input name="destination_country" defaultValue={current.shipment.destination_country || ''} className="mt-1 w-full rounded border border-stonegrey-300 p-2 text-sm" /></label><label className="text-xs text-harbor-700">Customer-provided HS Code<input name="declared_hs_code" defaultValue={current.shipment.declared_hs_code || ''} className="mt-1 w-full rounded border border-stonegrey-300 p-2 text-sm" /></label></div><p className="text-xs text-harbor-500">{current.shipment.origin} → {current.shipment.destination} · {current.shipment.cargo_type} · {current.shipment.container_quantity} containers · {current.shipment.cargo_weight.toLocaleString()} kg</p><button disabled={busy} className="rounded-lg bg-harbor-800 px-4 py-2 text-sm font-semibold text-white">Save shipment information</button></form>
        <div className="rounded-xl border border-stonegrey-300 bg-white p-4"><div className="flex flex-wrap items-center justify-between gap-3"><div><h2 className="font-semibold text-harbor-900">Customs verification overview</h2><p className="mt-1 text-xs text-harbor-500">Internal review stages describe the brokerage assessment, not official government clearance.</p></div><span className="rounded-full border border-stonegrey-300 bg-paper-50 px-3 py-1 text-xs font-bold uppercase">{current.assessment.risk_level} risk</span></div><div className="mt-4 grid gap-3 text-sm sm:grid-cols-2"><div className="rounded-lg border border-stonegrey-200 p-3"><span className="block text-xs text-harbor-500">Shipment information validation</span><b>{current.assessment.verification_status}</b></div><div className="rounded-lg border border-stonegrey-200 p-3"><span className="block text-xs text-harbor-500">HS Code screening</span><b>{current.assessment.hs_verification_status === 'NOT_FOUND_IN_REFERENCE' ? 'Not found in local reference · manual verification required' : current.assessment.hs_verification_status}</b></div><div className="rounded-lg border border-stonegrey-200 p-3 sm:col-span-2"><span className="block text-xs text-harbor-500">Internal clearance readiness</span><b>{current.assessment.clearance_readiness.replace(/_/g, ' ')}</b></div></div>{current.assessment.hs_verification_status === 'NOT_FOUND_IN_REFERENCE' && <p className="mt-2 text-xs text-harbor-600">The local catalog is a screening reference, not an official Customs authority. This result does not establish that the code is invalid.</p>}{current.assessment.risk_reasons.map((reason) => <p key={reason} className="mt-2 flex gap-2 text-xs text-amber-900"><AlertCircle className="h-4 w-4 shrink-0" />{reason}</p>)}<div className="mt-4 flex flex-wrap gap-2">{['verification', 'checklist', 'missing', 'comparison'].map((kind) => <button key={kind} onClick={() => downloadReport(kind)} className="inline-flex items-center gap-1 rounded border border-stonegrey-300 px-2.5 py-1.5 text-xs"><Download className="h-3.5 w-3.5" />{kind}</button>)}</div></div>
      </section>
      <section className="rounded-xl border border-stonegrey-300 bg-white p-4"><h2 className="font-semibold text-harbor-900">HS Code reference check</h2><p className="mt-1 text-xs text-harbor-600">The maintained local catalog is a screening reference, not an official Customs authority database or clearance decision.</p><div className="mt-2 flex gap-2"><input value={hsQuery} onChange={(e) => setHsQuery(e.target.value)} placeholder="Search a code or cargo description" className="min-w-0 flex-1 rounded border border-stonegrey-300 px-3 py-2 text-sm" /><button onClick={searchHs} className="inline-flex items-center gap-2 rounded bg-harbor-800 px-3 py-2 text-sm text-white"><Search className="h-4 w-4" />Search</button></div>{current.assessment.hs_evidence && <p className="mt-2 text-xs text-harbor-600">Current code check: {String(current.assessment.hs_evidence.evidence || 'No evidence available')} Source: {String(current.assessment.hs_evidence.source || 'Unavailable')}</p>}<div className="mt-2 grid gap-2 sm:grid-cols-2">{hsResults.map((item) => <div key={item.hs_code} className="rounded border border-stonegrey-200 p-3 text-xs"><b>{item.hs_code} · {item.category}</b><p className="mt-1">{item.description}</p><p className="mt-1 text-harbor-500">Source: {item.source}{item.restricted_flag ? ` · Restriction screen: ${item.restriction_note || 'Admin review required'}` : ''}</p></div>)}</div></section>
      <section className="rounded-xl border border-stonegrey-300 bg-white p-4"><h2 className="font-semibold text-harbor-900">Shipment documents</h2><p className="mt-1 text-xs text-harbor-500">Each category uploads independently. PDF, JPG, JPEG or PNG · up to 10 MB each. New uploads are drafts until submitted for review.</p><div className="mt-4 grid gap-3 md:grid-cols-2 xl:grid-cols-3">{documentCards.map((card) => {
        const doc = current.documents.filter((item) => item.document_type === card.type && item.is_latest).sort((a, b) => b.version_number - a.version_number)[0];
        const draft = doc?.review_status === 'APPROVED' ? current.documents.filter((item) => item.document_type === card.type && !item.is_latest && !item.is_submitted && item.parent_document_id === doc.id).sort((a, b) => b.version_number - a.version_number)[0] : undefined;
        const required = current.assessment.required_documents.includes(card.type);
        return <DocumentUploadCard key={card.type} documentType={card.title || card.type} description={card.description} required={required} currentDocument={doc} draftDocument={draft} uploadProgress={uploadProgress[card.type]} disabled={busy || Boolean(uploadingTypes[card.type])} onUpload={uploadDocument} onPreview={previewDocument} />;
      })}</div>
        {current.documents.length > 0 && <details className="mt-4 rounded-lg border border-stonegrey-200"><summary className="cursor-pointer px-3 py-2 text-sm font-semibold text-harbor-800">Document history and validation details ({current.documents.length})</summary><div className="space-y-2 p-3">{current.documents.map((doc) => <div key={doc.id} className="rounded-lg border border-stonegrey-200 p-3"><div className="flex flex-wrap items-center justify-between gap-2"><div className="text-sm font-semibold text-harbor-900"><FileCheck2 className="mr-1 inline h-4 w-4 text-seagreen-700" />{doc.document_type} · Version {doc.version_number}{doc.is_latest ? ' · current' : ' · previous version'}</div><div className="flex gap-2"><button onClick={() => previewDocument(doc)} className="rounded border border-stonegrey-300 px-2 py-1 text-xs">Preview</button>{!doc.is_submitted && <button onClick={() => deleteDraft(doc)} aria-label={`Delete ${doc.original_filename}`} className="rounded border border-stonegrey-300 p-1.5"><Trash2 className="h-4 w-4" /></button>}</div></div><p className="mt-1 text-xs text-harbor-600">{doc.original_filename} · {documentStatusLabel(doc)} · {doc.is_submitted ? ('submitted ' + (doc.submitted_at ? new Date(doc.submitted_at).toLocaleString() : '')) : 'not submitted'}</p>{doc.processing_status === 'UNAVAILABLE' && <p className="mt-1 text-xs text-amber-800">Text extraction unavailable; admin review status remains {documentStatusLabel(doc).toLowerCase()}.</p>}{Object.entries(doc.extraction_results || {}).map(([field, result]) => <p key={field} className="mt-1 text-[10px] text-harbor-600">{field}: {String(result.value)} · {result.extraction_status} · confidence {result.confidence === null ? 'not provided' : result.confidence} · {result.validation_result.status}</p>)}{doc.verification_result?.warnings?.map((warning) => <p key={warning} className="mt-1 text-xs text-amber-800">{warning}</p>)}{doc.admin_comments && <p className="mt-1 text-xs text-rose-700">Correction instructions: {doc.admin_comments}</p>}</div>)}</div></details>}
        <button onClick={submitDocuments} disabled={busy || pendingDocumentDrafts.length === 0} className="mt-4 inline-flex items-center gap-2 rounded-lg bg-seagreen-700 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"><CheckCircle2 className="h-4 w-4" />Submit new documents for review</button>
      </section>
      {current.assessment.admin_decision === 'CORRECTION_REQUIRED' && <section className="rounded-xl border border-rose-300 bg-rose-50 p-4"><h2 className="font-semibold text-rose-900">Corrections requested by Customs review</h2><p className="mt-1 text-sm text-rose-900">Shipment {current.shipment.id} · requested {current.assessment.updated_at ? new Date(current.assessment.updated_at).toLocaleString() : 'recently'}</p>{current.assessment.correction_requirements.map((item, index) => <p key={`${item.type}-${item.value}-${index}`} className="mt-2 text-sm text-rose-900">• {item.label}</p>)}{current.assessment.correction_instructions && <p className="mt-2 text-sm text-rose-900">Instructions: {current.assessment.correction_instructions}</p>}<button onClick={() => void resubmitApplication()} disabled={busy || Object.values(uploadingTypes).some(Boolean) || unresolvedCorrectionFields.length > 0 || unresolvedCorrectionDocuments.length > 0 || pendingDocumentDrafts.length > 0} className="mt-3 rounded bg-rose-800 px-3 py-2 text-xs font-semibold text-white disabled:opacity-50">Resubmit corrected information</button></section>}{current.assessment.missing_documents.length > 0 && <section className="rounded-xl border border-amber-300 bg-amber-50 p-4"><h2 className="font-semibold text-amber-900">Required documents still needed</h2><ul className="mt-2 list-disc pl-5 text-sm text-amber-900">{current.assessment.missing_documents.map((x) => <li key={x}>{x}</li>)}</ul></section>}
      {current.assessment.discrepancies.map((item, index) => <section key={`${item.field}-${index}`} className="rounded-xl border border-rose-200 bg-rose-50 p-4"><h2 className="font-semibold text-rose-900">Mismatch: {item.field}</h2><p className="mt-1 text-sm">{item.explanation}</p><p className="mt-1 text-xs">Values: {JSON.stringify(item.values)} · Recommended correction: {item.recommended_correction}</p></section>)}
      <section className="rounded-xl border border-stonegrey-300 bg-white p-4"><h2 className="font-semibold text-harbor-900">Customs correction and submission history</h2>{history.length ? <ol className="mt-3 space-y-3">{history.map((item) => <li key={item.id} className="border-l-2 border-stonegrey-300 pl-3 text-xs"><b>{item.action.replace(/_/g, ' ')}</b><span className="ml-2 text-harbor-500">{new Date(item.created_at).toLocaleString()} · {item.actor_role || 'system'}</span>{item.current && <pre className="mt-1 whitespace-pre-wrap text-[10px]">{JSON.stringify(item.current, null, 2)}</pre>}{item.previous && <details className="mt-1"><summary className="cursor-pointer">Previous values</summary><pre className="whitespace-pre-wrap text-[10px]">{JSON.stringify(item.previous, null, 2)}</pre></details>}{item.notes && <p className="mt-1 text-rose-700">Admin comments: {item.notes}</p>}</li>)}</ol> : <p className="mt-2 text-xs text-harbor-500">No Customs audit events recorded.</p>}</section>
    </>}
    {preview && <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-3" role="dialog" aria-modal="true" aria-label={`Preview ${preview.name}`}><div className="flex h-[90vh] w-full max-w-5xl flex-col rounded-xl bg-white p-3"><div className="flex items-center justify-between border-b pb-2"><b className="text-sm">Original: {preview.name}</b><button onClick={() => { URL.revokeObjectURL(preview.url); setPreview(null); }} className="rounded border px-3 py-1 text-sm">Close</button></div>{preview.type.startsWith('image/') ? <img src={preview.url} alt={preview.name} className="min-h-0 flex-1 object-contain" /> : <iframe title={`Original document ${preview.name}`} src={preview.url} className="min-h-0 flex-1" />}</div></div>}
  </div>;
};
