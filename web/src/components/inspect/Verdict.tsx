import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CircleHelp, Eye, FileDown, Save, ScanSearch } from "lucide-react";
import * as motion from "motion/react-client";
import { useState, type ReactNode } from "react";
import { Link } from "react-router";
import { DecisionBadge, SourceBadge } from "@/components/badges";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { useSamples, type Decision } from "@/lib/api";
import { defectSentence, explain } from "@/lib/explain";
import { post, type Inspection } from "@/lib/inspect";
import { cn, label } from "@/lib/utils";

const RING: Record<Decision, string> = { PASS: "text-pass", REVIEW: "text-review", REWORK: "text-rework", REJECT: "text-reject" };

/** The arc draws itself; the number is there from the start, because a counting number would show false scores. */
function Gauge({ score, decision }: { score: number; decision: Decision }) {
  return (
    <div className="relative size-28 shrink-0 projector:size-24" role="img" aria-label={`Quality score ${Math.round(score)} of 100`}>
      <svg viewBox="0 0 100 100" className={cn("size-full -rotate-90", RING[decision])}>
        <circle cx="50" cy="50" r="43" fill="none" strokeWidth="8" className="stroke-muted" />
        <motion.circle cx="50" cy="50" r="43" fill="none" strokeWidth="8" stroke="currentColor" pathLength={100}
          initial={{ strokeDasharray: "0 100" }} animate={{ strokeDasharray: `${score} 100` }} transition={{ duration: 0.8, ease: "easeOut" }} />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="font-mono text-3xl leading-none font-semibold tabular-nums">{Math.round(score)}</span>
        <span className="text-xs text-muted-foreground">quality</span>
      </div>
    </div>
  );
}

