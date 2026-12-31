import { BellRing, Play, Square, TriangleAlert } from "lucide-react";
import { AnimatePresence } from "motion/react";
import * as motion from "motion/react-client";
import { useEffect, useRef, useState } from "react";
import { DecisionBadge, SourceBadge } from "@/components/badges";
import { ControlChart } from "@/components/ControlChart";
import { DesignMap } from "@/components/DesignMap";
import { SelectField } from "@/components/Field";
import { PageHeader } from "@/components/PageHeader";
import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { search, useDesign, useDesigns, type Schemas } from "@/lib/api";
import { events } from "@/lib/stream";
import { cn } from "@/lib/utils";

type Piece = Schemas["SimEvent"];
const ON_BELT = 8;

/** A production line in which one stone position starts to fail. Every piece is really rendered and really inspected. */
export function Simulator() {
  const [design, setDesign] = useState("HALO-01");
  const [slot, setSlot] = useState("H01");
  const [after, setAfter] = useState("10");
  const [kind, setKind] = useState("missing");
  // Every run draws its own random pieces. The same number always gives the same run, so a demo can be rehearsed.
  const [seed, setSeed] = useState("2");
  const [count, setCount] = useState("40");
  const [pieces, setPieces] = useState<Piece[]>([]);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const abort = useRef<AbortController>(null);
  useEffect(() => () => abort.current?.abort(), []);
  // the simulator can only draw the designs that were used in training
  const designs = useDesigns().data?.filter((d) => !d.held_out && d.source === "synthetic-cad");
  const spec = useDesign(design).data;

  const start = async () => {
    abort.current = new AbortController();
    setPieces([]);
    setError(null);
    setRunning(true);
    try {
      const path = `/api/sim/stream${search({ design, pieces: count, drift_slot: slot, drift_after: after, kind, seed })}`;
      for await (const event of events<{ piece: Piece; done: Schemas["SimDone"] }>(path, { signal: abort.current.signal })) {
        if (event[0] === "piece") setPieces((p) => [...p, event[1]]);
      }
    } catch (e) {
      if (!abort.current.signal.aborted) setError(e as Error);
    }
    setRunning(false);
  };
  const last = pieces.at(-1);
  const first = pieces.find((p) => p.alerts.length);
  const alarm = last?.alerts[0] ?? first?.alerts[0];
  const passed = pieces.filter((p) => p.decision === "PASS").length;
  return (
    <div className="space-y-6 projector:space-y-4">
      <PageHeader title="Simulator" about="A production line on which one stone position starts to fail."
        idea={["Statistical process control", "One bad piece can be chance. The control chart watches the whole line, and a test at every slot finds the one that fails too often."]}>
        <span className="inline-flex items-center gap-2 rounded-lg bg-review px-4 py-2 font-semibold text-on-review"><TriangleAlert aria-hidden className="size-5" /> SIMULATION</span>
        <SourceBadge sources={["simulated-demo"]} />
      </PageHeader>
      <Card className="grid items-end gap-4 sm:grid-cols-3 xl:grid-cols-[repeat(6,minmax(0,1fr))_auto] projector:xl:grid-cols-4">
        <SelectField label="Design" value={design} disabled={running} options={designs?.map((d) => d.design_id) ?? [design]} onChange={(v) => { setDesign(v); setSlot(""); setPieces([]); }} />
        <SelectField label="Slot that fails" value={slot} all={slot ? undefined : "Choose a slot"} disabled={running} options={spec?.spec.slots.map((s) => s.slot_id) ?? [slot]} onChange={setSlot} />
        <SelectField label="It fails after" value={after} disabled={running} options={["10", "15", "20"].map((n) => [n, `${n} pieces`] as const)} onChange={setAfter} />
        <SelectField label="What goes wrong" value={kind} disabled={running} options={[["missing", "Stone missing"], ["misaligned", "Stone off-centre"]]} onChange={setKind} />
        <SelectField label="Length of the run" value={count} disabled={running} options={["30", "40", "60"].map((n) => [n, `${n} pieces`] as const)} onChange={setCount} />
        <SelectField label="Random pieces" value={seed} disabled={running} options={["1", "2", "3", "4"].map((n) => [n, `Run ${n}`] as const)} onChange={setSeed} />
        {running ? <Button onClick={() => abort.current?.abort()}><Square aria-hidden /> Stop</Button>
          : <Button variant="primary" disabled={!slot} onClick={start}><Play aria-hidden /> Start the line</Button>}
      </Card>
      {error && <ErrorState error={error} retry={start} />}

      <Card className="dark overflow-hidden bg-background">
        <CardHeader title={last ? `Piece ${last.piece} of ${last.total}` : "The line is standing still"}>
          {last && <span className="font-mono tabular-nums">{passed} passed, {pieces.length - passed} did not</span>}
        </CardHeader>
        <ul className="flex h-44 gap-4" aria-label="Newest pieces">
          <AnimatePresence initial={false} mode="popLayout">
            {pieces.slice(-ON_BELT).reverse().map((p) => (
              <motion.li key={p.piece} layout initial={{ opacity: 0, x: -120 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.4, ease: "easeOut" }} className="w-36 shrink-0">
                <span className="block aspect-4/3 overflow-hidden rounded-xl"><img src={p.thumbnail} alt={`Piece ${p.piece}`} className="size-full scale-[1.7] object-cover" /></span>
                <span className="mt-2 flex items-center justify-between gap-1"><DecisionBadge decision={p.decision} /><span className="font-mono text-sm text-muted-foreground">{p.piece}</span></span>
              </motion.li>
            ))}
          </AnimatePresence>
          {!pieces.length && <li className="self-center text-muted-foreground">{running ? "The first piece is being made." : "Press Start the line. Each picture is made and inspected live, so this takes a little while."}</li>}
        </ul>
        <div aria-hidden className={cn("belt", running && "belt-moving")} />
      </Card>

      {alarm && first && spec && (
        <motion.section role="alert" initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.3, ease: "easeOut" }}
          className="grid items-center gap-6 rounded-card border-2 border-reject p-5 sm:grid-cols-[minmax(0,1fr)_20rem]">
          <div className="space-y-2">
            <h2 className="flex items-center gap-3 text-3xl"><BellRing aria-hidden className="size-8 shrink-0 text-reject" /> Slot {alarm.slot_id} is drifting</h2>
            <p className="text-lg">{alarm.recent_defects} problems at this slot in the last {alarm.window} pieces. The usual rate is {Math.round(alarm.baseline_rate * 100)}%.</p>
            <p className="text-muted-foreground">First noticed at piece {first.piece}. The fault was switched on after piece {after}. A binomial test gives a chance of {alarm.p_value < 0.001 ? "less than 0.1%" : `${(alarm.p_value * 100).toFixed(1)}%`} that this is bad luck.</p>
          </div>
          <DesignMap image={spec.golden_url} labels={2} size={spec.spec.canonical_size} slots={spec.spec.slots} alt={`${design} with slot ${alarm.slot_id} marked`}
            mark={(s) => s.slot_id === alarm.slot_id ? { stroke: "var(--slot-missing)", strong: true, label: s.slot_id } : { stroke: "transparent" }} />
        </motion.section>
      )}
      {!first && last?.piece === last?.total && last && (
        <Card role="status"><strong>The run ended without an alert.</strong> The fault at {slot} was not seen often enough to rule out chance. A longer run gives the test more pieces.</Card>
      )}
      <Card>
        <CardHeader title="Control chart (p-chart)"><SourceBadge sources={["simulated-demo"]} /></CardHeader>
        <ControlChart points={last?.points ?? []} limits={last?.limits} total={Number(count)} driftAfter={pieces.length > Number(after) ? Number(after) : undefined} />
        <p className="mt-3 text-sm text-muted-foreground">Each point is a group of five pieces: the share that did not pass. The limits are learned from the first {after} pieces, before the fault starts.{(last?.limits?.upper ?? 0) >= 1 && " Those pieces already varied so much that the upper limit is 100%, so this chart cannot raise an alarm in this run. Only the test at each slot can."}</p>
      </Card>
    </div>
  );
}
