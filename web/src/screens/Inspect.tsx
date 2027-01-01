import { useQueryClient } from "@tanstack/react-query";
import { RotateCcw } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import { ErrorState } from "@/components/states";
import { SlotViewer } from "@/components/inspect/SlotViewer";
import { StageDetail } from "@/components/inspect/StageDetail";
import { StageStrip } from "@/components/inspect/StageStrip";
import { StartPanel } from "@/components/inspect/StartPanel";
import { Actions, DecideTwice, VerdictHeader, WhyPanel } from "@/components/inspect/Verdict";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { CONCEPTS } from "@/concepts";
import { useInspection, useSamples } from "@/lib/api";
import { runInspection, type Job, type Stage } from "@/lib/inspect";
import { useTour } from "@/lib/tour";
import { cn } from "@/lib/utils";

const RESULT = CONCEPTS.length; // the step after the last stage
// Some stages take a few milliseconds. Each one stays on screen at least this long; the printed times stay the real ones.
const SHOW_MS = 350;
const wait = (ms: number) => new Promise((done) => setTimeout(done, ms));

/** The main screen. The finished inspection is named in the address (?id=…), so a reload or a link shows it again. */
export function Inspect() {
  const [params, setParams] = useSearchParams();
  const id = params.get("id");
  const client = useQueryClient();
  const samples = useSamples().data;
  const [job, setJob] = useState<Job | null>(null); // set while a run is going, or after it failed
  const [stages, setStages] = useState<Stage[]>([]);
  const [error, setError] = useState<Error | null>(null);
  const wanted = params.get("sample"); // an address such as ?sample=pass runs that sample straight away
  const open = params.has("step") ? Math.min(Math.max(Number(params.get("step")) || 0, 0), RESULT) : RESULT;
  const setOpen = useCallback((step: number) => setParams((p) => { p.set("step", String(step)); return p; }, { replace: true }), [setParams]);
  const { active: inTour, noteRun } = useTour(); // in the guided demo the keys belong to the demo
  const run_no = useRef(0);

  const finished = useInspection(id);

  const run = useCallback(async (next: Job) => {
    const mine = ++run_no.current; // a newer run, or leaving the screen, makes this one stop updating it
    setJob(next);
    setStages([]);
    setError(null);
    const pause = matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : SHOW_MS;
    let shown = Promise.resolve();
    try {
      const result = await runInspection(next, (stage) => {
        shown = shown.then(async () => {
          if (run_no.current === mine) setStages((s) => [...s, stage]);
          await wait(pause);
        });
      });
      await shown;
      if (run_no.current !== mine) return;
      client.setQueryData(["inspection", result.result.inspection_id], result);
      if ("sampleId" in next) noteRun(next.sampleId, result.result.inspection_id!);
      setParams({ id: result.result.inspection_id! }, { replace: "sampleId" in next });
      setJob(null);
    } catch (e) {
      if (run_no.current === mine) setError(e as Error);
    }
  }, [client, setParams, noteRun]);
  useEffect(() => () => { run_no.current++; }, []);
  useEffect(() => { if (wanted) run({ sampleId: wanted }); }, [wanted, run]); // eslint-disable-line react-hooks/set-state-in-effect

  const again = useCallback(() => { run_no.current++; setJob(null); setError(null); setParams({}); }, [setParams]);

  // Keys for the presenter: 1 to 9 run a sample, the arrows walk through the stages.
  useEffect(() => {
    if (inTour) return;
    const onKey = (e: KeyboardEvent) => {
      const at = e.target as HTMLElement;
      if (e.ctrlKey || e.metaKey || e.altKey || at.closest("input, textarea, select, [role=dialog]")) return;
      const running = !!job && !error;
      const sample = samples?.[Number(e.key) - 1];
      if (/^[1-9]$/.test(e.key) && sample && !running) run({ sampleId: sample.id });
      if (!job && id && e.key === "ArrowLeft") setOpen(Math.max(open - 1, 0));
      if (!job && id && e.key === "ArrowRight") setOpen(Math.min(open + 1, RESULT));
    };
    addEventListener("keydown", onKey);
    return () => removeEventListener("keydown", onKey);
  }, [samples, run, job, error, id, open, setOpen, inTour]);

  if (error) {
    return <Page><ErrorState error={error} retry={() => job && run(job)} /><Button onClick={again}><RotateCcw aria-hidden /> Start again</Button></Page>;
  }
  if (job) {
    return <Page><StageStrip done={stages} running open={-1} onOpen={() => {}} /><Running stages={stages} job={job} /></Page>;
  }
  if (!id) return <Page intro><StartPanel onRun={run} /></Page>;
  if (finished.isError) {
    return <Page><ErrorState error={finished.error} retry={() => finished.refetch()} /><Button onClick={again}><RotateCcw aria-hidden /> Start again</Button></Page>;
  }
  if (!finished.data) return <Page><Skeleton className="h-24" /><Skeleton className="h-96" /></Page>;

  const inspection = finished.data;
  return (
    <Page>
      <div className={cn(open === RESULT && "tour:hidden")}>
        <StageStrip done={inspection.stages!.filter((s) => s.ms != null)} running={false} open={open} onOpen={setOpen} />
      </div>
      {open < RESULT ? <StageDetail index={open} inspection={inspection} onOpen={setOpen} /> : (
        <>
          <VerdictHeader inspection={inspection} onAgain={again} />
          <div className="grid items-start gap-6 projector:gap-4 xl:grid-cols-[minmax(0,1fr)_24rem] projector:xl:grid-cols-[minmax(0,1fr)_21rem]">
            {/* the key gives every inspection its own zoom and layers */}
            <SlotViewer key={id} inspection={inspection} />
            <div className="space-y-6 projector:space-y-4">
              <WhyPanel inspection={inspection} />
              <DecideTwice inspection={inspection} />
              <Actions inspection={inspection} />
            </div>
          </div>
        </>
      )}
    </Page>
  );
}

