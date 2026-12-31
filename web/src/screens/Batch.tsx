import { useQuery, useQueryClient } from "@tanstack/react-query";
import { FileDown, FolderOpen, Images, Plus, Square, Table2 } from "lucide-react";
import * as motion from "motion/react-client";
import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { DecisionBadge, SourceBadge } from "@/components/badges";
import { DecisionMix } from "@/components/DecisionCharts";
import { Pareto, SlotRates } from "@/components/DefectCharts";
import { Field, SelectField, SOURCES, type Source } from "@/components/Field";
import { InspectionTable } from "@/components/InspectionTable";
import { KpiCard } from "@/components/KpiCard";
import { PageHeader } from "@/components/PageHeader";
import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { get, useAnalytics, useDesigns, useInspections, useSamples, type Schemas } from "@/lib/api";
import { events } from "@/lib/stream";
import { cn, percent, shortDate } from "@/lib/utils";

type Piece = Schemas["BatchEvent"];
type Job = { files: File[]; design: string; source: Source; name: string };

// Our own rendered rings are small in their pictures, so tiles zoom in. A real photo is shown as it was taken.
/** The finished batch is named in the address (?id=…), so a reload or a link shows it again. */
export function Batch() {
  const [params, setParams] = useSearchParams();
  const id = params.get("id");
  const client = useQueryClient();
  const [pieces, setPieces] = useState<Piece[] | null>(null); // set while a batch is running
  const [total, setTotal] = useState(0);
  const [error, setError] = useState<Error | null>(null);
  const abort = useRef<AbortController>(null);
  useEffect(() => () => abort.current?.abort(), []); // leaving the screen stops the batch

  const run = async (job: Job) => {
    const body = new FormData();
    job.files.forEach((f) => body.append("files", f));
    body.set("design_id", job.design);
    body.set("data_source", job.source);
    if (job.name) body.set("batch_id", job.name);
    abort.current = new AbortController();
    setError(null);
    setPieces([]);
    setTotal(job.files.length);
    try {
      for await (const event of events<{ piece: Piece; done: Schemas["BatchDone"] }>("/api/batch", { method: "POST", body, signal: abort.current.signal })) {
        if (event[0] === "done") setParams({ id: event[1].batch_id });
        else {
          setTotal(event[1].total);
          setPieces((p) => [...(p ?? []), event[1]]);
        }
      }
    } catch (e) {
      if (!abort.current.signal.aborted) setError(e as Error);
    }
    setPieces(null);
    for (const key of ["batches", "inspections", "analytics", "review"]) client.invalidateQueries({ queryKey: [key] });
  };

  return (
    <div className="space-y-6 projector:space-y-4">
      <PageHeader title="Batch" about="Inspect a whole tray of photos and get one summary."
        idea={["Pareto analysis", "Most trouble comes from a few causes. Count the defects of a whole batch, and fix the biggest cause first."]}>
        {id && !pieces && <Button onClick={() => setParams({})}><Plus aria-hidden /> New batch</Button>}
      </PageHeader>
      {error && <ErrorState error={error} retry={() => setError(null)} />}
      {pieces ? <Running pieces={pieces} total={total} onStop={() => abort.current?.abort()} />
        : id ? <Summary key={id} id={id} />
          : !error && <><Setup onRun={run} /><Earlier /></>}
    </div>
  );
}

