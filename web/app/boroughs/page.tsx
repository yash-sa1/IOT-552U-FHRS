import { PageHeader } from "@/components/PageHeader";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { RatingDistributionMini, type RatingPoint } from "@/components/charts/RatingDistributionMini";
import { BoroughCriticalBar } from "@/components/charts/BoroughCriticalBar";
import {
  getBoroughKpis, getBoroughRatingDistribution, getKpiSummary,
} from "@/lib/queries";
import { fmtDateTime, fmtInt, fmtPct } from "@/lib/format";

export const revalidate = 3600;

const RATING_AXIS = ["0", "1", "2", "3", "4", "5"] as const;

export default async function BoroughsPage() {
  const [kpi, boroughs, distribution] = await Promise.all([
    getKpiSummary(),
    getBoroughKpis(),
    getBoroughRatingDistribution(),
  ]);

  const distByBorough = new Map<string, RatingPoint[]>();
  boroughs.forEach((b) => {
    const series: RatingPoint[] = RATING_AXIS.map((r) => {
      const match = distribution.find(
        (d) => d.authority_name === b.authority_name && d.rating_value === r,
      );
      return { rating: r, count: match?.n_establishments ?? 0 };
    });
    distByBorough.set(b.authority_name, series);
  });

  const sortedBoroughs = [...boroughs].sort((a, b) => a.authority_name.localeCompare(b.authority_name));

  return (
    <>
      <PageHeader
        title="Cross-borough comparison"
        description="Inspection coverage and rating outcomes across the eight pilot boroughs."
        refreshedAt={fmtDateTime(kpi.computed_at)}
      />

      <section>
        <Card>
          <CardHeader>
            <CardTitle>Rating distribution by borough</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              {sortedBoroughs.map((b) => (
                <div
                  key={b.authority_id}
                  className="rounded-lg border border-line p-4 flex flex-col gap-2"
                >
                  <div className="flex items-baseline justify-between">
                    <h3 className="text-sm font-medium text-text-primary">{b.authority_name}</h3>
                    <span className="text-[11px] num text-text-tertiary">
                      {fmtInt(b.total_live_establishments)} live
                    </span>
                  </div>
                  <RatingDistributionMini data={distByBorough.get(b.authority_name) ?? []} />
                  <div className="flex items-center justify-between text-[11px] num text-text-tertiary border-t border-line pt-2">
                    <span>Critical overdue</span>
                    <span className="text-text-secondary">{fmtPct(b.pct_critical_overdue)}</span>
                  </div>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      </section>

      <section>
        <Card>
          <CardHeader>
            <CardTitle>Boroughs ranked by % critical overdue</CardTitle>
          </CardHeader>
          <CardContent>
            <BoroughCriticalBar
              data={boroughs.map((b) => ({
                authority_name: b.authority_name,
                pct_critical_overdue: b.pct_critical_overdue,
              }))}
            />
          </CardContent>
        </Card>
      </section>
    </>
  );
}
