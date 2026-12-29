import React, { useCallback, useEffect, useState } from 'react';
import api from '../../services/api';
import { useLocation } from 'react-router-dom';
import { DocumentReviewModal, type ReviewDocument } from './DocumentReviewModal';
import { AdminDecisionNotesModal, type AdminDecisionContext } from './AdminDecisionNotesModal';

type Row = { shipment: { id: string; origin: string; destination: string; origin_country?: string | null; destination_country?: string; customer_id: string; customer_name?: string; customer_email?: string }; assessment: { verification_status: string; risk_level: string; clearance_readiness: string; admin_decision: string; hs_verification_status: string; missing_documents: string[]; missing_fields: string[]; risk_reasons: string[] }; documents: { id: string; document_type: string; original_filename: string; review_status: string; is_submitted: boolean }[] };
type Dashboard = { total_shipments: number; legacy_incomplete_shipments: number; not_submitted_applications: number; submitted_customs_applications: number; pending_reviews: number; verified_shipments: number; warning_shipments: number; high_risk_shipments: number; documents_awaiting_review: number; verified_documents: number; documents_requiring_correction: number; correction_required_applications: number; escalated_hs_classifications: number; internally_approved_shipments: number; shipments: Row[] };
type Tab = 'overview' | 'documents' | 'hs-codes' | 'rules';
type AdminDocument = ReviewDocument & { customer_id: string; is_latest: boolean; processing_status: string; is_submitted: boolean; submitted_at?: string | null; extraction_results?: Record<string, { value: unknown; extraction_status: string; confidence: number | null; validation_result: { status: string; message?: string }; review_status: string }> };
type CustomsHistoryItem = { id: string; action: string; actor_email?: string | null; actor_role?: string | null; previous?: Record<string, unknown> | null; current?: Record<string, unknown> | null; notes?: string | null; document_id?: string | null; created_at: string };
type HsEntry = { hs_code: string; description: string; category: string; source: string; restricted_flag: boolean };
type CustomsRuleRow = { id: string; rule_code: string; title: string; version_number: number; is_active: boolean; description?: string; destination_country?: string; cargo_type?: string; mandatory_documents_json?: string[] };
const errorText = (error: unknown, fallback: string) => { const response = error as { response?: { data?: { detail?: unknown } } }; return typeof response?.response?.data?.detail === 'string' ? response.response.data.detail : fallback; };

