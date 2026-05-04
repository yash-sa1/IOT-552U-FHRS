"use client";

import { Bar, BarChart, Cell, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

export type BusinessTypeBarRow = {
  type_name: string;
  risk_class: number;
  pct_low_rated: number | null;
  count_establishments: number;
};

const RISK_CLASS_FILL: Record<number, string> = {
  1: "#3F4A66",
  2: "#5C6783",
  3: "#8A95AD",
  4: "#F5A524",
  5: "#C92A2A",
};

const tooltipStyle = {
  backgroundColor: "#131A2B",
  border: "1px solid #1E2A44",
  borderRadius: 8,
  padding: "6px 10px",
  fontSize: 12,
  color: "#E6ECF5",
};

export function BusinessTypeBars({ data }: { data: BusinessTypeBarRow[] }) {
  const sorted = [...data].sort((a, b) => (b.pct_low_rated ?? 0) - (a.pct_low_rated ?? 0));
  return (
    <ResponsiveContainer width="100%" height={Math.max(420, sorted.length * 36)}>
      <BarChart data={sorted} layout="vertical" margin={{ top: 8, right: 56, bottom: 8, left: 12 }}>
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
          dataKey="type_name"
          stroke="#5C6783"
          tick={{ fontSize: 12, fill: "#E6ECF5" }}
          tickLine={false}
          axisLine={false}
          width={210}
        />
        <Tooltip
          cursor={{ fill: "rgba(245,165,36,0.08)" }}
          contentStyle={tooltipStyle}
          labelStyle={{ color: "#8A95AD", marginBottom: 2 }}
          formatter={(v, _n, ctx) => {
            const row = ctx?.payload as BusinessTypeBarRow | undefined;
            const txt = typeof v === "number" ? v.toFixed(2) : v;
            return [`${txt}%  (n=${row?.count_establishments ?? 0}, risk class ${row?.risk_class ?? "?"})`, "Low rated"];
          }}
        />
        <Bar dataKey="pct_low_rated" radius={[0, 4, 4, 0]}>
          {sorted.map((row) => (
            <Cell key={row.type_name} fill={RISK_CLASS_FILL[row.risk_class] ?? "#5C6783"} />
          ))}
          <LabelList
            dataKey="pct_low_rated"
            position="right"
            fill="#8A95AD"
            fontSize={11}
            formatter={(v) => (typeof v === "number" ? `${v.toFixed(1)}%` : "")}
          />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
