import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Decision, Schemas } from "@/lib/api";
import { DecisionBadge } from "./badges";

const ORDER: Decision[] = ["PASS", "REVIEW", "REWORK", "REJECT"];
const COLOUR = { PASS: "var(--pass)", REVIEW: "var(--review)", REWORK: "var(--rework)", REJECT: "var(--reject)" };

/** Share of each decision as one bar. The list below holds the exact numbers, so colour is never needed to read it. */
export function DecisionMix({ mix, only = ORDER }: { mix: Record<string, number>; only?: Decision[] }) {
  const total = ORDER.reduce((sum, d) => sum + (mix[d] ?? 0), 0);
  return (
    <div className="space-y-5">
      <div aria-hidden className="flex h-5 gap-0.5 overflow-hidden rounded">
        {only.filter((d) => mix[d]).map((d) => (
          <div key={d} style={{ flexGrow: mix[d], background: COLOUR[d] }} />
        ))}
      </div>
      <ul className="space-y-2.5">
        {only.map((d) => (
          <li key={d} className="flex items-center justify-between gap-3">
            <DecisionBadge decision={d} />
            <span className="font-mono tabular-nums">
              {mix[d] ?? 0}
              <span className="ml-2 inline-block w-12 text-right text-muted-foreground">
                {total ? Math.round((100 * (mix[d] ?? 0)) / total) : 0}%
              </span>
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Every calendar day from the first to the last, so that a day without inspections shows as a gap. */
function everyDay(trend: Schemas["TrendDay"][]): Schemas["TrendDay"][] {
  if (trend.length === 0) return [];
  const known = new Map(trend.map((t) => [t.day, t]));
  const days = [];
  const last = new Date(trend[trend.length - 1].day);
  for (const d = new Date(trend[0].day); d <= last; d.setUTCDate(d.getUTCDate() + 1)) {
    const day = d.toISOString().slice(0, 10);
    days.push(known.get(day) ?? { day, n: 0, pass_rate: 0, decisions: {} });
  }
  return days;
}

/** Inspections per day, stacked by decision (same colours and order as the bar above). */
export function DailyChart({ trend }: { trend: Schemas["TrendDay"][] }) {
  const day = (iso: string) => new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short" });
  return (
    <div className="h-64" role="img" aria-label={`Inspections per day, ${trend.map((t) => `${day(t.day)}: ${t.n}`).join(", ")}`}>
      <ResponsiveContainer>
        <BarChart data={everyDay(trend)} margin={{ left: -20, right: 0, top: 4, bottom: 0 }} accessibilityLayer={false}>
          <CartesianGrid vertical={false} stroke="var(--border)" />
          <XAxis dataKey="day" tickFormatter={day} tickLine={false} stroke="var(--control)" tick={{ fill: "var(--muted-foreground)", fontSize: "0.8rem" }} />
          <YAxis allowDecimals={false} tickLine={false} axisLine={false} tick={{ fill: "var(--muted-foreground)", fontSize: "0.8rem" }} />
          <Tooltip labelFormatter={(d) => day(String(d))} cursor={{ fill: "var(--muted)" }}
            itemStyle={{ color: "var(--foreground)" }}
            contentStyle={{ background: "var(--card)", border: "1px solid var(--control)", borderRadius: 8 }} />
          {ORDER.map((d) => (
            <Bar key={d} name={d} stackId="day" maxBarSize={36} isAnimationActive={false}
              dataKey={(t: Schemas["TrendDay"]) => t.decisions[d] ?? 0} fill={COLOUR[d]} stroke="var(--card)" strokeWidth={1} />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
