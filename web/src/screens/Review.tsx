import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, CircleCheckBig, PenLine, SkipForward } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { DecisionBadge, SourceBadge } from "@/components/badges";
import { DecisionMix } from "@/components/DecisionCharts";
import { Field } from "@/components/Field";
import { SlotViewer } from "@/components/inspect/SlotViewer";
import { DecideTwice, WhyPanel } from "@/components/inspect/Verdict";
import { KpiCard } from "@/components/KpiCard";
import { PageHeader } from "@/components/PageHeader";
import { EmptyState, ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useInspection, useReviews, type Schemas } from "@/lib/api";
import { explain } from "@/lib/explain";
import { post, type Inspection } from "@/lib/inspect";
import { cn, percent } from "@/lib/utils";

type Final = Schemas["ReviewIn"]["final_decision"];
const FINALS: Final[] = ["PASS", "REWORK", "REJECT"];

/** What the system leans to. For an uncertain piece that is the answer "if the doubt is real". If a check on the whole
 *  photo failed, no finding can be trusted, so there is nothing to accept: the person looks and chooses. */
function suggestion({ decision, uncertainty }: Inspection["result"]): Final | null {
  if (decision === "REVIEW" && uncertainty?.triggers?.length) return null;
  const leaning = decision === "REVIEW" ? uncertainty?.decision_if_defect : decision;
  return FINALS.find((f) => f === leaning) ?? null;
}

export function Review() {
  const [params, setParams] = useSearchParams();
  const queue = useReviews();
  const items = queue.data?.pending ?? [];
  const at = Math.max(items.findIndex((i) => i.inspection_id === params.get("id")), 0); // no id in the address = the first one
  const current = items[at];
  const [last, setLast] = useState<{ piece: string; final: Final; agreed: boolean | null } | null>(null);
  const open = useCallback((id: string | undefined) => setParams(id ? { id } : {}, { replace: true }), [setParams]);
  const next = () => open(items[(at + 1) % items.length]?.inspection_id);

  return (
    <div className="space-y-6 projector:space-y-4">
      <PageHeader title="Review queue" about="Pieces the machine was not sure about. A person decides."
        idea={["Human in the loop", "The model knows when it does not know. It hands over the doubtful pieces, and we keep the person's answer next to its own."]} />
      {last && (
        <p role="status" className="flex flex-wrap items-center gap-3 rounded-card border border-pass px-5 py-3">
          <CircleCheckBig aria-hidden className="size-5 text-pass" /> Stored for {last.piece}: <DecisionBadge decision={last.final} />
          {last.agreed === null ? "The system had no suggestion for this one." : last.agreed ? "You accepted the system's suggestion." : "You chose your own answer."}
        </p>
      )}
      {queue.isError ? <ErrorState error={queue.error} retry={() => queue.refetch()} />
        : !queue.data ? <Skeleton className="h-96" />
          : !current ? (
            <EmptyState icon={<CircleCheckBig aria-hidden />} title="Nothing is waiting">
              <p>Every uncertain piece has been decided. Inspect the sample "Missing accent stone" and send it here to see how a review works.</p>
              <Button asChild variant="primary"><Link to="/inspect">Inspect a piece</Link></Button>
            </EmptyState>
          ) : (
            <>
              <nav aria-label="Waiting pieces" className="flex gap-3 overflow-x-auto p-1">
                {items.map((i) => (
                  <button key={i.inspection_id} ref={i === current ? intoView : undefined} type="button" aria-current={i === current} onClick={() => open(i.inspection_id)}
                    className="flex w-60 shrink-0 items-center gap-3 rounded-2xl bg-card p-2 text-left hover:bg-muted aria-[current=true]:outline-3 aria-[current=true]:outline-accent">
                    <span className="block size-14 shrink-0 overflow-hidden rounded-xl bg-black"><img src={`/api/images/${i.inspection_id}/photo.jpg`} alt="" className="size-full scale-[2.2] object-cover" /></span>
                    <span className="min-w-0"><span className="block truncate font-medium">{i.piece_id ?? i.inspection_id}</span><span className="text-sm text-muted-foreground">{i.design_id}</span></span>
                  </button>
                ))}
              </nav>
              <Case key={current.inspection_id} id={current.inspection_id} position={`${at + 1} of ${items.length}`} onNext={next}
                onStored={(result) => { setLast(result); open(items[at + 1]?.inspection_id); }} />
            </>
          )}
      {queue.data && <Stats stats={queue.data.stats} waiting={items} />}
    </div>
  );
}

/** Scrolls the open piece into sight inside its strip, without moving the page. */
function intoView(el: HTMLElement | null) {
  const strip = el?.parentElement;
  if (strip) strip.scrollLeft = el.offsetLeft - strip.offsetLeft - (strip.clientWidth - el.clientWidth) / 2;
}

