"use client";

import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

export type RatingPoint = { rating: string; count: number };

const tooltipStyle = {
  backgroundColor: "#131A2B",
  border: "1px solid #1E2A44",
  borderRadius: 8,
  padding: "6px 10px",
  fontSize: 12,
  color: "#E6ECF5",
};

export function RatingDistributionMini({ data }: { data: RatingPoint[] }) {
  return (
    <ResponsiveContainer width="100%" height={120}>
      <BarChart data={data} margin={{ top: 6, right: 4, bottom: 0, left: 4 }}>
        <XAxis
          dataKey="rating"
          stroke="#5C6783"
          tick={{ fontSize: 10, fill: "#8A95AD" }}
          tickLine={false}
          axisLine={{ stroke: "#1E2A44" }}
        />
        <YAxis hide />
        <Tooltip
          cursor={{ fill: "rgba(245,165,36,0.08)" }}
          contentStyle={tooltipStyle}
          labelStyle={{ color: "#8A95AD", marginBottom: 2 }}
          formatter={(v) => [`${v}`, "establishments"]}
          labelFormatter={(l) => `Rating ${l}`}
        />
        <Bar dataKey="count" fill="#E6ECF5" radius={[3, 3, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  );
}
