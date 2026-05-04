export function PageHeader({
  title,
  description,
  refreshedAt,
}: {
  title: string;
  description: string;
  refreshedAt: string | null;
}) {
  return (
    <header className="flex items-end justify-between gap-6 pb-6 border-b border-line">
      <div className="space-y-1">
        <h1 className="text-2xl font-semibold tracking-tight text-text-primary">{title}</h1>
        <p className="text-sm text-text-secondary max-w-2xl">{description}</p>
      </div>
      <div className="text-right text-[11px] text-text-tertiary">
        <div>Last refreshed</div>
        <div className="text-text-secondary num">{refreshedAt ?? "unknown"}</div>
      </div>
    </header>
  );
}
