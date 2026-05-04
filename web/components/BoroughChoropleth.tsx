"use client";

import { useMemo, useState } from "react";
import { CircleMarker, GeoJSON, MapContainer, TileLayer, Tooltip } from "react-leaflet";
import type { Feature, FeatureCollection, Geometry } from "geojson";
import type { LeafletMouseEvent, PathOptions } from "leaflet";
import { Switch } from "@/components/ui/Switch";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/Select";
import { bandForScore } from "@/lib/risk-bands";
import { fmtInt, fmtPct, fmtScore } from "@/lib/format";
import type { BoroughKpi, EstablishmentPoint } from "@/lib/queries";

const BAND_COLOURS = ["#F5F7FA", "#FCE96A", "#F5A524", "#E8590C", "#C92A2A"] as const;

type MetricKey = "pct_critical_overdue" | "pct_low_rated_0_to_2" | "avg_days_since_last_inspection";

const METRICS: { key: MetricKey; label: string; format: (v: number | null) => string }[] = [
  { key: "pct_critical_overdue",            label: "% Critically Overdue",       format: fmtPct },
  { key: "pct_low_rated_0_to_2",            label: "% Low Rated (0 to 2)",       format: fmtPct },
  { key: "avg_days_since_last_inspection",  label: "Avg Days Since Inspection",  format: (v) => v == null ? "-" : `${fmtInt(v)} days` },
];

const LONDON_CENTRE: [number, number] = [51.515, -0.27];

function equalIntervalBands(values: number[]): number[] {
  const finite = values.filter((v) => Number.isFinite(v));
  if (finite.length === 0) return [0, 0, 0, 0, 0];
  const min = Math.min(...finite);
  const max = Math.max(...finite);
  if (max === min) return [min, min, min, min, max];
  const step = (max - min) / 5;
  return [min + step, min + step * 2, min + step * 3, min + step * 4, max];
}

function colourFor(value: number | null, breaks: number[]): string {
  if (value == null || !Number.isFinite(value)) return "#1E2A44";
  for (let i = 0; i < breaks.length; i += 1) {
    if (value <= breaks[i]) return BAND_COLOURS[i];
  }
  return BAND_COLOURS[BAND_COLOURS.length - 1];
}

