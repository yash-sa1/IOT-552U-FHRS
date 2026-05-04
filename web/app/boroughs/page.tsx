import { PageHeader } from "@/components/PageHeader";
import { getKpiSummary } from "@/lib/queries";
import { fmtDateTime } from "@/lib/format";

export const revalidate = 3600;

export default async function BoroughsPage() {
  const kpi = await getKpiSummary();
  return (
    <PageHeader
      title="Cross-borough comparison"
      description="Inspection coverage and rating outcomes across the eight pilot boroughs."
      refreshedAt={fmtDateTime(kpi.computed_at)}
    />
  );
}