function Page({ intro, children }: { intro?: boolean; children: React.ReactNode }) {
  return (
    <div className="space-y-6 projector:space-y-4">
      {intro ? (
        <header>
          <h1 className="text-4xl">Inspect a piece</h1>
          <p className="mt-1 text-lg text-muted-foreground">Seven AI and image processing steps check a photo against its design.</p>
        </header>
      ) : <h1 className="sr-only">Inspect a piece</h1>}
      {children}
    </div>
  );
}

/** While the pipeline works: the newest real picture and the idea behind that stage. */
function Running({ stages, job }: { stages: Stage[]; job: Job }) {
  const last = stages.at(-1);
  const picture = stages.findLast((s) => s.image_url)?.image_url ?? ("sampleId" in job ? `/api/samples/${job.sampleId}.png` : null);
  const zoomed = "sampleId" in job; // in the samples the stones are always in the middle; an own photo is shown whole
  const c = CONCEPTS.find((x) => x.stage === last?.name);
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), 3000);
    return () => clearTimeout(timer);
  }, []);
  return (
    <Card className="dark grid items-center gap-8 bg-background md:grid-cols-2">
      {picture ? <div className="mx-auto aspect-4/3 w-full overflow-hidden rounded-lg"><img src={picture} alt={c ? `What the stage "${c.step}" produced` : "Photo"} className={cn("size-full object-cover", zoomed && "scale-[2.2]")} /></div>
        : <Skeleton className="aspect-4/3" />}
      <div aria-live="polite" className="space-y-3">
        <p className="text-accent">{c ? `Step ${stages.length} of ${CONCEPTS.length}` : "Starting"}</p>
        <h2 className="text-4xl leading-tight">{c?.idea ?? "Sending the photo to the pipeline"}</h2>
        <p className="text-xl text-muted-foreground">{c?.line ?? "The first picture appears in a moment."}</p>
        {slow && !stages.length && <p>The models are still loading. This happens once, after the app starts.</p>}
      </div>
    </Card>
  );
}
