const numberFmt = new Intl.NumberFormat("en-GB");
const pctFmt    = new Intl.NumberFormat("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const scoreFmt  = new Intl.NumberFormat("en-GB", { minimumFractionDigits: 4, maximumFractionDigits: 4 });
const dateFmt   = new Intl.DateTimeFormat("en-GB", { day: "2-digit", month: "short", year: "numeric" });
const dateTimeFmt = new Intl.DateTimeFormat("en-GB", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });

export function fmtInt(n: number | null | undefined) {
  return n == null ? "-" : numberFmt.format(Math.round(n));
}
export function fmtPct(n: number | null | undefined) {
  return n == null ? "-" : `${pctFmt.format(n)}%`;
}
export function fmtScore(n: number | null | undefined) {
  return n == null ? "-" : scoreFmt.format(n);
}
export function fmtDate(iso: string | null | undefined) {
  if (!iso) return "-";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "-" : dateFmt.format(d);
}
export function fmtDateTime(iso: string | null | undefined) {
  if (!iso) return "-";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "-" : dateTimeFmt.format(d);
}
