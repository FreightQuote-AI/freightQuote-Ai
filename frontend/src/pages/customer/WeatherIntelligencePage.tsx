import React, { useEffect, useMemo, useState } from 'react';
import { AlertTriangle, CloudSun, Download, RefreshCw, Waves } from 'lucide-react';
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import api from '../../services/api';
import { WeatherRouteMap, WeatherPoint } from '../../components/route_agent/WeatherRouteMap';

type Shipment = { id: string; origin: string; destination: string; status: string };
type Conditions = { wind_speed_kmh?: number | null; wind_gusts_kmh?: number | null; wind_direction_degrees?: number | null; wave_height_m?: number | null; wave_direction_degrees?: number | null; wave_period_s?: number | null; precipitation_mm?: number | null; temperature_c?: number | null; visibility_m?: number | null; timeline?: Array<Record<string, string | number | null>>; unavailable?: string[] };
type WeatherLocation = { location: WeatherPoint['location']; observations?: Conditions | null; forecast?: Conditions | null; marine?: Conditions | null; freshness_status: string; provider: string; retrieved_at: string; risk?: { level: string; score: number; reasons: string[] } | null; warnings: string[] };
type Report = { assessment_id: string; route_id?: string | null; origin: WeatherLocation; destination: WeatherLocation; segments: WeatherLocation[]; route_limitations: string[]; risk: { level: string; score: number; reasons: string[]; limitations: string[] }; provider_updated_at?: string };

const riskStyle: Record<string, string> = { low: 'bg-emerald-50 text-emerald-800 border-emerald-200', moderate: 'bg-amber-50 text-amber-800 border-amber-200', high: 'bg-orange-50 text-orange-800 border-orange-200', critical: 'bg-red-50 text-red-800 border-red-200', unknown: 'bg-slate-100 text-slate-700 border-slate-300' };
const value = (v: number | null | undefined, unit: string) => v == null ? 'Unavailable' : `${v.toLocaleString(undefined, { maximumFractionDigits: 1 })} ${unit}`;

