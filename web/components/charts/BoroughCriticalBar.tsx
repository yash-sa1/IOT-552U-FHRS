"use client";

import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

export type BoroughCriticalRow = { authority_name: string; pct_critical_overdue: number | null };

const tooltipStyle = {
  backgroundColor: "#131A2B",
  border: "1px solid #1E2A44",
  borderRadius: 8,
  padding: "6px 10px",
  fontSize: 12,
  color: "#E6ECF5",
};

export function BoroughCriticalBar({ data }: { data: BoroughCriticalRow[] }) {
  const sorted = [...data].sort(
    (a, b) => (b.pct_critical_overdue ?? 0) - (a.pct_critical_overdue ?? 0),
  );
  const top = sorted[0]?.authority_name;
  return (
    <ResponsiveContainer width="100%" height={Math.max(280, sorted.length * 36)}>
      <BarChart data={sorted} layout="vertical" margin={{ top: 8, right: 24, bottom: 8, left: 12 }}>
        <XAxis
          type="number"
          stroke="#5C6783"
          tick={{ fontSize: 11, fill: "#8A95AD" }}
          tickLine={false}
          axisLine={{ stroke: "#1E2A44" }}
          tickFormatter={(v) => `${v}%`}
        />
        <YAxis
          type="category"
          dataKey="authority_name"
          stroke="#5C6783"
          tick={{ fontSize: 12, fill: "#E6ECF5" }}
          tickLine={false}
          axisLine={false}
          width={170}
        />
        <Tooltip
          cursor={{ fill: "rgba(245,165,36,0.08)" }}
          contentStyle={tooltipStyle}
          labelStyle={{ color: "#8A95AD", marginBottom: 2 }}
          formatter={(v) => [`${typeof v === "number" ? v.toFixed(2) : v}%`, "Critical overdue"]}
        />
        <Bar dataKey="pct_critical_overdue" radius={[0, 4, 4, 0]}>
          {sorted.map((row) => (
            <Cell key={row.authority_name} fill={row.authority_name === top ? "#F5A524" : "#E6ECF5"} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
