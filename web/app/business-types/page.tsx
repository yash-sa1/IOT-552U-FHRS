import { PageHeader } from "@/components/PageHeader";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/Table";
import { BusinessTypeBars } from "@/components/charts/BusinessTypeBars";
import { getBusinessTypeConcentrations, getKpiSummary } from "@/lib/queries";
import { fmtDateTime, fmtInt, fmtPct, fmtScore } from "@/lib/format";

export const revalidate = 3600;

const RISK_CLASS_TO_WEIGHT: Record<number, number> = {
  1: 0.20,
  2: 0.40,
  3: 0.60,
  4: 0.80,
  5: 1.00,
};

const RISK_CLASS_FILL: Record<number, string> = {
  1: "#3F4A66",
  2: "#5C6783",
  3: "#8A95AD",
  4: "#F5A524",
  5: "#C92A2A",
};

export default async function BusinessTypesPage() {
  const [kpi, types] = await Promise.all([getKpiSummary(), getBusinessTypeConcentrations(15)]);

  return (
    <>
      <PageHeader
        title="Business type concentrations"
        description="Sectors that disproportionately produce low-rated venues, ranked for compliance targeting."
        refreshedAt={fmtDateTime(kpi.computed_at)}
      />

      <section className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Worst-performing business types by % low-rated</CardTitle>
          </CardHeader>
          <CardContent>
            <BusinessTypeBars
              data={types.map((t) => ({
                type_name: t.type_name,
                risk_class: t.risk_class,
                pct_low_rated: t.pct_low_rated,
                count_establishments: t.count_establishments,
              }))}
            />
          </CardContent>
        </Card>

        <Card className="lg:col-span-1 self-start">
          <CardHeader>
            <CardTitle>Risk class to type-risk weight</CardTitle>
          </CardHeader>
          <CardContent className="px-0 pb-0">
            <Table>
              <THead>
                <tr>
                  <TH>Risk class</TH>
                  <TH align="right">Weight</TH>
                  <TH>Bar colour</TH>
                </tr>
              </THead>
              <TBody>
                {Object.entries(RISK_CLASS_TO_WEIGHT).map(([k, w]) => {
                  const cls = Number(k);
                  return (
                    <TR key={k}>
                      <TD>{cls} {cls === 5 ? "(highest)" : cls === 1 ? "(lowest)" : ""}</TD>
                      <TD align="right" className="num">{w.toFixed(2)}</TD>
                      <TD>
                        <span
                          className="inline-block h-3 w-8 rounded"
                          style={{ backgroundColor: RISK_CLASS_FILL[cls] }}
                        />
                      </TD>
                    </TR>
                  );
                })}
              </TBody>
            </Table>
          </CardContent>
        </Card>
      </section>

      <section>
        <Card>
          <CardHeader>
            <CardTitle>Detail</CardTitle>
          </CardHeader>
          <CardContent className="px-0 pb-0">
            <Table>
              <THead>
                <tr>
                  <TH>Type</TH>
                  <TH align="right">Risk class</TH>
                  <TH align="right">Establishments</TH>
                  <TH align="right">Avg current rating</TH>
                  <TH align="right">% low rated</TH>
                  <TH align="right">Avg composite</TH>
                </tr>
              </THead>
              <TBody>
                {types.map((t) => (
                  <TR key={t.business_type_id}>
                    <TD className="font-medium text-text-primary">{t.type_name}</TD>
                    <TD align="right">{t.risk_class}</TD>
                    <TD align="right">{fmtInt(t.count_establishments)}</TD>
                    <TD align="right" className="text-text-secondary">
                      {t.avg_current_rating_numeric == null ? "-" : t.avg_current_rating_numeric.toFixed(2)}
                    </TD>
                    <TD align="right">{fmtPct(t.pct_low_rated)}</TD>
                    <TD align="right">{fmtScore(t.avg_composite_score)}</TD>
                  </TR>
                ))}
              </TBody>
            </Table>
          </CardContent>
        </Card>
      </section>
    </>
  );
}
