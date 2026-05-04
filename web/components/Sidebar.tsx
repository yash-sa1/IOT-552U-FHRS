"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { LayoutGrid, MapPinned, Boxes } from "lucide-react";
import { cn } from "@/lib/cn";

const NAV = [
  { href: "/",                 label: "Worklist",        icon: LayoutGrid },
  { href: "/boroughs",         label: "Boroughs",        icon: MapPinned },
  { href: "/business-types",   label: "Business Types",  icon: Boxes },
];

export function Sidebar({ updatedAt }: { updatedAt: string | null }) {
  const pathname = usePathname();
  return (
    <aside className="sticky top-0 h-screen w-60 shrink-0 border-r border-line bg-background flex flex-col">
      <div className="px-5 py-6 flex items-center gap-3">
        <div className="h-8 w-8 rounded-md border border-line bg-surface flex items-center justify-center text-accent font-semibold tracking-tight">
          L
        </div>
        <div className="flex flex-col leading-tight">
          <span className="text-sm font-semibold text-text-primary">LEHC</span>
          <span className="text-[11px] text-text-tertiary">Inspection Priorities</span>
        </div>
      </div>

      <nav className="px-3 mt-2 flex-1">
        <ul className="space-y-1">
          {NAV.map(({ href, label, icon: Icon }) => {
            const active = href === "/" ? pathname === "/" : pathname.startsWith(href);
            return (
              <li key={href}>
                <Link
                  href={href}
                  className={cn(
                    "flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors",
                    active
                      ? "bg-surface text-text-primary"
                      : "text-text-secondary hover:bg-surface hover:text-text-primary",
                  )}
                >
                  <Icon className="h-4 w-4" />
                  {label}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>

      <div className="px-5 py-4 border-t border-line text-[11px] text-text-tertiary">
        <div>Data updated</div>
        <div className="text-text-secondary num">{updatedAt ?? "unknown"}</div>
      </div>
    </aside>
  );
}
