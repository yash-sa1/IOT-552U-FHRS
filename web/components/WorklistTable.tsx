import Link from "next/link";
import { Table, THead, TBody, TR, TH, TD } from "@/components/ui/Table";
import { RiskBandChip } from "@/components/RiskBandChip";
import { fmtDate, fmtScore } from "@/lib/format";
import type { WorklistRow } from "@/lib/queries";

export function WorklistTable({
  rows,
  variant = "full",
}: {
  rows: WorklistRow[];
  variant?: "full" | "compact";
}) {
  if (variant === "compact") {
    return (
      <Table>
        <THead>
          <tr>
            <TH>Establishment</TH>
            <TH align="right">Score</TH>
          </tr>
        </THead>
        <TBody>
          {rows.map((r) => (
            <TR key={r.establishment_id}>
              <TD>
                <div className="flex flex-col leading-tight">
                  <span className="font-medium text-text-primary">{r.business_name}</span>
                  <span className="text-[11px] text-text-tertiary">
                    {r.authority_name} {String.fromCharCode(0x2022)} {r.type_name}
                  </span>
                </div>
              </TD>
              <TD align="right">
                <div className="flex items-center justify-end gap-3">
                  <RiskBandChip score={r.composite_score} />
                  <span className="text-text-primary num">{fmtScore(r.composite_score)}</span>
                </div>
              </TD>
            </TR>
          ))}
        </TBody>
      </Table>
    );
  }

  return (
    <Table>
      <THead>
        <tr>
          <TH>Rank</TH>
          <TH>Business</TH>
          <TH>Type</TH>
          <TH>Borough</TH>
          <TH>Postcode</TH>
          <TH>Last real inspection</TH>
          <TH align="right">Composite</TH>
          <TH align="right">Rating</TH>
          <TH align="right">Recency</TH>
          <TH align="right">Trajectory</TH>
          <TH align="right">Type risk</TH>
          <TH>Band</TH>
        </tr>
      </THead>
      <TBody>
        {rows.map((r, idx) => (
          <TR key={r.establishment_id}>
            <TD className="text-text-tertiary">{idx + 1}</TD>
            <TD>
              <Link
                href={`https://ratings.food.gov.uk/business/${r.fhrs_id}`}
                target="_blank"
                rel="noreferrer"
                className="font-medium text-text-primary hover:text-accent transition-colors"
              >
                {r.business_name}
              </Link>
            </TD>
            <TD className="text-text-secondary">{r.type_name}</TD>
            <TD className="text-text-secondary">{r.authority_name}</TD>
            <TD className="text-text-secondary">{r.postcode ?? "-"}</TD>
            <TD className="text-text-secondary">{fmtDate(r.last_real_inspection_date)}</TD>
            <TD align="right" className="font-medium">{fmtScore(r.composite_score)}</TD>
            <TD align="right" className="text-text-secondary">{fmtScore(r.rating_component)}</TD>
            <TD align="right" className="text-text-secondary">{fmtScore(r.recency_component)}</TD>
            <TD align="right" className="text-text-secondary">{fmtScore(r.trajectory_delta)}</TD>
            <TD align="right" className="text-text-secondary">{fmtScore(r.type_risk_weight)}</TD>
            <TD><RiskBandChip score={r.composite_score} /></TD>
          </TR>
        ))}
      </TBody>
    </Table>
  );
}
