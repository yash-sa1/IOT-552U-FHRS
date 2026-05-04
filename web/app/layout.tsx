import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "leaflet/dist/leaflet.css";
import "./globals.css";
import { Sidebar } from "@/components/Sidebar";
import { getKpiSummary } from "@/lib/queries";
import { fmtDateTime } from "@/lib/format";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

export const metadata: Metadata = {
  title: "LEHC Inspection Priorities",
  description:
    "Risk-based inspection prioritisation across the eight West and North-West London pilot boroughs.",
};

export const revalidate = 3600;

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  let updatedAt: string | null = null;
  try {
    const kpi = await getKpiSummary();
    updatedAt = fmtDateTime(kpi.computed_at);
  } catch {
    updatedAt = null;
  }

  return (
    <html lang="en" className={inter.variable}>
      <body className="font-sans bg-background text-text-primary">
        <div className="flex">
          <Sidebar updatedAt={updatedAt} />
          <main className="flex-1 min-w-0">
            <div className="mx-auto max-w-[1400px] px-8 py-8 space-y-6">{children}</div>
          </main>
        </div>
      </body>
    </html>
  );
}
