import { Database } from "lucide-react";
import { useState } from "react";
import { SourceBadge } from "@/components/badges";
import { DailyChart, DecisionMix } from "@/components/DecisionCharts";
import { DefectsByDesign, Pareto, SlotRates } from "@/components/DefectCharts";
import { SelectField, SOURCES } from "@/components/Field";
import { KpiCard } from "@/components/KpiCard";
import { PageHeader } from "@/components/PageHeader";
import { EmptyState, ErrorState } from "@/components/states";
import { Card, CardHeader } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useAnalytics, useDesigns } from "@/lib/api";
import { percent } from "@/lib/utils";

/** One row of filters for the whole screen, so two charts can never describe different pieces. */
export function Analytics() {
  const [source, setSource] = useState("");
  const [design, setDesign] = useState("");
  const [map, setMap] = useState("");
  const designs = useDesigns().data;
  const analytics = useAnalytics({ source, design });
  const d = analytics.data;
  // the map can only show one design: the chosen one, or the one with the most inspections
  const pieces = new Map<string, number>();
  d?.slot_rates.forEach((r) => pieces.set(r.design_id, Math.max(pieces.get(r.design_id) ?? 0, r.n)));
  const inspected = [...pieces.keys()].sort((a, b) => pieces.get(b)! - pieces.get(a)!);
  const shown = design || (inspected.includes(map) ? map : inspected[0]);
  const shared = { loading: !d, sources: d?.data_sources ?? [] };
  const badge = <SourceBadge sources={d?.data_sources ?? []} />;
  return (
    <div className="space-y-6 projector:space-y-4">
      <PageHeader title="Analytics" about="Which defects happen most, in which designs and at which stone positions."
        idea={["From single pieces to patterns", "One defect is an accident. The same defect at the same slot again and again points to a tool or a step that needs repair."]} />
      <Card className="grid gap-4 sm:grid-cols-2 lg:max-w-2xl">
        <SelectField label="Data source" all="All sources" value={source} onChange={setSource} options={SOURCES} />
        <SelectField label="Design" all="All designs" value={design} onChange={setDesign} options={designs?.map((x) => x.design_id) ?? []} />
      </Card>
      {analytics.isError ? <ErrorState error={analytics.error} retry={() => analytics.refetch()} />
        : d?.kpis.inspections === 0 ? (
          <EmptyState icon={<Database aria-hidden />} title="No inspections here"><p>Nothing has been saved for this choice yet. Pick another filter, or save an inspection first.</p></EmptyState>
        ) : (
          <>
            <section aria-label="Key figures" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <KpiCard {...shared} title="Inspections" hint="Saved in the database" value={d?.kpis.inspections} />
              <KpiCard {...shared} title="First-pass yield" hint="Passed without a person" value={d?.kpis.first_pass_yield} format={percent} />
              <KpiCard {...shared} title="Review rate" hint="Sent to a person" value={d?.kpis.review_rate} format={percent} />
              <KpiCard {...shared} title="Override rate" hint="Automatic decisions a person changed" value={d?.reviews.override_rate} format={percent} sources={d?.reviews.data_sources ?? []} />
            </section>
            {!d ? <Skeleton className="h-96" /> : (
              <div className="grid gap-6 projector:gap-4 lg:grid-cols-2">
                <Card><CardHeader title="Most frequent defects">{badge}</CardHeader><Pareto bars={d.pareto} /></Card>
                <Card><CardHeader title="Decisions">{badge}</CardHeader><DecisionMix mix={d.decision_mix} /></Card>
                <Card id="slot-rates" className="lg:col-span-2">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <CardHeader title="Where on the piece">{badge}</CardHeader>
                    {!design && <SelectField label="Show design" value={shown} onChange={setMap} options={inspected} className="mb-4 w-44" />}
                  </div>
                  {shown && <SlotRates design={shown} rates={d.slot_rates} />}
                </Card>
                <Card><CardHeader title="Defects in each design">{badge}</CardHeader><DefectsByDesign rows={d.by_design} /></Card>
                <Card><CardHeader title="Inspections per day">{badge}</CardHeader><DailyChart trend={d.trend} /></Card>
              </div>
            )}
          </>
        )}
    </div>
  );
}
