import React, { useEffect, useMemo, useRef, useState } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { feature } from 'topojson-client';
import type { Topology } from 'topojson-specification';
import countriesAtlas from 'world-atlas/countries-110m.json';
import { RouteCandidate, RouteStop } from '../../types';
import { getMapStops, verifiedStop, verifiedSailingGeometry, estimatedSailingGeometry, schematicConnection, transferLabel, unwrapTrack, alignLongitude } from './routeMapData';
import { Button } from '../common/Button';
import { Anchor, Navigation, Eye, AlertTriangle, Maximize2, MapPin, Loader2 } from 'lucide-react';

interface MaritimeMapProps {
  originPort: string;
  destinationPort: string;
  candidates: RouteCandidate[];
  selectedRouteId?: string;
  onSelectRoute: (candidate: RouteCandidate) => void;
  containerQuantity?: number;
  loading?: boolean;
  error?: string | null;
}

function buildWorldGeoJson() {
  const topology = countriesAtlas as unknown as Topology<{ countries: import('topojson-specification').GeometryCollection }>;
  return feature(topology, topology.objects.countries);
}

export const MaritimeMap: React.FC<MaritimeMapProps> = ({
  originPort,
  destinationPort,
  candidates,
  selectedRouteId,
  onSelectRoute,
  containerQuantity = 1,
  loading = false,
  error = null,
}) => {
  // Selection is controlled by the surrounding route list.
  void onSelectRoute;
  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapInstanceRef = useRef<L.Map | null>(null);
  const routeLayerRef = useRef<L.LayerGroup | null>(null);
  const boundsRef = useRef<L.LatLngBounds | null>(null);

  const [activeStop, setActiveStop] = useState<RouteStop | null>(null);

  const activeCandidate = useMemo(
    () => selectedRouteId ? candidates.find((c) => c.route_id === selectedRouteId) || null : candidates[0] || null,
    [candidates, selectedRouteId]
  );

  const resolvedStops = useMemo(() => activeCandidate ? getMapStops(activeCandidate) : [], [activeCandidate]);
  const coordsMissing = !resolvedStops.some(verifiedStop);
  const mapVisible = !loading && !error && !!activeCandidate && !coordsMissing;

  // Initialize Leaflet when its container is mounted.
  useEffect(() => {
    if (!mapVisible || !mapContainerRef.current || mapInstanceRef.current) return;

    const map = L.map(mapContainerRef.current, {
      center: [20, 45],
      zoom: 2,
      minZoom: 2,
      maxZoom: 10,
      worldCopyJump: true,
      zoomControl: true,
      preferCanvas: false,
    });

    // Offline-safe verified Natural Earth 110m coastlines / continents GeoJSON layer
    try {
      const worldGeo = buildWorldGeoJson();
      for (const offset of [0, -360, 360]) {
        L.geoJSON(worldGeo, {
          style: { fillColor: '#EBE7DC', fillOpacity: 1, color: '#9BA8B4', weight: 0.75 },
          interactive: false,
          coordsToLatLng: ([lon, lat]) => L.latLng(lat, lon + offset),
        }).addTo(map);
      }
    } catch {
      // Safe fallback if GeoJSON renderer unavailable in minimal DOM
    }

    L.control.scale({ imperial: false, metric: true, position: 'bottomleft' }).addTo(map);
    routeLayerRef.current = L.layerGroup().addTo(map);
    mapInstanceRef.current = map;

    return () => {
      map.remove();
      mapInstanceRef.current = null;
      routeLayerRef.current = null;
    };
  }, [mapVisible]);

  // Re-render route polylines, markers, and fitBounds whenever candidates or selectedRoute changes
  useEffect(() => {
    const map = mapInstanceRef.current;
    const layerGroup = routeLayerRef.current;
    if (!map || !layerGroup) return;

    layerGroup.clearLayers();
    boundsRef.current = null;
    setActiveStop(null);

    if (loading || error || !activeCandidate || coordsMissing) {
      return;
    }

    const latLngPoints: L.LatLngExpression[] = [];

    const verifiedSeqStops = resolvedStops.filter(verifiedStop);
    const verified = verifiedSailingGeometry(activeCandidate);
    const estimate = estimatedSailingGeometry(activeCandidate);
    const schematic = schematicConnection(activeCandidate);
    const geometry = verified || estimate || schematic;
    const displayGeometry = geometry ? unwrapTrack(geometry) : null;
    if (displayGeometry) {
        L.polyline(displayGeometry, { color: '#19769A', weight: 3.5, opacity: 0.9,
        dashArray: verified ? undefined : '8 9', lineCap: 'round', lineJoin: 'round' }).addTo(layerGroup);
      latLngPoints.push(...displayGeometry);
    }

    // Add distinct markers for Origin, Verified Intermediate Stops, and Destination
    verifiedSeqStops.forEach((stop) => {
      const isOrigin = stop.port_role === 'ORIGIN';
      const isDest = stop.port_role === 'DESTINATION';
      const fillColor = isOrigin ? '#21845B' : isDest ? '#C74444' : stop.port_role === 'TRANSSHIPMENT' ? '#B77916' : '#243746';
      const roleLabel = stop.port_role.replace(/_/g, ' ');

      const icon = L.divIcon({
        className: 'fq-port-marker',
        html: `<div style="display:flex;align-items:center;gap:4px;transform:translate(-50%,-50%);white-space:nowrap;">
          <span style="width:14px;height:14px;border-radius:9999px;background:${fillColor};border:2px solid #FFFFFF;box-shadow:0 1px 3px rgba(0,0,0,0.45);display:inline-flex;align-items:center;justify-content:center;color:#FFF;font-size:8px;font-weight:700;font-family:monospace;">${stop.sequence_order}</span>
          <span style="background:rgba(255,255,255,0.94);color:#243746;border:1px solid #D9D7D0;border-radius:4px;padding:1px 5px;font-size:10px;font-weight:700;font-family:monospace;box-shadow:0 1px 2px rgba(0,0,0,0.12);">${stop.port_name}</span>
        </div>`,
        iconSize: [0, 0],
      });

      const anchor = displayGeometry ? (stop.port_role === 'ORIGIN' ? displayGeometry[0][1]
        : stop.port_role === 'DESTINATION' ? displayGeometry[displayGeometry.length - 1][1]
          : displayGeometry[Math.floor(displayGeometry.length / 2)][1]) : stop.longitude as number;
      const point: L.LatLngTuple = [stop.latitude as number, alignLongitude(stop.longitude as number, anchor)];
      latLngPoints.push(point);
      const marker = L.marker(point, { icon }).addTo(layerGroup);
      marker.bindTooltip(
        `${stop.sequence_order}. ${stop.port_name} (${roleLabel}) • ${(stop.latitude as number).toFixed(2)}°, ${(stop.longitude as number).toFixed(2)}°`
      );
      marker.on('click', () => setActiveStop(stop));
    });

    if (verifiedSeqStops.length >= 1) {
      const bounds = L.latLngBounds(latLngPoints);
      latLngPoints.forEach(point => bounds.extend(point));
      boundsRef.current = bounds;
      try {
        map.fitBounds(bounds, { padding: [55, 55], maxZoom: 6 });
      } catch {
        // Ignore fitBounds geometry error in zero-sized JSDOM containers
      }
    }
  }, [activeCandidate, coordsMissing, error, loading, mapVisible, resolvedStops]);

  const handleFitRoute = () => {
    if (mapInstanceRef.current && boundsRef.current) {
      mapInstanceRef.current.fitBounds(boundsRef.current, { padding: [55, 55], maxZoom: 6 });
    }
  };

  if (loading) {
    return (
      <div className="bg-white rounded-xl border border-stonegrey-300 p-8 text-center font-mono text-xs text-harbor-600 flex flex-col items-center justify-center min-h-[340px]">
        <Loader2 className="w-6 h-6 animate-spin text-seagreen-600 mb-2" />
        <span>Loading Nautical Cartography Desk for {originPort} &rarr; {destinationPort}...</span>
      </div>
    );
  }

  if (error || !activeCandidate) {
    return (
      <div className="bg-white rounded-xl border border-stonegrey-300 p-6 font-mono text-xs text-harbor-700">
        <div className="flex items-start space-x-3 text-rose-800 bg-rose-50 border border-rose-200 p-4 rounded-lg">
          <AlertTriangle className="w-5 h-5 text-rose-600 flex-shrink-0" />
          <div>
            <div className="font-bold">Cartography Data Unavailable</div>
            <div className="mt-1">
              {error ||
                (!activeCandidate
                  ? 'No active route selected to display on the maritime map.'
                  : `Verified geographic coordinates unavailable for corridor ${originPort} -> ${destinationPort}.`)}
            </div>
          </div>
        </div>
      </div>
    );
  }

  void containerQuantity;
  const verified = verifiedSailingGeometry(activeCandidate);
  const estimated = estimatedSailingGeometry(activeCandidate);
  const schematic = schematicConnection(activeCandidate);
  const transferText = transferLabel(activeCandidate.transshipments);
  const geometryLabel = verified ? 'Verified Route' : estimated ? 'Estimated Route' : schematic ? 'Estimated schematic connection' : 'Geography unavailable';
  const transferDetails = resolvedStops.some(stop => stop.port_role === 'TRANSSHIPMENT' && verifiedStop(stop));

  return (
    <div className="bg-white rounded-xl border border-stonegrey-300 shadow-sm overflow-hidden font-sans">
      {/* Header & Legend */}
      <div className="px-5 py-4 bg-harbor-900 text-white border-b border-harbor-800 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center space-x-2.5">
          <div className="p-1.5 rounded-lg bg-harbor-800 border border-brass-500/40 text-brass-400">
            <Navigation className="w-4 h-4" />
          </div>
          <div>
            <div className="text-xs font-bold uppercase tracking-wider font-mono flex items-center space-x-2">
              <span>NAUTICAL CARTOGRAPHY DESK</span>
              <span className="text-[10px] bg-harbor-800 text-brass-300 border border-brass-500/40 px-1.5 py-0.5 rounded">
                WGS84 / NATURAL EARTH
              </span>
            </div>
            <div className="text-[11px] text-harbor-200 font-mono">
              {activeCandidate.origin} &rarr; {activeCandidate.destination} &bull; Selected: {activeCandidate.route_id} ({candidates.length} candidates)
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3 text-xs font-mono text-harbor-200">
          <span className="inline-flex items-center space-x-1.5">
            <span className="w-3 h-3 rounded-full bg-[#21845B] border border-white inline-block" />
            <span>Origin</span>
          </span>
          <span className="inline-flex items-center space-x-1.5">
            <span className="w-3 h-3 rounded-full bg-[#243746] border border-white inline-block" />
            <span>Intermediate port</span>
          </span>
          <span className="inline-flex items-center space-x-1.5"><span className="w-3 h-3 rounded-full bg-[#B77916] border border-white inline-block" /><span>Confirmed transshipment</span></span>
          <span className="rounded border border-harbor-600 px-2 py-1">{transferText}</span>
          {(estimated || schematic) && <span className="inline-flex items-center gap-1.5"><span className="w-6 border-t-2 border-dashed border-sky-300" /> Estimate</span>}
          <span className="inline-flex items-center space-x-1.5">
            <span className="w-3 h-3 rounded-full bg-[#C74444] border border-white inline-block" />
            <span>Destination</span>
          </span>
          <Button size="sm" variant="secondary" onClick={handleFitRoute}>
            <Maximize2 className="w-3 h-3 mr-1" />
            Fit Route
          </Button>
        </div>
      </div>
      <div role="status" className="border-b border-stonegrey-200 bg-paper-50 px-5 py-3 text-xs text-harbor-700">
        <span className="mr-2 inline-block rounded bg-sky-100 px-2 py-1 font-bold text-sky-900">{geometryLabel}</span>
        {verified ? 'Sourced sailing track.' : estimated ? 'Dashed sea-network estimate. Port markers use published reference locations. Actual vessel routing is unavailable.' : schematic ? 'Dashed schematic only. This connection may cross land.' : 'No supported route geometry is available.'}
        {activeCandidate.transshipments > 0 && !transferDetails && <span className="ml-2 font-semibold">Transfer port details unavailable</span>}
      </div>

      {/* Geographic Leaflet Canvas */}
      {coordsMissing ? <div className="bg-sky-50 p-8 text-sm text-harbor-700">Geographic reference unavailable for one or both ports. No corridor has been drawn.</div> : <div className="relative w-full h-[380px] sm:h-[460px]" style={{ backgroundColor: '#DCE7EE' }}>
        <div
          ref={mapContainerRef}
          data-testid="maritime-leaflet-map"
          className="w-full h-full z-0"
          style={{ backgroundColor: '#DCE7EE' }}
        />
      </div>}

        {/* Keep route information visible even when geography is unavailable. */}
        <div className="m-4 bg-white border border-stonegrey-300 rounded-lg p-4 text-xs font-mono">
          <div className="flex items-center justify-between border-b border-stonegrey-200 pb-1.5 mb-2">
            <span className="font-bold text-harbor-900 flex items-center space-x-1">
              <Anchor className="w-3.5 h-3.5 text-brass-600" />
              <span>{activeCandidate.route_id}</span>
            </span>
            <span className="text-[10px] px-1.5 py-0.5 rounded bg-paper-100 border border-stonegrey-300 text-harbor-700">
              {activeCandidate.route_type}
            </span>
          </div>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5 text-[11px] text-harbor-700">
            <div>
              <div className="text-harbor-500 text-[10px]">Distance</div>
              <div className="font-bold text-harbor-900">{activeCandidate.distance_nm.toLocaleString()} NM</div>
            </div>
            <div>
              <div className="text-harbor-500 text-[10px]">Est. Transit</div>
              <div className="font-bold text-harbor-900">{activeCandidate.transit_days} Days</div>
            </div>
            <div>
              <div className="text-harbor-500 text-[10px]">Transshipments</div>
              <div className="font-bold text-harbor-900">{transferText}</div>
            </div>
            <div><div className="text-harbor-500 text-[10px]">Geographic data</div><div className="font-bold">{coordsMissing ? 'Unavailable' : 'Port references'}</div></div>
            <div><div className="text-harbor-500 text-[10px]">Geometry</div><div className="font-bold">{verified ? 'Sourced' : estimated ? 'Estimated' : schematic ? 'Schematic' : 'Unavailable'}</div></div>
          </div>
          {(activeCandidate.estimated_geometry_source || activeCandidate.geometry_source) && <p className="mt-3 text-[11px] text-harbor-600">
            Geometry source: {activeCandidate.geometry_source || activeCandidate.estimated_geometry_source}
          </p>}
          <div className="mt-3 grid gap-2 text-[11px] text-harbor-600 sm:grid-cols-2">
            <div>Origin · {activeCandidate.origin}: {activeCandidate.origin_coordinate_source || 'Coordinate source unavailable'} · {activeCandidate.origin_coordinate_status || 'Status not recorded'}</div>
            <div>Destination · {activeCandidate.destination}: {activeCandidate.destination_coordinate_source || 'Coordinate source unavailable'} · {activeCandidate.destination_coordinate_status || 'Status not recorded'}</div>
          </div>
          {activeStop && (
            <div className="mt-2.5 pt-2 border-t border-stonegrey-200 text-[10px] text-harbor-800">
              <div className="font-bold">Stop #{activeStop.sequence_order}: {activeStop.port_name}</div>
              <div>Role: {activeStop.port_role}</div>
              <div>Source: {activeStop.source}</div>
              {activeStop.details && Object.entries(activeStop.details).filter(([, value]) => typeof value === 'string' || typeof value === 'number').map(([key, value]) => (
                <div key={key}>{key.replace(/_/g, ' ')}: {String(value)}</div>
              ))}
              <div>
                Coords: {activeStop.latitude?.toFixed(2)}°, {activeStop.longitude?.toFixed(2)}°
              </div>
            </div>
          )}
        </div>

      {/* Stop Sequence Strip & Honest Geometry Integrity Banner */}
      <div className="px-5 py-3 bg-paper-50 border-t border-stonegrey-200 space-y-2 text-xs font-mono">
        <div className="flex flex-wrap items-center gap-2 text-harbor-800" data-testid="route-stop-sequence">
          <span className="font-bold text-[11px] uppercase tracking-wider text-harbor-500 mr-1">
            Route Sequence:
          </span>
          {resolvedStops.map((stop, idx) => (
            <React.Fragment key={`${stop.sequence_order}-${stop.port_name}`}>
              <button
                type="button"
                onClick={() => setActiveStop(stop)}
                className="inline-flex items-center space-x-1 px-2 py-0.5 rounded bg-white border border-stonegrey-300 hover:border-brass-500 text-harbor-900"
              >
                <MapPin className="w-3 h-3 text-brass-600" />
                <span>
                  {stop.sequence_order}. {stop.port_name} ({stop.port_role})
                </span>
              </button>
              {idx === 0 && activeCandidate.transshipments > 0 && !transferDetails && (
                <span className="px-2 py-0.5 rounded bg-amber-50 border border-amber-300 text-amber-800 text-[11px]">
                  Transfer location not identified
                </span>
              )}
              {idx < resolvedStops.length - 1 &&
                (activeCandidate.transshipments === 0 || activeCandidate.has_verified_intermediate_stops) && (
                  <span className="text-harbor-400">&rarr;</span>
                )}
            </React.Fragment>
          ))}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-harbor-600">
          <div className="flex items-center space-x-1.5">
            <Eye className="w-3.5 h-3.5 text-seagreen-700 flex-shrink-0" />
            <span>
              {activeCandidate.geometry_notice ||
                (activeCandidate.transshipments > 0 && !activeCandidate.has_verified_intermediate_stops
                  ? `Schedule declares ${activeCandidate.transshipments} transshipment stop(s); exact intermediate hub coordinates are unverified in active CSV and not fabricated.`
                  : 'Port markers use their recorded location references.')}
            </span>
          </div>
          <div className="text-harbor-400">Zoom / Pan enabled &bull; Natural Earth Coastlines</div>
        </div>
      </div>
    </div>
  );
};
