import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { cn } from "@/lib/cn";

export function KpiCard({
  label,
  value,
  hint,
  emphasise = false,
}: {
  label: string;
  value: string;
  hint?: string;
  emphasise?: boolean;
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{label}</CardTitle>
      </CardHeader>
      <CardContent>
        <div className={cn("text-kpi num", emphasise ? "text-accent" : "text-text-primary")}>{value}</div>
        {hint ? <div className="mt-1 text-xs text-text-tertiary">{hint}</div> : null}
      </CardContent>
    </Card>
  );
}
