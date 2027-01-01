import { FileJson, Plus } from "lucide-react";
import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { SourceBadge } from "@/components/badges";
import { DesignMap } from "@/components/DesignMap";
import { PageHeader } from "@/components/PageHeader";
import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useDesign, useDesigns } from "@/lib/api";
import { label } from "@/lib/utils";

/** Where the reference of a design came from, as a data source. */
const sourceOf = (source: string) => (source === "synthetic-cad" ? ["synthetic"] : []);

export function Designs() {
  const [params, setParams] = useSearchParams();
  const designs = useDesigns();
  const id = params.get("id") ?? (designs.data?.some((d) => d.design_id === "HALO-01") ? "HALO-01" : designs.data?.[0]?.design_id);
  return (
    <div className="space-y-6 projector:space-y-4">
      <PageHeader title="Design library" about="Every design the system can check, with the place of each stone."
        idea={["Design-aware inspection", "A normal detector only says what it sees. We also store what should be there, so the system can name the exact stone that is missing."]}>
        <Button asChild variant="primary"><Link to="/designs/new"><Plus aria-hidden /> Add a design</Link></Button>
      </PageHeader>
      {designs.isError ? <ErrorState error={designs.error} retry={() => designs.refetch()} /> : (
        <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-6 projector:gap-4 lg:grid-cols-[18rem_minmax(0,1fr)]">
          <ul className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-1">
            {designs.data?.map((d) => (
              <li key={d.design_id}>
                <button type="button" aria-current={d.design_id === id} onClick={() => setParams({ id: d.design_id }, { replace: true })}
                  className="flex w-full items-center gap-3 rounded-2xl bg-card p-2 text-left hover:bg-muted aria-[current=true]:bg-foreground aria-[current=true]:text-background">
                  <img src={`/pieces/${d.design_id}.jpg`} alt="" className="size-14 shrink-0 rounded-xl object-cover" onError={(e) => { e.currentTarget.onerror = null; e.currentTarget.src = d.golden_url; }} />
                  <span className="min-w-0"><span className="block font-medium">{d.design_id}</span><span className="block truncate text-sm opacity-80">{d.name}</span></span>
                </button>
              </li>
            )) ?? <li><Skeleton className="h-96" /></li>}
          </ul>
          {id && <Detail key={id} id={id} />}
        </div>
      )}
    </div>
  );
}

function Detail({ id }: { id: string }) {
  const design = useDesign(id);
  const [picked, setPicked] = useState<string | null>(null);
  if (design.isError) return <ErrorState error={design.error} retry={() => design.refetch()} />;
  if (!design.data) return <Skeleton className="h-96" />;
  const { spec, golden_url } = design.data;
  const facts = [["Stones", spec.slots.length], ["Kind", label(spec.category)], ["Metal", spec.metal && label(spec.metal)], ["Version", spec.version]] as const;
  return (
    <div className="space-y-6 projector:space-y-4">
      <Card className="dark bg-background">
        <CardHeader title={spec.name}><SourceBadge sources={sourceOf(spec.source)} /></CardHeader>
        {spec.held_out && <p className="mb-4 border-l-3 border-review pl-3">Held out: the models never saw this design in training. It tests whether the system can handle a new design.</p>}
        <DesignMap image={golden_url} size={spec.canonical_size} slots={spec.slots} alt={`${spec.name} with ${spec.slots.length} numbered stones`} onSlot={setPicked}
          mark={(s) => ({ stroke: s.slot_id === picked ? "var(--slot-uncertain)" : "var(--slot-ok)", strong: s.slot_id === picked, label: s.slot_id })} />
        <dl className="mt-4 flex flex-wrap gap-x-8 gap-y-2">
          {facts.map(([name, value]) => value != null && <div key={name}><dt className="text-sm text-muted-foreground">{name}</dt><dd className="font-medium">{value}</dd></div>)}
        </dl>
      </Card>
      <Card>
        <CardHeader title="Stone positions">
          <Button asChild><a download={`${id}.json`} href={`data:application/json,${encodeURIComponent(JSON.stringify(spec, null, 2))}`}><FileJson aria-hidden /> Export</a></Button>
        </CardHeader>
        <div tabIndex={0} role="region" aria-label="Stone slots" className="relative max-h-96 overflow-auto">
          <table className="w-full text-left whitespace-nowrap">
            <thead className="sticky top-0 border-b bg-card text-sm text-muted-foreground"><tr>{["Slot", "Role", "Shape", "Colour", "May be off by", "Size may differ by"].map((h) => <th key={h} scope="col" className="py-2 pr-4 font-medium">{h}</th>)}</tr></thead>
            <tbody className="divide-y">
              {spec.slots.map((s) => (
                <tr key={s.slot_id} onClick={() => setPicked(s.slot_id)} className={s.slot_id === picked ? "bg-muted" : ""}>
                  <td className="py-2 pr-4 font-mono">{s.slot_id}</td><td className="pr-4">{label(s.role)}</td><td className="pr-4">{label(s.shape!)}</td>
                  <td className="pr-4"><span className="inline-flex items-center gap-2"><span aria-hidden className="size-4 rounded-full border border-control" style={{ background: s.colour }} />{label(s.colour_name!)}</span></td>
                  <td className="pr-4 font-mono">{Math.round(s.tol_offset! * 100)}%</td><td className="font-mono">{Math.round(s.tol_size! * 100)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-3 text-sm text-muted-foreground">The two limits are shares of the stone's own diameter.</p>
      </Card>
    </div>
  );
}