/** One piece: the evidence on the left, the person's answer on the right. */
function Case({ id, position, onNext, onStored }: {
  id: string; position: string; onNext: () => void; onStored: (r: { piece: string; final: Final; agreed: boolean | null }) => void;
}) {
  const inspection = useInspection(id);
  const client = useQueryClient();
  const [reviewer, setReviewer] = useState(localStorage.getItem("reviewer") ?? "");
  const [note, setNote] = useState("");
  const [overriding, setChoosing] = useState(false);
  const [nameless, setNameless] = useState(false);
  const name = useRef<HTMLInputElement>(null);
  const r = inspection.data?.result;
  const suggested = r ? suggestion(r) : null;
  const choosing = overriding || (!!r && !suggested);

  const store = useMutation({
    mutationFn: (final: Final) => post<Schemas["ReviewRecord"]>(`/api/review/${id}`, { reviewer, note, final_decision: final }),
    onSuccess: (_, final) => {
      localStorage.setItem("reviewer", reviewer);
      onStored({ piece: r!.piece_id ?? id, final, agreed: suggested && final === suggested });
      client.invalidateQueries({ queryKey: ["review"] });
      client.invalidateQueries({ queryKey: ["analytics"] });
    },
  });
  const decide = (final: Final) => {
    if (store.isPending) return;
    setNameless(!reviewer.trim());
    if (reviewer.trim()) store.mutate(final);
    else name.current?.focus();
  };

  // Keys: A accept, O override (then 1, 2 or 3), N next
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey || (e.target as HTMLElement).closest("input, textarea, select")) return;
      const key = e.key.toLowerCase();
      if (key === "a" && suggested) decide(suggested);
      else if (key === "o") setChoosing(true);
      else if (key === "n") onNext();
      else if (choosing && FINALS[Number(key) - 1]) decide(FINALS[Number(key) - 1]);
      else return;
      e.preventDefault(); // otherwise the letter would also land in the name field that gets the focus
    };
    addEventListener("keydown", onKey);
    return () => removeEventListener("keydown", onKey);
  });

  if (inspection.isError) return <ErrorState error={inspection.error} retry={() => inspection.refetch()} />;
  if (!r) return <Skeleton className="h-96" />;
  return (
    <div className="grid items-start gap-6 projector:gap-4 lg:grid-cols-[minmax(0,1fr)_24rem] projector:lg:grid-cols-[minmax(0,1fr)_20rem]">
      <SlotViewer inspection={inspection.data!} />
      <div className="space-y-6 projector:space-y-4">
        <Card className="space-y-4">
          <div className="flex flex-wrap items-center gap-2"><DecisionBadge decision={r.decision} /><SourceBadge sources={[r.data_source]} /><span className="ml-auto text-sm text-muted-foreground">{position}</span></div>
          <h2 className="text-2xl leading-tight">{explain(r).headline}</h2>
          <Field label="Your name">
            <input ref={name} className="field" value={reviewer} maxLength={80} autoComplete="name" onChange={(e) => { setReviewer(e.target.value); setNameless(false); }} aria-invalid={nameless} />
          </Field>
          {nameless && <p role="alert" className="text-sm text-reject">Enter your name first, so we know who decided.</p>}
          <Field label="Note (optional)" className="tour:hidden"><textarea className="field h-20 py-2" value={note} maxLength={2000} onChange={(e) => setNote(e.target.value)} /></Field>
          <div className="space-y-2">
            {suggested && <Button variant="primary" className="w-full justify-between" disabled={store.isPending} onClick={() => decide(suggested)}><Check aria-hidden /> <span className="flex-1 text-left">Accept: {suggested}</span><Key>A</Key></Button>}
            {!suggested && <p>The system makes no suggestion here. Look at the photo and choose.</p>}
            {!choosing ? <Button className="w-full justify-between" onClick={() => setChoosing(true)}><PenLine aria-hidden /> <span className="flex-1 text-left">Override</span><Key>O</Key></Button> : (
              <div role="group" aria-label="Your decision" className="grid grid-cols-3 gap-2">
                {FINALS.map((f, i) => <Button key={f} className="px-2 text-sm" disabled={store.isPending} onClick={() => decide(f)}>{f} <Key>{i + 1}</Key></Button>)}
              </div>
            )}
            <Button variant="quiet" className="w-full justify-between" onClick={onNext}><SkipForward aria-hidden /> <span className="flex-1 text-left">Next, decide later</span><Key>N</Key></Button>
          </div>
          {store.isError && <p role="alert" className="text-sm text-reject">{store.error.message}</p>}
        </Card>
        <DecideTwice inspection={inspection.data!} />
        <WhyPanel inspection={inspection.data!} />
      </div>
    </div>
  );
}

const Key = ({ children }: { children: React.ReactNode }) => <kbd className={cn("rounded border border-current px-1.5 font-mono text-xs opacity-75")}>{children}</kbd>;

function Stats({ stats, waiting }: { stats: Schemas["ReviewStats"]; waiting: Schemas["ReviewQueue"]["pending"] }) {
  const shared = { loading: false, sources: stats.data_sources ?? [] };
  const final = stats.final_mix_of_reviewed ?? {};
  return (
    <section aria-label="Review figures" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-[repeat(3,minmax(0,1fr))_minmax(0,1.4fr)]">
      <KpiCard {...shared} sources={[...new Set(waiting.map((i) => i.data_source))]} title="Waiting" hint="Pieces without a final answer" value={waiting.length} />
      <KpiCard {...shared} title="Reviewed" hint="Pieces a person has decided" value={stats.n_reviews} />
      <KpiCard {...shared} title="Override rate" hint="Automatic decisions a person changed" value={stats.override_rate} format={percent} />
      <Card><CardHeader title="Final answers for uncertain pieces" />{Object.keys(final).length ? <DecisionMix mix={final} only={FINALS} /> : <p className="text-muted-foreground">No uncertain piece has been decided yet.</p>}</Card>
    </section>
  );
}
