import { PageHeader } from "@/components/PageHeader";
import { getKpiSummary } from "@/lib/queries";
import { fmtDateTime } from "@/lib/format";

export const revalidate = 3600;

export default async function BusinessTypesPage() {
  const kpi = await getKpiSummary();
  return (
    <PageHeader
      title="Business type concentrations"
      description="Sectors that disproportionately produce low-rated venues, ranked for compliance targeting."
      refreshedAt={fmtDateTime(kpi.computed_at)}
    />
  );
}