function Setup({ onRun }: { onRun: (job: Job) => void }) {
  const designs = useDesigns().data;
  const samples = useSamples().data;
  const [files, setFiles] = useState<File[]>([]);
  const [design, setDesign] = useState("");
  const [source, setSource] = useState<Source>("real");
  const [name, setName] = useState("");
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const folder = useRef<HTMLInputElement>(null);
  // a folder can also hold other files, such as the hidden ones of the system
  const add = (list: FileList | null) => setFiles([...(list ?? [])].filter((f) => /\.(jpe?g|png|bmp|zip)$/i.test(f.name) && !f.name.startsWith(".")));

  const trySamples = async () => {
    const loaded = await Promise.all(samples!.map(async (s) => new File([await (await fetch(s.image_url)).blob()], `${s.id}.png`)));
    onRun({ files: loaded, design: samples![0].design_id, source: samples![0].data_source, name: "" });
  };
  return (
    <div className="grid items-start gap-6 projector:gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
      <Card className="space-y-5">
        <CardHeader title="Choose the photos" />
        <button type="button" onClick={() => input.current?.click()} onDragLeave={() => setOver(false)}
          onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDrop={(e) => { e.preventDefault(); setOver(false); add(e.dataTransfer.files); }}
          className={cn("flex w-full flex-col items-center gap-2 rounded-2xl border-2 border-dashed border-control px-4 py-10 transition-colors hover:bg-muted", over && "border-accent bg-accent/10")}>
          <Images aria-hidden className="size-9 text-accent" />
          <span className="font-medium">{files.length ? `${files.length} ${files.length === 1 ? "file" : "files"} chosen` : "Drop photos or a zip file here"}</span>
          <span className="text-sm text-muted-foreground">{files.length ? files.slice(0, 3).map((f) => f.name).join(", ") + (files.length > 3 ? " …" : "") : "or click to choose them"}</span>
        </button>
        <input ref={input} hidden type="file" multiple accept="image/*,.zip" aria-label="Photo files" onChange={(e) => add(e.target.files)} />
        <input ref={(el) => { folder.current = el; el?.setAttribute("webkitdirectory", ""); }} hidden type="file" aria-label="Folder with photos" onChange={(e) => add(e.target.files)} />
        <Button onClick={() => folder.current?.click()}><FolderOpen aria-hidden /> Choose a folder</Button>
        <div className="grid gap-4 sm:grid-cols-2">
          <SelectField label="Design of these pieces" value={design} all="Choose a design" onChange={setDesign} options={designs?.map((d) => [d.design_id, `${d.design_id}, ${d.name}`] as const) ?? []} />
          <SelectField label="Where the photos come from" value={source} onChange={(v) => setSource(v as Source)} options={SOURCES} />
          <Field label="Batch name (optional)" hint="Letters, digits, - and _"><input className="field" value={name} maxLength={40} onChange={(e) => setName(e.target.value)} /></Field>
        </div>
        <Button variant="primary" disabled={!files.length || !design} onClick={() => onRun({ files, design, source, name })}>Inspect the batch</Button>
      </Card>
      <Card className="dark bg-background">
        <CardHeader title="No photos at hand?"><SourceBadge sources={["synthetic"]} /></CardHeader>
        <div aria-hidden className="grid grid-cols-5 gap-1.5">
          {samples?.map((s) => <span key={s.id} className="aspect-square overflow-hidden rounded-lg"><img src={s.image_url} alt="" className="size-full scale-[2.4] object-cover" /></span>)}
        </div>
        <p className="my-4">Run the {samples?.length ?? ""} sample rings as one batch. They hold different defects, so the summary has something to show.</p>
        <Button variant="primary" disabled={!samples?.length} onClick={trySamples}>Use the sample rings</Button>
      </Card>
    </div>
  );
}

function Running({ pieces, total, onStop }: { pieces: Piece[]; total: number; onStop: () => void }) {
  return (
    <Card className="space-y-5">
      <CardHeader title={`${pieces.length} of ${total} inspected`}><Button onClick={onStop}><Square aria-hidden /> Stop</Button></CardHeader>
      <progress className="h-2 w-full accent-(--accent)" value={pieces.length} max={total} aria-label="Progress of the batch" />
      <Tiles tiles={pieces.map((p) => ({ id: p.row.inspection_id, name: p.file, image: p.thumbnail, source: p.row.data_source, decision: p.row.decision, problem: p.problem }))} />
    </Card>
  );
}

type Tile = { id: string; name: string; image?: string | null; source: Source; decision: Schemas["InspectionRow"]["decision"]; problem?: string | null };

