import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Schemas } from "@/lib/api";

type Point = Schemas["ChartPoint"];
const tick = { fill: "var(--muted-foreground)", fontSize: "0.8rem" };
const share = (v: number) => `${Math.round(v * 100)}%`;

/** A point above the limit is a red square and not only a red dot, so colour is not the only sign. */
function Dot({ cx, cy, payload }: { cx?: number; cy?: number; payload?: Point }) {
  if (cx == null || cy == null || !payload) return <g />;
  return payload.out_of_control ? <rect x={cx - 6} y={cy - 6} width={12} height={12} fill="var(--reject)" stroke="var(--card)" strokeWidth={2} />
    : <circle cx={cx} cy={cy} r={5} fill="var(--accent)" stroke="var(--card)" strokeWidth={2} />;
}

export function ControlChart({ points, limits, total, driftAfter }: {
  points: Point[]; limits?: Schemas["ChartLimits"] | null; total: number; driftAfter?: number;
}) {
  const line = (y: number, text: string, dashed: boolean) => (
    <ReferenceLine key={text} y={y} stroke={dashed ? "var(--reject)" : "var(--muted-foreground)"} strokeDasharray={dashed ? "6 4" : undefined}
      label={{ value: `${text} ${share(y)}`, position: dashed ? "insideTopLeft" : "insideBottomLeft", ...tick }} />
  );
  return (
    <div className="h-72" role="img" aria-label={`Share of pieces that did not pass, in groups of five. ${points.map((p) => `Up to piece ${p.end_piece}: ${share(p.p)}${p.out_of_control ? ", above the limit" : ""}`).join(". ")}`}>
      <ResponsiveContainer>
        <LineChart data={points} margin={{ left: -10, right: 16, top: 12, bottom: 4 }} accessibilityLayer={false}>
          <CartesianGrid vertical={false} stroke="var(--border)" />
          <XAxis dataKey="end_piece" type="number" domain={[0, total]} ticks={Array.from({ length: total / 5 + 1 }, (_, i) => i * 5)} tickLine={false} stroke="var(--control)" tick={tick} />
          <YAxis domain={[0, 1]} ticks={[0, 0.25, 0.5, 0.75, 1]} tickFormatter={share} tickLine={false} axisLine={false} tick={tick} />
          <Tooltip labelFormatter={(n) => `Up to piece ${n}`} formatter={(v) => [share(Number(v)), "Did not pass"]} itemStyle={{ color: "var(--foreground)" }}
            contentStyle={{ background: "var(--card)", border: "1px solid var(--control)", borderRadius: 8 }} />
          {limits && [line(limits.centre, "Average", false), line(limits.upper, "Upper limit", true)]}
          {driftAfter != null && <ReferenceLine x={driftAfter} stroke="var(--control)" strokeDasharray="2 4" label={{ value: "fault starts", position: "insideTopRight", ...tick }} />}
          <Line dataKey="p" stroke="var(--accent)" strokeWidth={2} isAnimationActive={false} dot={<Dot />} activeDot={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
