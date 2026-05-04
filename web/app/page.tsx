import { PageHeader } from "@/components/PageHeader";
import { KpiCard } from "@/components/KpiCard";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { WorklistTable } from "@/components/WorklistTable";
import { BoroughChoroplethShell } from "@/components/BoroughChoroplethShell";
import {
  getBoroughKpis, getEstablishmentPoints, getKpiSummary, getWorklist,
} from "@/lib/queries";
import { loadBoroughsGeojson } from "@/lib/geojson";
import { fmtDateTime, fmtInt, fmtScore } from "@/lib/format";

export const revalidate = 3600;

export default async function WorklistPage() {
  const [kpi, worklist, boroughs, points, geojson] = await Promise.all([
    getKpiSummary(),
    getWorklist(50),
    getBoroughKpis(),
    getEstablishmentPoints(),
    loadBoroughsGeojson(),
  ]);

  const top15 = worklist.slice(0, 15);

  return (
    <>
      <PageHeader
        title="Officer worklist"
        description="Live establishments ranked by composite priority score across the eight pilot boroughs."
        refreshedAt={fmtDateTime(kpi.computed_at)}
      />

      <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
        <KpiCard
          label="Total live establishments"
          value={fmtInt(kpi.total_live_establishments)}
          hint="Non-exempt venues across the 8 pilot boroughs"
        />
        <KpiCard
          label="Critical overdue"
          value={fmtInt(kpi.critical_overdue_count)}
          hint="Composite score at or above 0.75"
          emphasise
        />
        <KpiCard
          label="Average composite score"
          value={fmtScore(kpi.avg_composite_score)}
          hint="All scored establishments, equally weighted"
        />
        <KpiCard
          label="Inspections in last 30 days"
          value={fmtInt(kpi.inspections_last_30_days)}
          hint="Real FSA inspections, synthetic priors excluded"
        />
      </section>

      <section className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2">
          <BoroughChoroplethShell geojson={geojson} boroughs={boroughs} points={points} />
        </div>
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Top 15 priority</CardTitle>
          </CardHeader>
          <CardContent className="px-0 pb-0">
            <WorklistTable rows={top15} variant="compact" />
          </CardContent>
        </Card>
      </section>

      <section>
        <Card>
          <CardHeader>
            <CardTitle>Top 50 priority establishments</CardTitle>
          </CardHeader>
          <CardContent className="px-0 pb-0">
            <WorklistTable rows={worklist} />
          </CardContent>
        </Card>
      </section>
    </>
  );
}