/** Decision, headline and the buttons. */
export function VerdictHeader({ inspection, onAgain }: { inspection: Inspection; onAgain: () => void }) {
  const { result: r, saved } = inspection;
  const { headline, rule } = explain(r);
  const doubts = r.slots!.filter((s) => s.uncertain).length; // a counted stone can still be in doubt
  const client = useQueryClient();
  const act = useMutation({
    mutationFn: ({ path, body }: { path: string; body?: object }) => post<Inspection>(`/api/inspections/${r.inspection_id}/${path}`, body),
    onSuccess: (updated) => {
      client.setQueryData(["inspection", r.inspection_id], updated);
      client.invalidateQueries({ queryKey: ["analytics"] }); // the dashboard counts saved inspections
      client.invalidateQueries({ queryKey: ["inspections"] });
      client.invalidateQueries({ queryKey: ["review"] });
    },
  });
  const sent = act.isSuccess && act.variables.path === "send-to-review";
  return (
    <Card className="flex flex-wrap items-center gap-x-6 gap-y-4">
      <Gauge score={r.quality_score} decision={r.decision} />
      <div className="min-w-0 flex-1 basis-80 space-y-2">
        <div className="flex flex-wrap items-center gap-3">
          <motion.div initial={{ scale: 0.8, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} transition={{ duration: 0.25, ease: "easeOut" }}>
            <DecisionBadge decision={r.decision} large />
          </motion.div>
          <span className="font-mono tabular-nums">{r.found_count} of {r.expected_count} stones{doubts > 0 && `, ${doubts} uncertain`}</span>
          <SourceBadge sources={[r.data_source]} />
          {inspection.cached && <span className="rounded-md bg-review px-2.5 py-1 text-sm font-semibold text-on-review">Cached result: the live run failed, this is an earlier run</span>}
        </div>
        <h2 className="text-3xl leading-tight">{headline}</h2>
        <p className="text-muted-foreground">{rule}</p>
        <SampleTruth result={r} />
      </div>
      <div className="grid grid-cols-2 gap-2 tour:hidden max-sm:w-full projector:w-full projector:sm:grid-cols-4">
        <Button variant="primary" onClick={onAgain}><ScanSearch aria-hidden /> Inspect another</Button>
          <Button disabled={saved || act.isPending} onClick={() => act.mutate({ path: "save" })}><Save aria-hidden /> {saved ? "Saved" : "Save"}</Button>
          <Button asChild><a href={`/api/reports/${r.inspection_id}.pdf`} download><FileDown aria-hidden /> PDF</a></Button>
          {sent ? <Button asChild><Link to={`/review?id=${r.inspection_id}`}><Eye aria-hidden /> Open in queue</Link></Button> : (
            <Button disabled={act.isPending} onClick={() => act.mutate({ path: "send-to-review", body: { reason: "sent by the operator" } })}>
              <Eye aria-hidden /> Send to review
            </Button>
          )}
        {act.isError && <p role="alert" className="col-span-2 max-w-sm text-sm text-reject">{act.error.message}</p>}
      </div>
    </Card>
  );
}

/** For our own samples the right answer is known, so say openly what it got wrong. */
function SampleTruth({ result: r }: { result: Inspection["result"] }) {
  const sample = useSamples().data?.find((s) => r.data_source === s.data_source && r.image_path === `${s.id}.png`);
  if (!sample) return null;
  const words = (types: string[]) => types.map((d) => label(d).toLowerCase()).join(" and ");
  const built = [...new Set<string>(sample.built_in_defects)];
  const missed = built.filter((type) => !r.defects!.some((d) => d.type === type));
  const verdict = r.decision === sample.policy_decision ? "The decision is right" : r.decision === "REVIEW" ? "The system was not sure and asks a person" : "The decision is wrong";
  return (
    <p className="text-sm">
      Built into this sample: {built.length ? words(built) : "no defect"}. Expected decision: {sample.policy_decision}.{" "}
      <strong>{verdict}{missed.length > 0 && `, and the system did not find the ${words(missed)}`}.</strong>
    </p>
  );
}

function Panel({ title, id, children }: { title: string; id?: string; children: ReactNode }) {
  return <Card id={id}><CardHeader title={title} />{children}</Card>;
}

const FIRST = 4;

export function WhyPanel({ inspection: { result: r } }: { inspection: Inspection }) {
  const [all, setAll] = useState(false);
  const defects = [...r.defects!].sort((a, b) => b.severity - a.severity);
  // reasons that are not about one defect, such as a quality score below the limit
  const general = r.decision_reasons!.filter((x) => !/^(critical|major|uncertain) |^REVIEW: decision depends|no defects|minor findings/.test(x));
  return (
    <Panel title="Why this decision">
      <ul className="space-y-3">
        {general.map((x) => <li key={x} className="border-l-3 border-review pl-3">{x.replace(/^REVIEW: /, "").replace(/^./, (ch) => ch.toUpperCase())}</li>)}
        {(all ? defects : defects.slice(0, FIRST)).map((d) => (
          <li key={d.defect_id} className={cn("border-l-3 pl-3", d.uncertain ? "border-review" : d.level === "minor" ? "border-control" : "border-reject")}>
            <p className="font-medium">{defectSentence(d)}</p>
            <p className="text-sm text-muted-foreground">
              {d.uncertain ? "Uncertain" : label(d.level)}, severity {d.severity.toFixed(2)}: {d.evidence}
            </p>
          </li>
        ))}
        {!defects.length && !general.length && <li>All {r.expected_count} stones match the design, and nothing unusual was seen on the metal.</li>}
      </ul>
      {defects.length > FIRST && <Button variant="quiet" className="mt-3" onClick={() => setAll(!all)}>{all ? "Show fewer" : `Show all ${defects.length} findings`}</Button>}
    </Panel>
  );
}

/** Decision-relevant uncertainty, the project's main idea about doubt: the rules run twice. */
export function DecideTwice({ inspection: { result: r } }: { inspection: Inspection }) {
  const { decision_if_defect: real, decision_if_not_defect: alarm, triggers } = r.uncertainty!;
  const doubts = r.defects!.filter((d) => d.uncertain).length;
  if (!real || !alarm) return null; // the run stopped before the decision stage
  const text = triggers?.length ? "A check on the whole photo failed. No single finding can be trusted, so a person decides."
    : real !== alarm ? "The answers differ, so the doubt matters. That is why this piece goes to a person."
      : doubts ? "Both answers are the same, so the doubt does not matter. The machine can decide alone."
        : "Nothing is uncertain on this piece, so both answers are the same.";
  return (
    <Panel id="decide-twice" title="Decide twice">
      <div className="grid grid-cols-2 gap-3 projector:gap-2">
        {([["If the doubt is real", real], ["If it is a false alarm", alarm]] as const).map(([when, decision]) => (
          <div key={when} className="space-y-2 rounded-lg border p-3">
            <p className="text-sm text-muted-foreground">{when}</p>
            <DecisionBadge decision={decision} />
          </div>
        ))}
      </div>
      <p className="mt-3 flex gap-2"><CircleHelp aria-hidden className="mt-0.5 size-5 shrink-0 text-accent" /> {text}</p>
    </Panel>
  );
}

export function Actions({ inspection: { result: r } }: { inspection: Inspection }) {
  if (!r.actions?.length) return null;
  return (
    <Panel title="What to do next">
      <ul className="max-h-72 space-y-1 overflow-y-auto">
        {r.actions.map((a) => (
          <li key={a}>
            <label className="flex cursor-pointer items-start gap-3 rounded-lg p-2 hover:bg-muted has-checked:text-muted-foreground has-checked:line-through">
              <input type="checkbox" className="mt-1 size-4 shrink-0 accent-(--accent)" />
              {/* the reason after the colon is already in "Why this decision" */}
              {a.startsWith("Send to a human inspector") ? "Send to a human inspector." : a}
            </label>
          </li>
        ))}
      </ul>
    </Panel>
  );
}
