import { bandForScore } from "@/lib/risk-bands";

export function RiskBandChip({ score }: { score: number | null }) {
  const band = bandForScore(score);
  return (
    <span
      className="inline-flex items-center rounded-md px-2 py-0.5 text-[11px] font-medium tracking-tight"
      style={{ backgroundColor: band.swatch, color: band.text }}
    >
      {band.label}
    </span>
  );
}
