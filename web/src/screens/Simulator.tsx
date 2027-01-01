import { BellRing, History, Play, Square, TriangleAlert } from "lucide-react";
import { AnimatePresence } from "motion/react";
import * as motion from "motion/react-client";
import { DecisionBadge, SourceBadge } from "@/components/badges";
import { ControlChart } from "@/components/ControlChart";
import { DesignMap } from "@/components/DesignMap";
import { SelectField } from "@/components/Field";
import { PageHeader } from "@/components/PageHeader";
import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { useDesign, useDesigns } from "@/lib/api";
import { alertsBySlot, useSimulation } from "@/lib/simulation";
import { cn } from "@/lib/utils";

const ON_BELT = 8;

/** A production line in which one stone position starts to fail. Every piece is really rendered and really inspected. */
export function Simulator() {
  const live = useSimulation();
  const { setSetup, error, start, stop, recording, showLive } = live;
  const { kind, seed } = live.setup;
  const pieces = recording?.pieces ?? live.pieces;
  const running = live.running && !recording;
  const design = recording?.setup.design ?? live.setup.design;
  const slot = recording?.setup.drift_slot ?? live.setup.slot;
  const after = String(recording?.setup.drift_after ?? live.setup.after);
  const count = String(recording?.setup.pieces ?? live.setup.count);
  // the simulator can only draw the designs that were used in training
  const designs = useDesigns().data?.filter((d) => !d.held_out && d.source === "synthetic-cad");
  const spec = useDesign(design).data;
  const last = pieces.at(-1);
  // The first slot keeps the headline. The tests look at many slots, so another one can raise a false alarm in between.
  const [main, ...others] = alertsBySlot(pieces);
  const alarm = main?.latest;
  const passed = pieces.filter((p) => p.decision === "PASS").length;
  return (
    <div className="space-y-6 projector:space-y-4">
      <PageHeader title="Simulator" about="A production line on which one stone position starts to fail."
        idea={["Statistical process control", "One bad piece can be chance. The control chart watches the whole line, and a test at every slot finds the one that fails too often."]}>
        <span className="inline-flex items-center gap-2 rounded-lg bg-review px-4 py-2 font-semibold text-on-review"><TriangleAlert aria-hidden className="size-5" /> SIMULATION</span>
        <SourceBadge sources={["simulated-demo"]} />
      </PageHeader>
      {!recording && <Card className="grid items-end gap-4 sm:grid-cols-3 xl:grid-cols-[repeat(6,minmax(0,1fr))_auto] projector:xl:grid-cols-4">
        <SelectField label="Design" value={design} disabled={running} options={designs?.map((d) => d.design_id) ?? [design]} onChange={(design) => setSetup({ design, slot: "" })} />
        <SelectField label="Slot that fails" value={slot} all={slot ? undefined : "Choose a slot"} disabled={running} options={spec?.spec.slots.map((s) => s.slot_id) ?? [slot]} onChange={(slot) => setSetup({ slot })} />
        <SelectField label="It fails after" value={after} disabled={running} options={["10", "15", "20"].map((n) => [n, `${n} pieces`] as const)} onChange={(after) => setSetup({ after })} />
        <SelectField label="What goes wrong" value={kind} disabled={running} options={[["missing", "Stone missing"], ["misaligned", "Stone off-centre"]]} onChange={(kind) => setSetup({ kind })} />
        <SelectField label="Length of the run" value={count} disabled={running} options={["30", "40", "60"].map((n) => [n, `${n} pieces`] as const)} onChange={(count) => setSetup({ count })} />
        <SelectField label="Random pieces" value={seed} disabled={running} options={["1", "2", "3", "4"].map((n) => [n, `Run ${n}`] as const)} onChange={(seed) => setSetup({ seed })} />
        {running ? <Button onClick={stop}><Square aria-hidden /> Stop</Button>
          : <Button variant="primary" disabled={!slot} onClick={start}><Play aria-hidden /> Start the line</Button>}
      </Card>}
      {error && !recording && <ErrorState error={error} retry={start} />}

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

      <div id="sim-result" className="scroll-mt-4 space-y-6 projector:space-y-4">
      {/* inside the framed part, so the audience always sees it together with the alert */}
      {recording && (
        <section role="status" className="flex flex-wrap items-center gap-x-6 gap-y-3 rounded-card bg-review p-5 text-on-review">
          <History aria-hidden className="size-8 shrink-0" />
          <div className="min-w-0 flex-1">
            <strong className="text-xl">Recorded run, not live</strong>
            <p>The same line, made and inspected on this computer on {new Date(recording.recorded_at).toLocaleString("en-GB", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" })}. {live.pieces.some((p) => p.alerts.length) ? "The live line has raised its alert now." : live.running && `The live line is at piece ${live.pieces.length} of ${live.setup.count}.`}</p>
          </div>
          <Button onClick={showLive}>Show the live line</Button>
        </section>
      )}
      {alarm && spec && (
        <motion.section role="alert" initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.3, ease: "easeOut" }}
          className="grid items-center gap-6 rounded-card border-2 border-reject p-5 sm:grid-cols-[minmax(0,1fr)_20rem]">
          <div className="space-y-2">
            <h2 className="flex items-center gap-3 text-3xl"><BellRing aria-hidden className="size-8 shrink-0 text-reject" /> Slot {alarm.slot_id} is drifting</h2>
            <p className="text-lg">{alarm.recent_defects} problems at this slot in the last {alarm.window} pieces. The usual rate is {Math.round(alarm.baseline_rate * 100)}%.</p>
            <p className="text-muted-foreground">First noticed at piece {main.at[0]}. {main.slot === slot ? `The fault was switched on after piece ${after}.` : `This is a false alarm: the fault was switched on at ${slot}.`} At the usual rate, this many problems would happen by chance in {alarm.p_value < 0.001 ? "less than 0.1%" : `${(alarm.p_value * 100).toFixed(1)}%`} of cases (binomial test).</p>
            {others.map((o) => (
              <p key={o.slot}><strong>{o.slot} also raised an alert</strong>, {o.at.length === 1 ? `at piece ${o.at[0]}` : `first at piece ${o.at[0]} and last at piece ${o.at.at(-1)}`}. {o.slot === slot ? "This is the slot with the fault." : "No fault was switched on there, so it is a false alarm. We test every slot after every piece, so this can happen."}</p>
            ))}
          </div>
          <DesignMap image={spec.golden_url} labels={2} size={spec.spec.canonical_size} slots={spec.spec.slots} alt={`${design} with slot ${alarm.slot_id} marked`}
            mark={(s) => s.slot_id === alarm.slot_id ? { stroke: "var(--slot-missing)", strong: true, label: s.slot_id } : { stroke: "transparent" }} />
        </motion.section>
      )}
      {!main && last?.piece === last?.total && last && (
        <Card role="status"><strong>The run ended without an alert.</strong> The fault at {slot} was not seen often enough to rule out chance. A longer run gives the test more pieces.</Card>
      )}
      <Card>
        <CardHeader title="Control chart (p-chart)"><SourceBadge sources={["simulated-demo"]} /></CardHeader>
        <ControlChart points={last?.points ?? []} limits={last?.limits} total={Number(count)} driftAfter={pieces.length > Number(after) ? Number(after) : undefined} />
        <p className="mt-3 text-sm text-muted-foreground">Each point is a group of five pieces: the share that did not pass. The limits are learned from the first {after} pieces, before the fault starts.{(last?.limits?.upper ?? 0) >= 1 && " Those pieces already varied so much that the upper limit is 100%, so this chart cannot raise an alarm in this run. Only the test at each slot can."}</p>
      </Card>
      </div>
    </div>
  );
}