export function BoroughChoropleth({
  geojson, boroughs, points,
}: {
  geojson: FeatureCollection;
  boroughs: BoroughKpi[];
  points: EstablishmentPoint[];
}) {
  const [metric, setMetric] = useState<MetricKey>("pct_critical_overdue");
  const [overlay, setOverlay] = useState(false);

  const byName = useMemo(() => {
    const m = new Map<string, BoroughKpi>();
    boroughs.forEach((b) => m.set(b.authority_name, b));
    return m;
  }, [boroughs]);

  const { breaks, formatMetric } = useMemo(() => {
    const conf = METRICS.find((m) => m.key === metric)!;
    const values = boroughs.map((b) => b[metric] as number | null).filter((v): v is number => v != null);
    return { breaks: equalIntervalBands(values), formatMetric: conf.format };
  }, [boroughs, metric]);

  const styleFn = (feature?: Feature<Geometry, { LAD24NM?: string }>): PathOptions => {
    const name = feature?.properties?.LAD24NM ?? "";
    const kpi = byName.get(name);
    const value = (kpi?.[metric] ?? null) as number | null;
    return {
      fillColor: colourFor(value, breaks),
      fillOpacity: 0.85,
      color: "#1E2A44",
      weight: 1,
    };
  };

  const onEach = (feature: Feature<Geometry, { LAD24NM?: string }>, layer: import("leaflet").Layer) => {
    const name = feature.properties?.LAD24NM ?? "Unknown";
    const kpi = byName.get(name);
    const html = `
      <div style="min-width: 180px">
        <div style="font-weight: 600; margin-bottom: 4px">${name}</div>
        <div style="display:flex;justify-content:space-between;gap:12px"><span style="color:#8A95AD">% Critical Overdue</span><span>${fmtPct(kpi?.pct_critical_overdue ?? null)}</span></div>
        <div style="display:flex;justify-content:space-between;gap:12px"><span style="color:#8A95AD">% Low Rated</span><span>${fmtPct(kpi?.pct_low_rated_0_to_2 ?? null)}</span></div>
        <div style="display:flex;justify-content:space-between;gap:12px"><span style="color:#8A95AD">Avg Days</span><span>${fmtInt(kpi?.avg_days_since_last_inspection ?? null)}</span></div>
      </div>
    `;
    layer.bindTooltip(html, { sticky: true, direction: "top", opacity: 1 });
    (layer as import("leaflet").Path).on({
      mouseover: (e: LeafletMouseEvent) => (e.target as import("leaflet").Path).setStyle({ weight: 2, color: "#F5A524" }),
      mouseout:  (e: LeafletMouseEvent) => (e.target as import("leaflet").Path).setStyle({ weight: 1, color: "#1E2A44" }),
    });
  };

  return (
    <div className="relative h-[520px] w-full overflow-hidden rounded-xl border border-line bg-surface">
      <div className="absolute z-[1000] left-3 top-3 right-3 flex items-center gap-3">
        <Select value={metric} onValueChange={(v) => setMetric(v as MetricKey)}>
          <SelectTrigger className="w-[260px]">
            <SelectValue placeholder="Metric" />
          </SelectTrigger>
          <SelectContent>
            {METRICS.map((m) => (
              <SelectItem key={m.key} value={m.key}>{m.label}</SelectItem>
            ))}
          </SelectContent>
        </Select>
        <label className="ml-auto inline-flex items-center gap-2 rounded-lg border border-line bg-surface px-3 h-9 text-xs text-text-secondary">
          Overlay establishments
          <Switch checked={overlay} onCheckedChange={setOverlay} />
        </label>
      </div>

      <MapContainer
        center={LONDON_CENTRE}
        zoom={11}
        scrollWheelZoom
        zoomControl={false}
        attributionControl
        style={{ height: "100%", width: "100%", background: "#0B1220" }}
      >
        <TileLayer
          attribution={'&copy; OpenStreetMap, &copy; CARTO'}
          url="https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}.png"
        />
        <GeoJSON data={geojson} style={styleFn} onEachFeature={onEach as never} />

        {overlay && points.map((p) => {
          const band = bandForScore(p.composite_score);
          return (
            <CircleMarker
              key={p.establishment_id}
              center={[p.latitude, p.longitude]}
              radius={3}
              pathOptions={{
                color: band.swatch,
                fillColor: band.swatch,
                fillOpacity: 0.6,
                weight: 0,
              }}
            >
              <Tooltip direction="top" offset={[0, -2]} opacity={1}>
                <div className="text-xs">
                  <div className="font-medium">{p.business_name}</div>
                  <div className="text-text-tertiary">{p.type_name}</div>
                  <div className="num">composite {fmtScore(p.composite_score)}</div>
                </div>
              </Tooltip>
            </CircleMarker>
          );
        })}
      </MapContainer>

      <div className="absolute bottom-3 right-3 z-[1000] rounded-lg border border-line bg-surface/95 backdrop-blur px-3 py-2 text-[11px]">
        <div className="text-text-tertiary mb-1.5">{METRICS.find((m) => m.key === metric)!.label}</div>
        <div className="flex flex-col gap-0.5">
          {BAND_COLOURS.map((c, i) => {
            const lo = i === 0 ? 0 : breaks[i - 1];
            const hi = breaks[i];
            return (
              <div key={c} className="flex items-center gap-2">
                <span className="inline-block h-3 w-5 rounded" style={{ backgroundColor: c }} />
                <span className="num text-text-secondary">
                  {formatMetric(lo)} {String.fromCharCode(0x2014).replace(/./g, "")}
                  <span className="px-1 text-text-tertiary">to</span>
                  {formatMetric(hi)}
                </span>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
