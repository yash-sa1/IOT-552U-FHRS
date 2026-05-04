export type RiskBand = "low" | "watch" | "elevated" | "critical";

export const BAND_THRESHOLDS = [
  { id: "low",      label: "Low Priority",     min: 0.00, max: 0.25, swatch: "#F5F7FA", text: "#0B1220" },
  { id: "watch",    label: "Watch",            min: 0.25, max: 0.50, swatch: "#FCE96A", text: "#0B1220" },
  { id: "elevated", label: "Elevated",         min: 0.50, max: 0.75, swatch: "#F5A524", text: "#0B1220" },
  { id: "critical", label: "Critical Overdue", min: 0.75, max: 1.01, swatch: "#C92A2A", text: "#F5F7FA" },
] as const;

export function bandForScore(score: number | null | undefined) {
  if (score == null) return BAND_THRESHOLDS[0];
  for (const band of BAND_THRESHOLDS) {
    if (score >= band.min && score < band.max) return band;
  }
  return BAND_THRESHOLDS[BAND_THRESHOLDS.length - 1];
}

export const BOROUGH_METRIC_RAMP = ["#F5F7FA", "#FCE96A", "#F5A524", "#E8590C", "#C92A2A"] as const;

export function rampColour(value: number, breaks: readonly number[]): string {
  for (let i = 0; i < breaks.length; i += 1) {
    if (value <= breaks[i]) return BOROUGH_METRIC_RAMP[i];
  }
  return BOROUGH_METRIC_RAMP[BOROUGH_METRIC_RAMP.length - 1];
}
