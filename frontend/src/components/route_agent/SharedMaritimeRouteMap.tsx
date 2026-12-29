import React, { lazy, Suspense, useState } from 'react';
import type { RouteCandidate } from '../../types';
import { getMapStops, transferLabel, verifiedStop } from './routeMapData';

const MaritimeMap = lazy(() => import('./MaritimeMap').then(module => ({ default: module.MaritimeMap })));

class MapErrorBoundary extends React.Component<{ children: React.ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    return this.state.failed
      ? <p role="alert" className="rounded border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">The interactive map could not be loaded. Route details remain available above.</p>
      : this.props.children;
  }
}

interface SharedMaritimeRouteMapProps {
  snapshot?: RouteCandidate | null;
  initiallyOpen?: boolean;
  loading?: boolean;
  error?: string | null;
}

export const SharedMaritimeRouteMap: React.FC<SharedMaritimeRouteMapProps> = ({
  snapshot, initiallyOpen = false, loading = false, error,
}) => {
  const [open, setOpen] = useState(initiallyOpen);
  if (loading) return <p role="status" className="p-4 text-sm text-harbor-600">Loading maritime route…</p>;
  if (error) return <p role="alert" className="rounded border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{error}</p>;
  if (!snapshot) return <p className="text-xs text-amber-700">This historical quotation has no saved route geometry. No current route has been substituted.</p>;

  const stops = getMapStops(snapshot);
  const hasLocations = stops.some(verifiedStop);
  return <section className="mt-2 min-w-[280px] rounded-xl border border-stonegrey-200 bg-white p-3 text-left" aria-label="Maritime quotation route">
    <div className="flex flex-wrap items-center gap-2">
      <span className="rounded bg-harbor-900 px-2 py-1 text-xs font-bold text-white">{snapshot.route_id}</span>
      <span className="text-sm font-semibold text-harbor-900">{snapshot.origin} → {snapshot.destination}</span>
      {snapshot.geometry_status === 'ESTIMATED_MARITIME_ROUTE' && <span className="rounded bg-sky-100 px-2 py-1 text-[11px] font-semibold text-sky-900">Estimated Route</span>}
      {snapshot.geometry_status === 'VERIFIED_SAILING_GEOMETRY' && <span className="rounded bg-teal-100 px-2 py-1 text-[11px] font-semibold text-teal-900">Verified Route</span>}
    </div>
    <p className="mt-2 text-xs text-harbor-600">{snapshot.distance_nm.toLocaleString()} NM · {snapshot.transit_days} days · {transferLabel(snapshot.transshipments)}</p>
    {snapshot.snapshot_created_at && <p className="mt-1 text-[11px] text-harbor-500">Route snapshot captured {new Date(snapshot.snapshot_created_at).toLocaleString()}</p>}
    {snapshot.geography_resolved_for_display && <p className="mt-2 text-xs text-harbor-600">Geographic details resolved for display from port references and the sea network. The original quotation remains unchanged.</p>}
    {snapshot.transshipments > 0 && !stops.some(stop => stop.port_role === 'TRANSSHIPMENT' && verifiedStop(stop)) &&
      <p className="mt-2 text-xs text-amber-800">Transfer port details unavailable</p>}
    {stops.length > 0 && <ol className="mt-2 space-y-1 text-[11px] text-harbor-700">{stops.map((stop, index) =>
      <li key={`${stop.sequence_order}-${stop.port_name}-${index}`}>{stop.sequence_order}. {stop.port_name} · {stop.port_role.replace(/_/g, ' ').toLowerCase()}{!verifiedStop(stop) && ' · coordinates unavailable or unverified'}</li>
    )}</ol>}
    {hasLocations ? <>
      <button type="button" className="mt-3 rounded border border-harbor-400 px-3 py-1.5 text-xs font-semibold text-harbor-800" aria-expanded={open} onClick={() => setOpen(value => !value)}>{open ? 'Hide saved route map' : 'Open saved route map'}</button>
      {open && <div className="mt-3"><MapErrorBoundary key={snapshot.route_id}><Suspense fallback={<div role="status" className="p-6 text-xs">Loading saved route map…</div>}>
        <MaritimeMap originPort={snapshot.origin} destinationPort={snapshot.destination} candidates={[snapshot]} selectedRouteId={snapshot.route_id} onSelectRoute={() => undefined} />
      </Suspense></MapErrorBoundary></div>}
    </> : <p className="mt-2 text-xs text-amber-700">Verified coordinates are missing from this snapshot, so a map cannot be drawn.</p>}
    {snapshot.geometry_notice && <p className="mt-2 text-[11px] text-harbor-500">{snapshot.geometry_notice}</p>}
  </section>;
};