export const CustomsAdminPage: React.FC = () => {
  const location = useLocation();
  const tab: Tab = location.pathname.endsWith('/documents') ? 'documents' : location.pathname.endsWith('/hs-codes') ? 'hs-codes' : location.pathname.endsWith('/rules') ? 'rules' : 'overview';
  const [data, setData] = useState<Dashboard | null>(null);
  const [docs, setDocs] = useState<AdminDocument[]>([]);
  const [codes, setCodes] = useState<HsEntry[]>([]);
  const [rules, setRules] = useState<CustomsRuleRow[]>([]);
  const [expandedShipmentId, setExpandedShipmentId] = useState<string | null>(null);
  const [history, setHistory] = useState<CustomsHistoryItem[]>([]);
  const [versions, setVersions] = useState<AdminDocument[]>([]);
  const [query, setQuery] = useState('');
  const [error, setError] = useState('');
  const [reviewingDocument, setReviewingDocument] = useState<AdminDocument | null>(null);
  const [pendingDecision, setPendingDecision] = useState<{ shipmentId: string; kind: 'decision' | 'hs-decision'; value: string; context: AdminDecisionContext } | null>(null);
  const load = useCallback(async () => {
    try {
      setError('');
      const [dash, documents] = await Promise.all([api.get('/customs/admin/dashboard'), api.get('/documents/admin?review_status=PENDING')]);
      setData(dash.data as Dashboard); setDocs((documents.data as AdminDocument[]).filter((d) => d.is_submitted));
      if (tab === 'hs-codes') setCodes((await api.get('/customs/admin/hs-codes')).data as HsEntry[]);
      if (tab === 'rules') setRules((await api.get('/customs/admin/rules')).data as CustomsRuleRow[]);
    } catch (e: unknown) { setError(errorText(e, 'Customs admin data could not be loaded.')); }
  }, [tab]);
  useEffect(() => { const timer = window.setTimeout(() => { void load(); }, 0); return () => window.clearTimeout(timer); }, [load]);
  const decision = (shipmentId: string, kind: 'decision' | 'hs-decision', value: string) => {
    const shipment = data?.shipments.find((row) => row.shipment.id === shipmentId)?.shipment;
    setPendingDecision({ shipmentId, kind, value, context: {
      shipmentId, route: `${shipment?.origin || 'Unknown origin'} → ${shipment?.destination || 'Unknown destination'}`,
      customer: shipment?.customer_name || shipment?.customer_email,
      action: `${kind === 'hs-decision' ? 'HS classification' : 'Internal readiness'} · ${value.replace(/_/g, ' ')}`,
    } });
  };
  const submitDecision = async (notes: string) => {
    if (!pendingDecision) return;
    const { shipmentId, kind, value } = pendingDecision;
    try {
      await api.post(`/customs/admin/shipments/${shipmentId}/${kind}?decision=${encodeURIComponent(value)}&notes=${encodeURIComponent(notes)}`);
      setPendingDecision(null);
      await load();
    } catch (e: unknown) {
      throw Object.assign(new Error(errorText(e, 'The decision could not be saved.')), { cause: e });
    }
  };
  const requestCorrection = async (shipmentId: string) => { const missingDocuments = (window.prompt('Exact missing document names, separated by commas') || '').split(',').map((x) => x.trim()).filter(Boolean); const incorrectFields = (window.prompt('Exact incorrect fields, separated by commas') || '').split(',').map((x) => x.trim()).filter(Boolean); const instructions = window.prompt('Instructions for the customer') || ''; if (!missingDocuments.length && !incorrectFields.length && instructions.trim().length < 3) return; try { await api.post(`/customs/admin/shipments/${shipmentId}/correction-request`, { missing_documents: missingDocuments, incorrect_fields: incorrectFields, instructions }); await load(); } catch (e: unknown) { setError(errorText(e, 'Correction request failed.')); } };
  const download = async (id: string) => { const res = await api.get(`/customs/admin/shipments/${id}/report?kind=internal`, { responseType: 'blob' }); const url = URL.createObjectURL(res.data); const a = document.createElement('a'); a.href = url; a.download = `customs-internal-${id}.pdf`; a.click(); URL.revokeObjectURL(url); };
  const searchCodes = async () => setCodes((await api.get(`/customs/admin/hs-codes${query ? `?q=${encodeURIComponent(query)}` : ''}`)).data);
  const submitDocumentReview = async (decision: 'APPROVED' | 'NEEDS_CORRECTION' | 'REJECTED', correctionInstructions: string, internalNotes: string) => {
    if (!reviewingDocument) return;
    const form = new FormData();
    form.append('review_status', decision);
    form.append('comments', correctionInstructions);
    form.append('internal_review_notes', internalNotes);
    try {
      const response = await api.post(`/documents/admin/${reviewingDocument.id}/review`, form, { headers: { 'Content-Type': 'multipart/form-data' } });
      setReviewingDocument(null);
      setError('');
      setDocs((items) => items.map((item) => item.id === reviewingDocument.id ? { ...item, review_status: response.data.review_status, processing_status: response.data.processing_status } : item));
      await load();
    } catch (e: unknown) {
      const detail = errorText(e, 'Document review could not be saved.');
      throw Object.assign(new Error(detail), { cause: e });
    }
  };
  const toggleHistory = async (shipmentId: string) => {
    if (expandedShipmentId === shipmentId) { setExpandedShipmentId(null); return; }
    try {
      const [trail, documents] = await Promise.all([
        api.get(`/customs/admin/shipments/${shipmentId}/history`),
        api.get(`/documents/admin?shipment_id=${encodeURIComponent(shipmentId)}`),
      ]);
      setHistory(trail.data.history || []); setVersions(documents.data as AdminDocument[]); setExpandedShipmentId(shipmentId);
    } catch (e: unknown) { setError(errorText(e, 'Customs history could not be loaded.')); }
  };
  return <div className="mx-auto max-w-7xl space-y-5 p-5">
    <header><p className="text-xs font-bold uppercase tracking-widest text-seagreen-700">Compliance operations</p><h1 className="mt-1 text-2xl font-bold text-harbor-900">Customs administration</h1><p className="mt-1 text-sm text-harbor-600">Review submitted documents and HS classifications, maintain internal rules, and record clearance readiness decisions.</p></header>
    {error && <div role="alert" className="rounded border border-rose-300 bg-rose-50 p-3 text-sm text-rose-800">{error}</div>}
    {tab === 'overview' && data && <><div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{[['Total shipments', data.total_shipments], ['Legacy incomplete', data.legacy_incomplete_shipments], ['Not submitted applications', data.not_submitted_applications], ['Submitted applications', data.submitted_customs_applications], ['Pending shipment reviews', data.pending_reviews], ['Documents awaiting review', data.documents_awaiting_review], ['Verified documents', data.verified_documents], ['Documents requiring correction', data.documents_requiring_correction], ['Applications correction required', data.correction_required_applications], ['Verified shipments', data.verified_shipments], ['Warning risk', data.warning_shipments], ['High risk', data.high_risk_shipments], ['HS escalations', data.escalated_hs_classifications], ['Internal readiness approved', data.internally_approved_shipments]].map(([label, count]) => <div key={String(label)} className="rounded-xl border border-stonegrey-300 bg-white p-4"><p className="text-xs text-harbor-500">{label}</p><b className="mt-1 block text-2xl text-harbor-900">{count}</b></div>)}</div><section className="overflow-hidden rounded-xl border border-stonegrey-300 bg-white"><h2 className="border-b border-stonegrey-200 p-4 font-semibold">Shipment review queue</h2>{data.shipments.map((row) => <article key={row.shipment.id} className="border-b border-stonegrey-200 p-4 last:border-0"><div className="flex flex-wrap items-center justify-between gap-3"><div><b>{row.shipment.origin} → {row.shipment.destination}</b><p className="text-xs text-harbor-500">{row.shipment.id} · {row.shipment.destination_country || 'Destination country not entered'}</p><p className="mt-1 text-xs">{row.assessment.verification_status} · {row.assessment.risk_level} risk · HS {row.assessment.hs_verification_status}</p></div><div className="flex flex-wrap gap-2"><button onClick={() => void decision(row.shipment.id, 'hs-decision', 'VERIFIED')} className="rounded border px-2 py-1 text-xs">Verify HS</button><button onClick={() => void decision(row.shipment.id, 'hs-decision', 'ESCALATED')} className="rounded border px-2 py-1 text-xs">Escalate HS</button><button onClick={() => void decision(row.shipment.id, 'decision', 'APPROVED')} className="rounded bg-seagreen-700 px-2 py-1 text-xs text-white">Approve readiness</button><button onClick={() => void requestCorrection(row.shipment.id)} className="rounded border px-2 py-1 text-xs">Request correction</button><button onClick={() => void download(row.shipment.id)} className="rounded border px-2 py-1 text-xs">Internal PDF</button><button onClick={() => void toggleHistory(row.shipment.id)} className="rounded border px-2 py-1 text-xs">{expandedShipmentId === row.shipment.id ? 'Close history' : 'Correction / document history'}</button></div></div>{row.assessment.risk_reasons.map((reason) => <p key={reason} className="mt-2 text-xs text-amber-800">{reason}</p>)}{expandedShipmentId === row.shipment.id && <div className="mt-4 grid gap-4 lg:grid-cols-2"><section><h3 className="font-semibold text-sm">Field and review audit trail</h3>{history.map((item) => <details key={item.id} className="mt-2 rounded border p-2 text-xs"><summary className="cursor-pointer font-semibold">{item.action.replace(/_/g, ' ')} · {new Date(item.created_at).toLocaleString()} · {item.actor_email || item.actor_role || 'System'}</summary>{item.previous && <pre className="mt-2 whitespace-pre-wrap">Previous: {JSON.stringify(item.previous, null, 2)}</pre>}{item.current && <pre className="mt-2 whitespace-pre-wrap">Current: {JSON.stringify(item.current, null, 2)}</pre>}{item.notes && <p className="mt-2">Comments: {item.notes}</p>}</details>)}</section><section><h3 className="font-semibold text-sm">Document version history and extraction</h3>{versions.map((doc) => <div key={doc.id} className="mt-2 rounded border p-2 text-xs"><b>{doc.document_type} v{doc.version_number} {doc.is_latest ? '(current)' : '(previous)'}</b><p>{doc.original_filename} · {doc.review_status} · {doc.processing_status} · {doc.is_submitted ? ('submitted ' + (doc.submitted_at ? new Date(doc.submitted_at).toLocaleString() : '')) : 'draft'}</p>{Object.entries(doc.extraction_results || {}).map(([field, result]) => <p key={field}>{field}: {String(result.value)} · {result.extraction_status} · confidence {result.confidence === null ? 'not provided' : result.confidence} · {result.validation_result.status} · {result.review_status}</p>)}</div>)}</section></div>}</article>)}</section></>}
    {tab === 'documents' && <section className="overflow-hidden rounded-xl border border-stonegrey-300 bg-white"><h2 className="border-b p-4 font-semibold">Submitted document review</h2>{docs.length ? docs.map((d) => <article key={d.id} className="flex flex-wrap items-center justify-between gap-3 border-b p-4"><div><b>{d.document_type}</b><p className="text-xs text-harbor-500">{d.original_filename} · Version {d.version_number} · {d.review_status}</p><p className="text-xs">Shipment {d.shipment_id} · Customer {d.customer_email || d.customer_id}</p>{d.processing_status === 'UNAVAILABLE' && <p className="mt-1 text-xs text-amber-800">Text extraction unavailable. The document still requires an administrator review.</p>}</div><div className="flex gap-2"><button onClick={() => window.open(`/api/v1/documents/admin/${d.id}/file`, '_blank', 'noopener')} className="rounded border px-3 py-1.5 text-xs">Open file</button><button onClick={() => setReviewingDocument(d)} className="rounded bg-harbor-900 px-3 py-1.5 text-xs font-semibold text-white">Review</button></div></article>) : <p className="p-4 text-sm text-harbor-500">No submitted documents need review.</p>}</section>}
    {reviewingDocument && <DocumentReviewModal document={{ ...reviewingDocument, customer_name: data?.shipments.find((row) => row.shipment.id === reviewingDocument.shipment_id)?.shipment.customer_name }} onClose={() => setReviewingDocument(null)} onSubmit={submitDocumentReview} />}
    {pendingDecision && <AdminDecisionNotesModal context={pendingDecision.context} onClose={() => setPendingDecision(null)} onSubmit={submitDecision} />}
    {tab === 'hs-codes' && <section className="rounded-xl border border-stonegrey-300 bg-white p-4"><h2 className="font-semibold">Maintained HS reference catalog</h2><p className="mb-3 mt-1 text-xs text-harbor-500">Catalog text supports screening only. Classification decisions still require an authorized human reviewer.</p><form className="mb-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); void searchCodes(); }}><input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search code or description" className="min-w-0 flex-1 rounded border px-3 py-2 text-sm" /><button className="rounded bg-harbor-800 px-3 text-sm text-white">Search</button></form><div className="divide-y">{codes.map((x) => <div key={x.hs_code} className="py-3 text-sm"><b>{x.hs_code} · {x.description}</b><p className="text-xs text-harbor-500">{x.category} · source: {x.source}{x.restricted_flag ? ' · restricted screening entry' : ''}</p></div>)}</div></section>}
    {tab === 'rules' && <section className="rounded-xl border border-stonegrey-300 bg-white p-4"><h2 className="font-semibold">Customs rules and versions</h2><p className="mt-1 text-xs text-harbor-500">Rules drive internal document checklists. Keep country or cargo specific rules grounded in reviewed requirements.</p><div className="mt-3 divide-y">{rules.map((r) => <div key={r.id} className="py-3"><div className="flex justify-between gap-2"><b>{r.rule_code} · {r.title}</b><span className="text-xs">v{r.version_number} · {r.is_active ? 'active' : 'inactive'}</span></div><p className="mt-1 text-xs">{r.description}</p><p className="mt-1 text-xs text-harbor-500">Destination: {r.destination_country || 'Any'} · Cargo: {r.cargo_type || 'Any'} · Required docs: {(r.mandatory_documents_json || []).join(', ')}</p></div>)}</div></section>}
  </div>;
};