function Tiles({ tiles }: { tiles: Tile[] }) {
  return (
    <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4 xl:grid-cols-5">
      {tiles.map((t) => (
        <motion.li key={t.id} initial={{ opacity: 0, scale: 0.85 }} animate={{ opacity: 1, scale: 1 }} transition={{ duration: 0.25, ease: "easeOut" }}>
          <Link to={`/inspect?id=${t.id}`} className="block overflow-hidden rounded-2xl bg-background transition-colors hover:bg-muted">
            <span className="block aspect-4/3 overflow-hidden bg-black">{t.image && <img src={t.image} alt="" className={cn("size-full object-cover", t.source !== "real" && "scale-[2.2]")} onError={(e) => { e.currentTarget.hidden = true; }} />}</span>
            <span className="block space-y-1.5 p-3"><span className="block truncate text-sm font-medium">{t.name}</span><DecisionBadge decision={t.decision} />{t.problem && <span className="block text-sm">{t.problem}</span>}</span>
          </Link>
        </motion.li>
      ))}
    </ul>
  );
}

function Summary({ id }: { id: string }) {
  const analytics = useAnalytics({ batch: id });
  const rows = useInspections({ batch: id, limit: 200 });
  const [table, setTable] = useState(false);
  const problem = analytics.error ?? rows.error;
  if (problem) return <ErrorState error={problem} retry={() => { analytics.refetch(); rows.refetch(); }} />;
  if (!analytics.data || !rows.data) return <Skeleton className="h-96" />;
  const { kpis, data_sources, decision_mix, pareto, slot_rates } = analytics.data;
  if (!rows.data.total) return <Card>There is no batch called {id}, or it has no pieces.</Card>;
  const shared = { loading: false, sources: data_sources };
  return (
    <>
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="mr-auto text-2xl">{id}</h2>
        <Button asChild><a href={`/api/batches/${id}.csv`} download={`${id}.csv`}><Table2 aria-hidden /> CSV</a></Button>
        <Button asChild><a href={`/api/reports/batch/${id}.pdf`} download={`${id}.pdf`}><FileDown aria-hidden /> PDF report</a></Button>
      </div>
      <section aria-label="Key figures" className="grid gap-4 sm:grid-cols-3">
        <KpiCard {...shared} title="Pieces" hint="In this batch" value={kpis.inspections} />
        <KpiCard {...shared} title="First-pass yield" hint="Passed without a person" value={kpis.first_pass_yield} format={percent} />
        <KpiCard {...shared} title="Review rate" hint="Sent to a person" value={kpis.review_rate} format={percent} />
      </section>
      <div className="grid gap-6 projector:gap-4 lg:grid-cols-2">
        <Card><CardHeader title="Decisions"><SourceBadge sources={data_sources} /></CardHeader><DecisionMix mix={decision_mix} /></Card>
        <Card><CardHeader title="What went wrong most"><SourceBadge sources={data_sources} /></CardHeader><Pareto bars={pareto} /></Card>
      </div>
      <Card><CardHeader title="Where it went wrong"><SourceBadge sources={data_sources} /></CardHeader><SlotRates design={rows.data.items[0].design_id} rates={slot_rates} /></Card>
      <Card>
        <CardHeader title="Pieces"><Button variant="quiet" onClick={() => setTable(!table)}>{table ? "Show pictures" : "Show as a table"}</Button></CardHeader>
        {table ? <InspectionTable rows={rows.data.items} /> : <Tiles tiles={rows.data.items.toReversed().map((r) => ({ id: r.inspection_id, name: r.piece_id ?? r.inspection_id, image: `/api/images/${r.inspection_id}/photo.jpg`, source: r.data_source, decision: r.decision }))} />}
      </Card>
    </>
  );
}

function Earlier() {
  const batches = useQuery({ queryKey: ["batches"], queryFn: () => get<Schemas["BatchRow"][]>("/api/batches") });
  if (!batches.data?.length) return null;
  return (
    <Card>
      <CardHeader title="Earlier batches" />
      <ul className="divide-y">
        {batches.data.filter((b) => b.inspections).slice(0, 8).map((b) => (
          <li key={b.batch_id} className="flex flex-wrap items-center gap-x-5 gap-y-1 py-3">
            <Link to={`/batch?id=${b.batch_id}`} className="font-medium underline decoration-control underline-offset-4 hover:text-accent">{b.name}</Link>
            <span>{b.design_id}</span><span className="text-muted-foreground">{b.inspections} pieces</span>
            <span className="ml-auto text-muted-foreground">{shortDate(b.created_at)}</span><SourceBadge sources={[b.data_source]} />
          </li>
        ))}
      </ul>
    </Card>
  );
}
