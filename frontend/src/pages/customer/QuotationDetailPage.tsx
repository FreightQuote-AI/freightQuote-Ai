import React, { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import api from '../../services/api';
import type { Quotation } from '../../types';
import { Card } from '../../components/common/Card';
import { Button } from '../../components/common/Button';
import { Badge } from '../../components/common/Badge';
import { SharedMaritimeRouteMap } from '../../components/route_agent/SharedMaritimeRouteMap';

export const QuotationDetailPage: React.FC = () => {
  const { quotationId = '' } = useParams();
  const [quote, setQuote] = useState<Quotation | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let alive = true;
    api.get(`/customer/quotations/${quotationId}`).then((response) => {
      if (alive) setQuote(response.data);
    }).catch(() => {
      if (alive) setError('This quotation could not be loaded or is not available to this account.');
    });
    return () => { alive = false; };
  }, [quotationId]);

  const decide = async (decision: 'accept' | 'reject') => {
    if (!quote) return;
    const reason = decision === 'reject' ? window.prompt('Optional rejection reason') : undefined;
    if (reason === null) return;
    setBusy(true);
    try {
      const response = await api.post(`/customer/quotations/${quote.id}/${decision}`, decision === 'reject' ? { reason } : undefined);
      setQuote((current) => current ? { ...current, ...response.data } : response.data);
    } catch {
      setError('The quotation decision could not be saved. Please retry.');
    } finally {
      setBusy(false);
    }
  };

  const downloadPdf = async () => {
    if (!quote) return;
    setBusy(true);
    try {
      const response = await api.get(`/quotations/${quote.id}/pdf`, { responseType: 'blob' });
      const url = URL.createObjectURL(new Blob([response.data], { type: 'application/pdf' }));
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = `FreightQuote_${quote.quote_number}.pdf`;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch {
      setError('The quotation PDF could not be downloaded. Please retry.');
    } finally {
      setBusy(false);
    }
  };

  if (error && !quote) return <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-rose-800">{error}</div>;
  if (!quote) return <div role="status" className="p-8 text-center text-sm text-harbor-500">Loading quotation…</div>;
  const canDecide = quote.status === 'GENERATED' || quote.status === 'ISSUED';
  const weather = quote.weather_snapshot;

  return <div className="space-y-5">
    <header className="border-b border-stonegrey-300 pb-4"><Link className="text-sm text-harbor-600 underline" to="/customer/quotations">Back to quotations</Link><div className="mt-3 flex flex-wrap items-start justify-between gap-3"><div><p className="text-xs font-bold uppercase tracking-widest text-brass-700">Quotation detail</p><h1 className="mt-1 text-2xl font-bold text-harbor-900">{quote.quote_number}</h1><p className="mt-1 text-sm text-harbor-600">Shipment {quote.shipment_id} · issued {new Date(quote.created_at).toLocaleString()}</p></div><Badge variant="success">{quote.status}</Badge></div></header>
    {error && <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{error}</div>}
    <div className="grid gap-4 lg:grid-cols-2">
      <Card title="Shipment and commercial terms" subtitle={`${quote.origin || 'Origin unavailable'}${quote.origin_country ? `, ${quote.origin_country}` : ''} → ${quote.destination || 'Destination unavailable'}${quote.destination_country ? `, ${quote.destination_country}` : ''}`}>
        <dl className="grid grid-cols-2 gap-3 text-sm"><dt className="text-harbor-500">Cargo</dt><dd>{quote.cargo_type || 'Not recorded'}{quote.cargo_description ? ` · ${quote.cargo_description}` : ''}</dd><dt className="text-harbor-500">Container quantity</dt><dd>{quote.container_quantity} × {quote.container_type || 'container'}</dd><dt className="text-harbor-500">Cargo weight</dt><dd>{quote.cargo_weight_kg == null ? 'Not recorded' : `${quote.cargo_weight_kg.toLocaleString()} kg`}</dd><dt className="text-harbor-500">Final selling price</dt><dd className="font-semibold text-seagreen-700">{quote.display_currency || quote.currency} {(quote.converted_amount ?? quote.estimated_total_usd).toLocaleString(undefined, { minimumFractionDigits: 2 })}</dd><dt className="text-harbor-500">Validity</dt><dd>{quote.valid_until ? new Date(quote.valid_until).toLocaleString() : 'Not configured'}</dd></dl>
        <p className="mt-3 text-xs text-harbor-600">Pricing source: {quote.pricing_provenance === 'VERIFIED_TARIFF' ? 'verified tariff dataset' : quote.pricing_provenance === 'REFERENCE_ESTIMATE' ? 'reference estimate; not a live carrier quote' : 'not recorded for this historical quotation'}.</p>
        <div className="mt-4 flex flex-wrap gap-2"><Button variant="secondary" loading={busy} onClick={() => void downloadPdf()}>Download quotation PDF</Button>{canDecide && <><Button variant="primary" loading={busy} onClick={() => void decide('accept')}>Accept quotation</Button><Button variant="danger" loading={busy} onClick={() => void decide('reject')}>Reject</Button></>}</div>
      </Card>
      <Card title="Weather screening" subtitle="Historical quote-time snapshot">
        <p className="text-sm font-semibold text-harbor-900">{(quote.weather_status || 'WEATHER_ASSESSMENT_PENDING').replace(/_/g, ' ')}</p>
        {weather ? <div className="mt-2 space-y-1 text-sm text-harbor-700"><p>Risk: {String(weather.risk_level || 'Unavailable')}</p><p>Source: {String(weather.source || 'Not recorded')}</p><p>Assessed: {String(weather.assessed_at || 'Not recorded')}</p>{Array.isArray(weather.risk_reasons) && weather.risk_reasons.map((reason) => <p key={String(reason)} className="text-xs">• {String(reason)}</p>)}</div> : <p className="mt-2 text-sm text-harbor-600">No weather snapshot was available when this quotation was created. No forecast has been substituted.</p>}
      </Card>
    </div>
    {!quote.shipment_snapshot_available && <p className="rounded border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">This historical quotation has no saved shipment detail snapshot. Shipment details shown here may reflect the current shipment record.</p>}
    <SharedMaritimeRouteMap snapshot={quote.route_snapshot} initiallyOpen />
    <p className="text-xs text-harbor-500">Pricing is shown as the customer selling price. Internal transportation costs, profit, and margin are not available in this customer view.</p>
  </div>;
};