export const WeatherIntelligencePage: React.FC = () => {
  const [shipments, setShipments] = useState<Shipment[]>([]);
  const [shipmentId, setShipmentId] = useState('');
  const [report, setReport] = useState<Report | null>(null);
  const [history, setHistory] = useState<Report[]>([]);
  const [selectedPoint, setSelectedPoint] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let alive = true;
    api.get('/customer/shipments').then((res) => {
      if (!alive) return;
      setShipments(res.data || []);
      if (res.data?.[0]) setShipmentId(res.data[0].id);
    }).catch(() => { if (alive) setError('Shipments could not be loaded.'); });
    return () => { alive = false; };
  }, []);

  const selectedShipment = shipments.find((s) => s.id === shipmentId);
  const points: WeatherPoint[] = useMemo(() => (report?.segments || []).map((s) => ({ location: s.location, risk: s.risk || undefined })), [report]);
  const timeline = useMemo(() => {
    const segment = report?.segments[selectedPoint];
    const weather = segment?.forecast?.timeline || [];
    const marine = segment?.marine?.timeline || [];
    return weather.slice(0, 72).map((item, index) => ({
      time: String(item.time || '').slice(5, 16),
      wind: item.wind_gusts_kmh ?? item.wind_speed_kmh ?? null,
      precipitation: item.precipitation_mm ?? null,
      wave: marine[index]?.wave_height_m ?? null,
    }));
  }, [report, selectedPoint]);

  const assess = async () => {
    if (!shipmentId) return;
    setLoading(true); setError('');
    try {
      const response = await api.post(`/weather/shipments/${shipmentId}/assess`);
      setReport(response.data); setSelectedPoint(0);
      const previous = await api.get(`/weather/shipments/${shipmentId}/history`);
      setHistory(previous.data || []);
    } catch (err: unknown) {
      const response = err as { response?: { data?: { detail?: unknown } } };
      const detail = response.response?.data?.detail;
      setError(typeof detail === 'string' ? detail : 'Weather provider data is currently unavailable. No values were estimated.');
    } finally { setLoading(false); }
  };

  const download = async () => {
    try {
      const res = await api.get(`/weather/shipments/${shipmentId}/report.pdf`, { responseType: 'blob' });
      const url = URL.createObjectURL(new Blob([res.data], { type: 'application/pdf' }));
      const link = document.createElement('a'); link.href = url; link.download = `weather_${shipmentId}.pdf`; link.click(); URL.revokeObjectURL(url);
    } catch { setError('No saved weather report is available to download.'); }
  };

  return <div className="space-y-5">
    <header className="border-b border-stonegrey-300 pb-4">
      <div className="flex items-center gap-2 text-brass-700 text-[11px] font-mono font-bold uppercase tracking-widest"><CloudSun className="h-4 w-4" />Voyage conditions desk</div>
      <h1 className="mt-1 text-2xl font-bold text-harbor-900">Weather Intelligence</h1>
      <p className="mt-1 text-sm text-harbor-600">Open-Meteo forecast and marine screening at verified route ports and recorded transshipment stops.</p>
    </header>
    <section className="flex flex-col gap-3 rounded-xl border border-stonegrey-300 bg-white p-4 sm:flex-row sm:items-end">
      <label className="flex-1 text-xs font-semibold text-harbor-700">Shipment
        <select aria-label="Shipment" value={shipmentId} onChange={(e) => { setShipmentId(e.target.value); setReport(null); }} className="mt-1 w-full rounded-lg border border-stonegrey-300 px-3 py-2 text-sm">
          <option value="">Select a shipment</option>{shipments.map((s) => <option key={s.id} value={s.id}>{s.origin} → {s.destination} · {s.status} · {s.id.slice(0, 8)}</option>)}
        </select>
      </label>
      <button onClick={assess} disabled={!shipmentId || loading} className="inline-flex items-center justify-center gap-2 rounded-lg bg-harbor-800 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"><RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />{loading ? 'Fetching forecast…' : 'Assess route'}</button>
      {report && <button onClick={download} className="inline-flex items-center gap-2 rounded-lg border border-stonegrey-300 px-4 py-2 text-sm font-semibold text-harbor-800"><Download className="h-4 w-4" />PDF report</button>}
    </section>
    {selectedShipment && <p className="text-xs text-harbor-500">{selectedShipment.origin} → {selectedShipment.destination} · shipment {selectedShipment.id}</p>}
    {error && <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{error}</div>}
    {!report && !loading && !error && <div className="rounded-xl border border-stonegrey-300 bg-white p-8 text-center text-sm text-harbor-500">Select a shipment and request a current forecast assessment.</div>}
    {report && <>
      <section className="grid gap-4 lg:grid-cols-[minmax(0,1.7fr)_minmax(280px,1fr)]">
        <div className="overflow-hidden rounded-xl border border-stonegrey-300 bg-white">
          <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3"><h2 className="font-semibold text-harbor-900">Verified route weather</h2><div className="flex gap-2 text-[10px] text-harbor-600"><span>🟤 Origin</span><span>🟢 Destination</span><span>Line color = segment risk</span></div></div>
          <WeatherRouteMap points={points} />
          <div className="p-3 text-xs text-harbor-500">Map positions come from verified port catalog or stored route-stop records. No vessel position is shown.</div>
        </div>
        <div className="space-y-3 rounded-xl border border-stonegrey-300 bg-white p-4">
          <div className="flex items-center justify-between"><h2 className="font-semibold text-harbor-900">Route screening</h2><span className={`rounded-full border px-2.5 py-1 text-xs font-bold uppercase ${riskStyle[report.risk.level]}`}>{report.risk.level}</span></div>
          <p className="text-xs text-harbor-500">Score {report.risk.score} · internal operational screening</p>
          <div className="space-y-2">{report.risk.reasons.map((reason) => <p key={reason} className="flex gap-2 text-sm text-harbor-700"><AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />{reason}</p>)}</div>
          <div className="border-t border-stonegrey-200 pt-3 text-xs text-harbor-500">Provider: Open-Meteo · retrieved {report.provider_updated_at ? new Date(report.provider_updated_at).toLocaleString() : 'unavailable'}<br />This is not an official maritime safety classification.</div>
        </div>
      </section>
      <section className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">{report.segments.map((segment, index) => <article key={`${segment.location.name}-${index}`} className="rounded-xl border border-stonegrey-300 bg-white p-4">
        <div className="flex items-start justify-between gap-3"><div><div className="text-[10px] font-mono uppercase text-harbor-500">{segment.location.role} · sequence {index + 1}</div><h3 className="mt-1 font-semibold text-harbor-900">{segment.location.name}</h3></div><span className={`rounded-full border px-2 py-1 text-[10px] font-bold uppercase ${riskStyle[segment.risk?.level || 'unknown']}`}>{segment.risk?.level || 'unknown'}</span></div>
        <div className="mt-3 grid grid-cols-2 gap-2 text-xs"><div>Wind <b>{value(segment.observations?.wind_speed_kmh, 'km/h')}</b></div><div>Gust <b>{value(segment.observations?.wind_gusts_kmh, 'km/h')}</b></div><div>Waves <b>{value(segment.marine?.wave_height_m, 'm')}</b></div><div>Precipitation <b>{value(segment.observations?.precipitation_mm, 'mm')}</b></div><div>Temperature <b>{value(segment.observations?.temperature_c, '°C')}</b></div><div>Visibility <b>{value(segment.observations?.visibility_m, 'm')}</b></div></div>
        <p className="mt-3 text-[10px] text-harbor-500">{segment.freshness_status} · fetched {new Date(segment.retrieved_at).toLocaleTimeString()}</p>
        {segment.warnings.map((w) => <p key={w} className="mt-2 text-xs text-amber-800">{w}</p>)}
      </article>)}</section>
      <section className="rounded-xl border border-stonegrey-300 bg-white p-4">
        <div className="flex flex-wrap items-center justify-between gap-2"><div className="flex items-center gap-2"><Waves className="h-4 w-4 text-seagreen-700" /><h2 className="font-semibold text-harbor-900">Forecast timeline</h2></div><select aria-label="Forecast segment" value={selectedPoint} onChange={(e) => setSelectedPoint(Number(e.target.value))} className="rounded border border-stonegrey-300 px-2 py-1 text-xs">{report.segments.map((s, i) => <option key={s.location.name} value={i}>{s.location.name}</option>)}</select></div>
        {timeline.length ? <div className="mt-3 h-64"><ResponsiveContainer width="100%" height="100%"><LineChart data={timeline}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="time" interval={Math.max(0, Math.floor(timeline.length / 8))} /><YAxis /><Tooltip /><Line type="monotone" dataKey="wind" name="Wind / gust km/h" stroke="#365d73" dot={false} connectNulls={false} /><Line type="monotone" dataKey="wave" name="Wave m" stroke="#28745c" dot={false} connectNulls={false} /></LineChart></ResponsiveContainer></div> : <p className="mt-3 text-sm text-harbor-500">Forecast timeline unavailable for this route segment.</p>}
      </section>
      {report.route_limitations.length > 0 && <details className="rounded-xl border border-amber-300 bg-amber-50 p-4"><summary className="cursor-pointer text-sm font-semibold text-amber-900">Assessment limits and unavailable information</summary><ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-amber-900">{report.route_limitations.map((x) => <li key={x}>{x}</li>)}</ul></details>}
      {history.length > 1 && <section className="rounded-xl border border-stonegrey-300 bg-white p-4"><h2 className="font-semibold text-harbor-900">Assessment history</h2><div className="mt-2 divide-y divide-stonegrey-200">{history.map((item) => <button key={item.assessment_id} onClick={() => setReport(item)} className="flex w-full justify-between py-2 text-left text-xs"><span>{item.provider_updated_at ? new Date(item.provider_updated_at).toLocaleString() : 'Unknown time'}</span><b className="uppercase">{item.risk.level}</b></button>)}</div></section>}
    </>}
  </div>;
};
