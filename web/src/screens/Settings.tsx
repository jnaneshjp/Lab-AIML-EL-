import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Moon, Presentation, RotateCcw, Save, Sun, Undo2 } from "lucide-react";
import { useState } from "react";
import { SourceBadge } from "@/components/badges";
import { PageHeader } from "@/components/PageHeader";
import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { get, type Schemas } from "@/lib/api";
import { post } from "@/lib/inspect";
import { useSettings } from "@/lib/settings";
import { events } from "@/lib/stream";
import { label } from "@/lib/utils";

type PolicyView = Schemas["PolicyView"];

export function Settings() {
  const { dark, setDark, projector, setProjector } = useSettings();
  const policy = useQuery({ queryKey: ["policy"], queryFn: () => get<PolicyView>("/api/policy") });
  return (
    <div className="space-y-6 projector:space-y-4">
      <PageHeader title="Settings" about="The rules behind the decisions, the look of the app and the demo data."
        idea={["Rules are not hidden in the code", "The models measure. A readable rule file decides what a measurement means, so a jeweller can change it without programming."]} />
      <Card>
        <CardHeader title="Appearance" />
        <div className="flex flex-wrap gap-3">
          <Button onClick={() => setDark(!dark)}>{dark ? <Sun aria-hidden /> : <Moon aria-hidden />} Use the {dark ? "light" : "dark"} theme</Button>
          <Button aria-pressed={projector} onClick={() => setProjector(!projector)}><Presentation aria-hidden /> Projector mode: {projector ? "on" : "off"}</Button>
        </div>
      </Card>
      {policy.isError ? <ErrorState error={policy.error} retry={() => policy.refetch()} /> : !policy.data ? <Skeleton className="h-96" />
        : <><Rules policy={policy.data.policy} /><Editor key={policy.data.text} view={policy.data} /></>}
      <DemoData />
    </div>
  );
}

/** The numbers that matter most, in words. They are read from the policy in force, never written here. */
function Rules({ policy: p }: { policy: PolicyView["policy"] }) {
  const factors = (title: string, values: [string, number][]) => (
    <div>
      <h3 className="mb-2">{title}</h3>
      <dl className="space-y-1.5">
        {values.map(([name, v]) => (
          <div key={name} className="grid grid-cols-[9rem_1fr_2.5rem] items-center gap-3">
            <dt>{label(name)}</dt>
            <dd aria-hidden className="h-2 rounded bg-muted"><span className="block h-full rounded bg-accent" style={{ width: `${v * 100}%` }} /></dd>
            <dd className="text-right font-mono tabular-nums">{v.toFixed(2)}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
  return (
    <Card className="space-y-6">
      <CardHeader title="How a decision is made" />
      <p className="text-lg">Severity = type of defect × role of the stone × place on the piece × how large it is</p>
      <div className="grid gap-8 lg:grid-cols-3">
        {factors("Type of defect", Object.entries(p.defects).map(([k, v]) => [k, v.base]))}
        {factors("Role of the stone", Object.entries(p.role_weight))}
        {factors("Place on the piece", Object.entries(p.zone_weight))}
      </div>
      <ul className="list-disc space-y-1 pl-5">
        <li>From {p.levels.major} a defect is major, from {p.levels.critical} it is critical. One of them is enough for rework.</li>
        <li>A piece with {p.decision.max_critical_before_reject} or more critical defects is rejected. So is a piece that cannot be repaired.</li>
        <li>A piece needs a quality score of at least {p.decision.pass_min_quality} to pass.</li>
      </ul>
      <p className="text-sm text-muted-foreground">{p.note} The reasons are in docs/POLICY.md.</p>
    </Card>
  );
}

function Editor({ view }: { view: PolicyView }) {
  const [text, setText] = useState(view.text);
  const [open, setOpen] = useState(false);
  const client = useQueryClient();
  const change = useMutation({
    mutationFn: (undo: boolean) => undo ? post<PolicyView>("/api/policy/undo")
      : get<PolicyView>("/api/policy", { method: "PUT", body: JSON.stringify({ text }), headers: { "Content-Type": "application/json" } }),
    onSuccess: (updated) => client.setQueryData(["policy"], updated),
  });
  return (
    <Card className="space-y-4">
      <CardHeader title="Change the rules">
        <div className="flex flex-wrap gap-3">
          {view.can_undo && <Button disabled={change.isPending} onClick={() => change.mutate(true)}><Undo2 aria-hidden /> Undo the last change</Button>}
          <Button aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "Close the file" : "Open the rule file"}</Button>
        </div>
      </CardHeader>
      <p>New rules apply to the next inspection. Measured results on the Research screen belong to the original rules, so undo your change before you present.</p>
      {open && (
        <>
          <textarea aria-label="configs/policy.yaml" spellCheck={false} value={text} onChange={(e) => setText(e.target.value)} className="field h-[28rem] resize-y py-3 font-mono text-sm leading-relaxed whitespace-pre" />
          <div className="flex flex-wrap gap-3">
            <Button variant="primary" disabled={text === view.text || change.isPending} onClick={() => change.mutate(false)}><Save aria-hidden /> Check and save</Button>
            <Button disabled={text === view.text} onClick={() => { setText(view.text); change.reset(); }}><RotateCcw aria-hidden /> Discard my edits</Button>
          </div>
        </>
      )}
      {change.isError && <p role="alert" className="border-l-3 border-reject pl-3">Not saved. {change.error.message}</p>}
    </Card>
  );
}

function DemoData() {
  const client = useQueryClient();
  const [asking, setAsking] = useState(false);
  const [progress, setProgress] = useState<Schemas["DemoProgress"] | null>(null);
  const reset = useMutation({
    mutationFn: async () => {
      setAsking(false);
      setProgress({ share: 0, text: "Starting" });
      for await (const event of events<{ progress: Schemas["DemoProgress"]; done: Schemas["DemoDone"] }>("/api/demo/reset", { method: "POST" })) {
        if (event[0] === "done") return event[1];
        setProgress(event[1]);
      }
      throw new Error("The demo data was not finished. Please try again.");
    },
    onSettled: () => { setProgress(null); for (const key of ["analytics", "inspections", "review", "batches", "health"]) client.invalidateQueries({ queryKey: [key] }); },
  });
  return (
    <Card className="space-y-4">
      <CardHeader title="Demo data"><SourceBadge sources={["simulated-demo"]} /></CardHeader>
      <p>Replaces the simulated inspections by fresh ones, so the dashboard and the charts start clean. Your own inspections stay.</p>
      {progress ? (
        <div role="status"><progress className="h-2 w-full accent-(--accent)" value={progress.share} max={1} aria-label="Making demo data" /><p className="mt-1 font-mono text-sm">{progress.text}</p></div>
      ) : asking ? (
        <div className="flex flex-wrap items-center gap-3"><span>This takes about a minute or two. Start now?</span><Button variant="primary" onClick={() => reset.mutate()}>Yes, replace the demo data</Button><Button onClick={() => setAsking(false)}>Cancel</Button></div>
      ) : <Button onClick={() => setAsking(true)}><RotateCcw aria-hidden /> Reset the demo data</Button>}
      {reset.isSuccess && <p role="status">Done: {reset.data.inspections} simulated inspections, {reset.data.pending_reviews} waiting for review.</p>}
      {reset.isError && <p role="alert" className="border-l-3 border-reject pl-3">{reset.error.message}</p>}
    </Card>
  );
}
