import { Database, ScanSearch } from "lucide-react";
import { Link } from "react-router";
import { DecisionBadge, SourceBadge } from "@/components/badges";
import { DailyChart, DecisionMix } from "@/components/DecisionCharts";
import { KpiCard } from "@/components/KpiCard";
import { EmptyState, ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useAnalytics, useHealth, useRecent } from "@/lib/api";
import { useSettings } from "@/lib/settings";
import { label, percent, shortDate } from "@/lib/utils";

export function Dashboard() {
  const analytics = useAnalytics();
  const data = analytics.data;
  const health = useHealth().data;
  const { projector } = useSettings();
  const empty = data?.kpis.inspections === 0;
  return (
    <div className="space-y-6 projector:space-y-4">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-4xl">Dashboard</h1>
          <p className="mt-1 text-lg text-muted-foreground">What has been inspected so far, and what was decided.</p>
        </div>
        <Button asChild variant="primary"><Link to="/inspect"><ScanSearch aria-hidden /> Inspect a piece</Link></Button>
      </header>
      {health?.warnings.map((w) => <p key={w} className="border-l-3 border-review pl-3 text-sm">{w}</p>)}
      {analytics.isError ? (
        <ErrorState error={analytics.error} retry={() => analytics.refetch()} />
      ) : empty ? (
        <EmptyState icon={<Database aria-hidden />} title="No inspections yet">
          <p>Inspect a piece, or fill the app with labelled demo data by running this in a terminal:</p>
          <code className="inline-block rounded-lg bg-muted px-3 py-2 font-mono text-sm text-foreground">
            python -m jewelinspect demo seed
          </code>
        </EmptyState>
      ) : (
        <>
          <Kpis data={data} />
          {!projector && <div className="grid gap-6 xl:grid-cols-[2fr_1fr]">
            <Card>
              <CardHeader title="Inspections per day"><SourceBadge sources={data?.data_sources ?? []} /></CardHeader>
              {data ? <DailyChart trend={data.trend} /> : <Skeleton className="h-64" />}
            </Card>
            <Card>
              <CardHeader title="Decisions"><SourceBadge sources={data?.data_sources ?? []} /></CardHeader>
              {data ? <DecisionMix mix={data.decision_mix} /> : <Skeleton className="h-64" />}
            </Card>
          </div>}
          <Recent />
        </>
      )}
    </div>
  );
}

function Kpis({ data }: { data: ReturnType<typeof useAnalytics>["data"] }) {
  const k = data?.kpis;
  const shared = { loading: !data, sources: data?.data_sources ?? [] };
  return (
    <section aria-label="Key figures" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <KpiCard {...shared} title="Inspections" hint="Saved in the database" value={k?.inspections} />
      <KpiCard {...shared} title="First-pass yield" hint="Passed without a person" value={k?.first_pass_yield} format={percent} />
      <KpiCard {...shared} title="Review rate" hint="Sent to a person" value={k?.review_rate} format={percent} />
      <KpiCard {...shared} title="Top defect" hint="Found most often" value={k?.top_defect && label(k.top_defect)} />
    </section>
  );
}

function Recent() {
  const recent = useRecent(6);
  if (recent.isError) return <ErrorState error={recent.error} retry={() => recent.refetch()} />;
  return (
    <Card>
      <CardHeader title="Recent inspections" />
      {!recent.data ? (
        <Skeleton className="h-72" />
      ) : (
        // "relative" keeps the hidden screen-reader labels inside the scrolling area
        <div className="relative overflow-x-auto">
          <table className="w-full text-left">
            <thead className="border-b text-sm text-muted-foreground">
              <tr>
                {["Piece", "Design", "Decision", "Quality", "Stones", "Source", "Time"].map((h) => (
                  <th key={h} scope="col" className="py-2 pr-4 font-medium last:pr-0 projector:last:hidden">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y">
              {recent.data.items.map((i) => (
                <tr key={i.inspection_id} className="whitespace-nowrap">
                  <td className="py-3 pr-4 font-medium">{i.piece_id ?? "No piece id"}</td>
                  <td className="pr-4">{i.design_id}</td>
                  <td className="pr-4"><DecisionBadge decision={i.decision} /></td>
                  <td className="pr-4 font-mono tabular-nums">{Math.round(i.quality_score)}</td>
                  <td className="pr-4 font-mono tabular-nums">{i.found_count}/{i.expected_count}</td>
                  <td className="pr-4"><SourceBadge sources={[i.data_source]} /></td>
                  <td className="text-muted-foreground projector:hidden">{shortDate(i.timestamp)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}
