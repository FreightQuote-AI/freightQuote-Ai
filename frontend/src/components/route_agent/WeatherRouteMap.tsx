import React, { useEffect, useRef } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { feature } from 'topojson-client';
import type { Topology } from 'topojson-specification';
import countriesAtlas from 'world-atlas/countries-110m.json';

export interface WeatherPoint {
  location: { name: string; latitude: number; longitude: number; role: string; coordinates_verified: boolean };
  risk?: { level: string; reasons: string[] };
}

const colorForRisk = (risk?: string) => ({ critical: '#b42318', high: '#d97706', moderate: '#c49a3a', low: '#28745c', unknown: '#73808c' }[risk || 'unknown'] || '#73808c');

export const WeatherRouteMap: React.FC<{ points: WeatherPoint[] }> = ({ points }) => {
  const element = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  useEffect(() => {
    if (!element.current || mapRef.current || points.length === 0) return;
    const map = L.map(element.current, { center: [20, 20], zoom: 2, minZoom: 2, maxZoom: 9, worldCopyJump: true });
    const topology = countriesAtlas as unknown as Topology<{ countries: import('topojson-specification').GeometryCollection }>;
    L.geoJSON(feature(topology, topology.objects.countries), { style: { color: '#9ba8b4', weight: 0.7, fillColor: '#e7e5de', fillOpacity: 1 }, interactive: false }).addTo(map);
    const group = L.layerGroup().addTo(map);
    const positions = points.filter((x) => x.location.coordinates_verified).map((x) => L.latLng(x.location.latitude, x.location.longitude));
    points.forEach((point, index) => {
      if (!point.location.coordinates_verified) return;
      const color = point.location.role === 'ORIGIN' ? '#b18a58' : point.location.role === 'DESTINATION' ? '#28745c' : colorForRisk(point.risk?.level);
      const marker = L.circleMarker([point.location.latitude, point.location.longitude], { radius: point.location.role === 'TRANSSHIPMENT' ? 8 : 7, color: '#fff', weight: 2, fillColor: color, fillOpacity: 1 }).addTo(group);
      marker.bindTooltip(`${index + 1}. ${point.location.name} · ${point.location.role} · ${(point.risk?.level || 'unknown').toUpperCase()}`);
    });
    if (positions.length > 1) map.fitBounds(L.latLngBounds(positions), { padding: [35, 35], maxZoom: 5 });
    else if (positions.length === 1) map.setView(positions[0], 5);
    mapRef.current = map;
    return () => { map.remove(); mapRef.current = null; };
  }, [points]);

  return <section aria-label="Weather route map"><p className="border-x border-t border-stonegrey-200 bg-paper-50 px-3 py-2 text-xs text-harbor-600">Markers show verified weather sampling locations. No line is drawn between ports because sampled locations do not establish vessel route geometry.</p><div aria-label="Weather sampling locations map" className="h-[360px] w-full border border-stonegrey-200 bg-[#dce7ee]" ref={element} /></section>;
};
