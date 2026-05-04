import { PageHeader } from "@/components/PageHeader";
import { getKpiSummary } from "@/lib/queries";
import { fmtDateTime } from "@/lib/format";

export const revalidate = 3600;

export default async function WorklistPage() {
  const kpi = await getKpiSummary();
  return (
    <PageHeader
      title="Officer worklist"
      description="Live establishments ranked by composite priority score across the eight pilot boroughs."
      refreshedAt={fmtDateTime(kpi.computed_at)}
    />
  );
}
