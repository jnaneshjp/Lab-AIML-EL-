import { useDesign, type Schemas } from "@/lib/api";
import { label } from "@/lib/utils";
import { DesignMap } from "./DesignMap";
import { ErrorState } from "./states";
import { Skeleton } from "./ui/skeleton";

/** Defects from the most to the least frequent. The running share stands beside the bars as a number: a second
 *  axis for it would make the chart harder to read. */
export function Pareto({ bars }: { bars: Schemas["ParetoBar"][] }) {
  if (!bars.length) return <p className="text-muted-foreground">No certain defects in these inspections.</p>;
  const most = bars[0].n;
  return (
    <table className="w-full">
      <thead className="text-sm text-muted-foreground">
        <tr><th scope="col" className="pb-2 text-left font-medium">Defect</th><th scope="col" className="pb-2 text-left font-medium">Count</th><th scope="col" className="pb-2 text-right font-medium whitespace-nowrap">Running share</th></tr>
      </thead>
      <tbody>
        {bars.map((b) => (
          <tr key={b.type}>
            <td className="w-px py-1.5 pr-4 whitespace-nowrap">{label(b.type)}</td>
            <td className="py-1.5">
              <span className="flex items-center gap-2">
                <span className="h-5 rounded-r bg-accent" style={{ width: `${(85 * b.n) / most}%` }} />
                <span className="font-mono tabular-nums">{b.n}</span>
              </span>
            </td>
            <td className="w-px py-1.5 pl-4 text-right font-mono whitespace-nowrap text-muted-foreground tabular-nums">{Math.round(b.cumulative_share * 100)}%</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Which defects happen in which design. A stronger cell means more; it stops at 60% blue, so the number stays readable. */
export function DefectsByDesign({ rows }: { rows: Schemas["DesignDefects"][] }) {
  if (!rows.length) return <p className="text-muted-foreground">No certain defects in these inspections.</p>;
  const total = (key: "design_id" | "type", v: string) => rows.filter((r) => r[key] === v).reduce((sum, r) => sum + r.n, 0);
  const names = (key: "design_id" | "type") => [...new Set(rows.map((r) => r[key]))].sort((a, b) => total(key, b) - total(key, a));
  const most = Math.max(...rows.map((r) => r.n));
  const types = names("type");
  return (
    <div className="relative overflow-x-auto">
      <table className="w-full border-separate border-spacing-0.5 text-center">
        <thead className="text-sm text-muted-foreground">
          <tr><th scope="col" className="text-left font-medium">Design</th>{types.map((t) => <th key={t} scope="col" className="px-1 pb-1 font-medium">{label(t)}</th>)}</tr>
        </thead>
        <tbody>
          {names("design_id").map((d) => (
            <tr key={d}>
              <th scope="row" className="pr-3 text-left font-medium whitespace-nowrap">{d}</th>
              {types.map((t) => {
                const n = rows.find((r) => r.design_id === d && r.type === t)?.n ?? 0;
                const share = n / most;
                return (
                  <td key={t} className="h-10 min-w-14 rounded-md font-mono tabular-nums"
                    style={{ background: `color-mix(in oklab, var(--accent) ${Math.round(share * 60)}%, var(--background))` }}>
                    {n}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** How often each stone position was not in order, drawn on the design. */
export function SlotRates({ design, rates }: { design: string; rates: Schemas["SlotRate"][] }) {
  const detail = useDesign(design);
  if (detail.isError) return <ErrorState error={detail.error} retry={() => detail.refetch()} />;
  if (!detail.data) return <Skeleton className="aspect-4/3" />;
  const mine = rates.filter((r) => r.design_id === design);
  const top = Math.max(...mine.map((r) => r.not_ok_rate), 0);
  const worst = [...mine].filter((r) => r.not_ok_rate > 0).sort((a, b) => b.not_ok_rate - a.not_ok_rate).slice(0, 5);
  const share = (x: number) => `${Math.round(x * 100)}%`;
  return (
    <div className="grid items-center gap-5 sm:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
      <DesignMap image={detail.data.golden_url} size={detail.data.spec.canonical_size} slots={detail.data.spec.slots}
        alt={`${design}: share of inspections in which a slot was not in order. ${worst.map((r) => `${r.slot_id} ${share(r.not_ok_rate)}`).join(", ")}`}
        mark={(s) => {
          const r = mine.find((x) => x.slot_id === s.slot_id);
          if (!r?.not_ok_rate) return { stroke: "#ffffffaa" };
          return { fill: "#2a3cff", opacity: 0.2 + (0.75 * r.not_ok_rate) / top, label: s.slot_id, title: `${s.slot_id}: ${share(r.not_ok_rate)} of ${r.n}` };
        }} />
      <div>
        <h3 className="mb-2">{worst.length ? "Slots with the most trouble" : "Every slot was in order"}</h3>
        <ol className="space-y-1.5">
          {worst.map((r) => (
            <li key={r.slot_id} className="flex justify-between gap-3">
              <span><span className="font-mono">{r.slot_id}</span> <span className="text-muted-foreground">{r.role}</span></span>
              <span className="font-mono tabular-nums">{share(r.not_ok_rate)} <span className="text-muted-foreground">of {r.n}</span></span>
            </li>
          ))}
        </ol>
        <p className="mt-3 text-sm text-muted-foreground">A stronger blue means the slot was not in order more often. Slots that could not be checked count as well.</p>
      </div>
    </div>
  );
}
