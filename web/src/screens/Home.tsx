import { CirclePlay, Database, ScanSearch } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { DecisionBadge, SourceBadge } from "@/components/badges";
import { DailyChart, DecisionMix } from "@/components/DecisionCharts";
import { KpiCard } from "@/components/KpiCard";
import { EmptyState, ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { CONCEPTS } from "@/concepts";
import { useAnalytics, useDesigns, useHealth, useRecent, type Schemas } from "@/lib/api";
import { useSettings } from "@/lib/settings";
import { label, percent, shortDate } from "@/lib/utils";

export function Home() {
  const analytics = useAnalytics();
  const data = analytics.data;
  const { projector } = useSettings();
  const empty = data?.kpis.inspections === 0;
  return (
    <div className="space-y-6 projector:space-y-4">
      <Hero />
      <Ideas />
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

function Hero() {
  const { designId, setDesignId } = useSettings();
  const designs = useDesigns().data;
  const design = designs?.find((d) => d.design_id === designId);
  const health = useHealth().data;
  return (
    <Card className="dark relative overflow-hidden bg-background p-0">
      <div className="grid items-center md:grid-cols-[6fr_5fr]">
        <div className="space-y-5 p-6 lg:p-10 projector:space-y-4 projector:lg:p-6">
          <h1 className="text-5xl leading-[1.05] lg:text-6xl projector:lg:text-5xl">Every stone, checked against its design</h1>
          <p className="max-w-prose text-lg text-muted-foreground">
            JewelInspect finds missing, misplaced and wrong stones, explains each decision, and sends uncertain pieces to a person.
          </p>
          <div className="flex flex-wrap gap-3">
            <Button asChild variant="primary" size="lg">
              <Link to="/inspect"><ScanSearch aria-hidden /> Inspect a piece</Link>
            </Button>
            <Button asChild size="lg">
              <Link to="/demo"><CirclePlay aria-hidden /> Start demo</Link>
            </Button>
          </div>
          {health?.warnings.map((w) => (
            <p key={w} className="border-l-3 border-review pl-3 text-sm">{w}</p>
          ))}
        </div>
        <figure className="relative h-full min-h-72 max-md:hidden">
          {design && <PieceImage key={design.design_id} design={design} className="absolute inset-0 size-full object-cover" />}
          {/* fades the velvet into the panel */}
          <div aria-hidden className="absolute inset-0 bg-linear-to-r from-background via-transparent via-35%" />
          <figcaption className="absolute right-4 bottom-3 rounded-md bg-black/70 px-3 py-1.5 text-sm">
            {design ? `${design.name}, ${design.stones} ${design.stones === 1 ? "stone" : "stones"}` : "Loading design"}
          </figcaption>
        </figure>
      </div>
      <div className="flex gap-2 overflow-x-auto border-t p-3 projector:hidden" role="group" aria-label="Choose a design">
        {designs?.map((d) => (
          <button key={d.design_id} type="button" aria-pressed={d.design_id === designId} title={d.name} onClick={() => setDesignId(d.design_id)}
            className="min-w-20 flex-1 overflow-hidden rounded-lg border-2 border-transparent opacity-75 transition duration-200 hover:opacity-100 aria-pressed:border-gold aria-pressed:opacity-100">
            <PieceImage design={d} className="aspect-4/3 w-full object-cover" />
            <span className="block py-1 text-center font-mono text-xs">{d.design_id}</span>
          </button>
        ))}
      </div>
    </Card>
  );
}

/** Our own render on velvet; a design added on this computer has none, so its reference image is used. */
function PieceImage({ design, className }: { design: Schemas["DesignSummary"]; className: string }) {
  const [src, setSrc] = useState(`/pieces/${design.design_id}.jpg`);
  return <img src={src} alt={`${design.name}, computer-made image`} onError={() => setSrc(design.golden_url)} className={className} />;
}

/** The seven AIML ideas in the order they run. This is the map of the whole talk. */
function Ideas() {
  return (
    <section aria-labelledby="ideas">
      <h2 id="ideas" className="mb-3 text-3xl">How the AI checks one piece</h2>
      <ol className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-7 projector:hidden">
        {CONCEPTS.map(({ stage, step, icon: Icon, idea }, i) => (
          <li key={stage} className="rounded-card border bg-card p-4 shadow-card">
            <div className="mb-3 flex items-center justify-between">
              <Icon aria-hidden className="size-6 text-gold" />
              <span className="font-mono text-sm text-muted-foreground">{i + 1}</span>
            </div>
            <h3>{step}</h3>
            <p className="mt-1 text-sm text-muted-foreground">{idea}</p>
          </li>
        ))}
      </ol>
      <ol className="hidden flex-wrap gap-2 projector:flex">
        {CONCEPTS.map(({ stage, step }, i) => <li key={stage} className="rounded-lg border bg-card px-3 py-1">{i + 1}. {step}</li>)}
      </ol>
    </section>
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
