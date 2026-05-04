"use client";

import dynamic from "next/dynamic";
import type { FeatureCollection } from "geojson";
import type { BoroughKpi, EstablishmentPoint } from "@/lib/queries";

const Inner = dynamic(
  () => import("./BoroughChoropleth").then((m) => m.BoroughChoropleth),
  {
    ssr: false,
    loading: () => (
      <div className="h-[520px] w-full rounded-xl border border-line bg-surface flex items-center justify-center text-sm text-text-tertiary">
        Loading map...
      </div>
    ),
  },
);

export function BoroughChoroplethShell(props: {
  geojson: FeatureCollection;
  boroughs: BoroughKpi[];
  points: EstablishmentPoint[];
}) {
  return <Inner {...props} />;
}
