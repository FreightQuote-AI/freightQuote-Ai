import React, { useEffect, useState } from 'react';
import api from '../../services/api';

type Thresholds = { wind_moderate_kmh: number; wind_high_kmh: number; wind_critical_kmh: number; wave_moderate_m: number; wave_high_m: number; wave_critical_m: number; precip_moderate_mm: number; precip_high_mm: number; visibility_low_m: number; freshness_minutes: number };
type Assessment = { assessment_id: string; origin: { location: { name: string }; freshness_status: string }; destination: { location: { name: string }; freshness_status: string }; risk: { level: string } };
type SyncLog = { id: string; created_at: string; status: string; endpoint_type: string; origin?: string | null; destination?: string | null; latency_ms?: number | null; error_message?: string | null };
type Dashboard = { monitored_shipments: number; high_risk_shipments: number; assessments: Assessment[]; provider_status: { last_status: string; failures_24h: number; last_successful_sync?: string | null }; sync_history: SyncLog[] };
const detail = (error: unknown, fallback: string) => { const response = error as { response?: { data?: { detail?: unknown } } }; return typeof response?.response?.data?.detail === 'string' ? response.response.data.detail : fallback; };

export const WeatherMonitoringPage: React.FC = () => {
  const [dashboard, setDashboard] = useState<Dashboard | null>(null);
  const [thresholds, setThresholds] = useState<Thresholds | null>(null);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState(false);
  useEffect(() => {
    let active = true;
    const timer = window.setTimeout(() => {
      void Promise.all([api.get('/weather/admin/dashboard'), api.get('/weather/admin/thresholds')])
        .then(([d, t]) => { if (active) { setDashboard(d.data as Dashboard); setThresholds(t.data as Thresholds); } })
        .catch((e: unknown) => { if (active) setError(detail(e, 'Weather monitoring data could not be loaded.')); });
    }, 0);
    return () => { active = false; window.clearTimeout(timer); };
  }, []);
  const save = async (event: React.FormEvent) => {
    event.preventDefault(); if (!thresholds) return;
    try { const response = await api.put('/weather/admin/thresholds', thresholds); setThresholds(response.data as Thresholds); setSaved(true); window.setTimeout(() => setSaved(false), 2500); }
    catch (e: unknown) { setError(detail(e, 'Thresholds could not be saved.')); }
  };
  const update = (key: keyof Thresholds, value: string) => setThresholds((current) => current ? { ...current, [key]: Number(value) } : current);
  return <div className="mx-auto max-w-7xl space-y-5 p-5">
    <header><p className="text-xs font-bold uppercase tracking-widest text-seagreen-700">Weather provider operations</p><h1 className="mt-1 text-2xl font-bold text-harbor-900">Weather monitoring</h1><p className="mt-1 text-sm text-harbor-600">Review provider freshness and tune risk thresholds applied to route assessments.</p></header>
    {error && <div role="alert" className="rounded border border-rose-300 bg-rose-50 p-3 text-sm text-rose-800">{error}</div>}
    {dashboard && <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4"><div className="rounded-xl border bg-white p-4"><span className="text-xs">Monitored shipments</span><b className="mt-1 block text-2xl">{dashboard.monitored_shipments}</b></div><div className="rounded-xl border bg-white p-4"><span className="text-xs">High or critical risk</span><b className="mt-1 block text-2xl">{dashboard.high_risk_shipments}</b></div><div className="rounded-xl border bg-white p-4"><span className="text-xs">Provider status</span><b className="mt-1 block text-lg">{dashboard.provider_status?.last_status || 'No sync recorded'}</b><span className="text-[10px]">Last successful sync: {dashboard.provider_status?.last_successful_sync ? new Date(dashboard.provider_status.last_successful_sync).toLocaleString() : 'None recorded'}</span></div><div className="rounded-xl border bg-white p-4"><span className="text-xs">Provider failures in 24 hours</span><b className="mt-1 block text-2xl">{dashboard.provider_status?.failures_24h ?? 0}</b></div></div>}
    {thresholds && <form onSubmit={(event) => void save(event)} className="rounded-xl border border-stonegrey-300 bg-white p-4"><h2 className="font-semibold">Risk thresholds</h2><div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{(Object.keys(thresholds) as Array<keyof Thresholds>).map((key) => <label key={key} className="text-xs text-harbor-700">{key.replace(/_/g, ' ')}<input type="number" step="any" value={thresholds[key]} onChange={(event) => update(key, event.target.value)} className="mt-1 w-full rounded border px-3 py-2 text-sm" /></label>)}</div><button className="mt-4 rounded bg-harbor-800 px-4 py-2 text-sm font-semibold text-white">Save thresholds</button>{saved && <span role="status" className="ml-3 text-sm text-seagreen-700">Saved</span>}</form>}
    {dashboard?.assessments && <section className="rounded-xl border bg-white p-4"><h2 className="font-semibold">Recent route assessments</h2><div className="mt-2 divide-y">{dashboard.assessments.slice(0, 20).map((row) => <div key={row.assessment_id} className="py-2 text-sm">{row.origin.location.name} → {row.destination.location.name} · {row.risk.level} · {row.origin.freshness_status} / {row.destination.freshness_status}</div>)}</div></section>}
    {dashboard?.sync_history && <section className="rounded-xl border bg-white p-4"><h2 className="font-semibold">Synchronization history</h2><div className="mt-2 divide-y">{dashboard.sync_history.slice(0, 20).map((row) => <div key={row.id} className="py-2 text-xs">{row.created_at} · {row.status} · {row.endpoint_type} · {row.origin || 'route'} → {row.destination || ''} · {row.error_message || `${row.latency_ms ?? '—'} ms`}</div>)}</div></section>}
  </div>;
};
