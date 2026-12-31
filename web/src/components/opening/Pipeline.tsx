import { useQuery } from "@tanstack/react-query";
import { useInView } from "motion/react";
import * as motion from "motion/react-client";
import { useEffect, useRef, useState } from "react";
import { DecisionBadge, SourceBadge } from "@/components/badges";
import { frame, photoCircles, PhotoWindow } from "@/components/inspect/PhotoWindow";
import { CONCEPTS, type Concept } from "@/concepts";
import { get, type Decision } from "@/lib/api";
import type { Inspection } from "@/lib/inspect";
import { cn } from "@/lib/utils";

/** The seven AI ideas. The pictures are not prepared: the page inspects the sample with the missing stone while the
 *  audience reads, and shows what each stage of that run produced. The run is not saved. */
export function Pipeline() {
  const section = useRef<HTMLElement>(null);
  const near = useInView(section, { once: true, margin: "100% 0px" });
  const run = useQuery({
    queryKey: ["opening-run"],
    enabled: near,
    staleTime: Infinity,
    queryFn: () => {
      const body = new FormData();
      body.set("sample_id", "missing_accent");
      return get<Inspection>("/api/inspect", { method: "POST", body });
    },
  });
  const [active, setActive] = useState(0);
  const inspection = run.data;
  return (
    <>
      <section id="pipeline" ref={section} className="mx-auto max-w-[90rem] px-6 pt-28 lg:px-12 lg:pt-40">
        <h2 className="display max-w-5xl text-[clamp(2.75rem,7.5vw,7.5rem)]">Seven AI ideas, one decision</h2>
        <div className="mt-12 grid gap-x-16 lg:grid-cols-2">
          <div className="sticky top-20 z-10 self-start max-lg:bg-background max-lg:py-3 lg:top-[16vh]">
            <div className="dark relative overflow-hidden rounded-card bg-background">
              {inspection ? CONCEPTS.map((c, i) => <StagePicture key={c.stage} inspection={inspection} concept={c} shown={i === active} />) : null}
              <div className="aspect-4/3 max-lg:aspect-2/1" />
              {!inspection && <p className="absolute inset-0 flex items-center justify-center p-6 text-center">{run.isError ? "The live run did not start. Open Inspect to try again." : "Inspecting a real sample now"}</p>}
            </div>
            <p className="mt-3 flex flex-wrap items-center gap-3 text-sm text-muted-foreground">
              Live run on a sample with one missing stone <SourceBadge sources={["synthetic"]} />
            </p>
          </div>
          <ol>
            {CONCEPTS.map((c, i) => <Idea key={c.stage} concept={c} number={i + 1} active={i === active} onActive={() => setActive(i)} />)}
          </ol>
        </div>
      </section>
      <Doubt inspection={inspection} />
    </>
  );
}

function Idea({ concept: c, number, active, onActive }: { concept: Concept; number: number; active: boolean; onActive: () => void }) {
  const item = useRef<HTMLLIElement>(null);
  const reading = useInView(item, { margin: "-50% 0px -50% 0px" }); // it crosses the middle of the window
  useEffect(() => { if (reading) onActive(); }, [reading]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <li ref={item} className={cn("flex min-h-[62vh] flex-col justify-center border-t py-10 transition-opacity duration-300 first:border-0 lg:min-h-[70vh]", !active && "lg:opacity-35")}>
      <p className="font-mono text-accent">{number} of {CONCEPTS.length}, {c.step}</p>
      <h3 className="display mt-3 text-[clamp(2rem,3.6vw,3.5rem)]">{c.idea}</h3>
      <p className="mt-4 text-xl font-medium">{c.line}</p>
      <p className="mt-3 max-w-prose text-lg text-muted-foreground">{c.how}</p>
    </li>
  );
}

function StagePicture({ inspection: { result, images, stages }, concept: c, shown }: { inspection: Inspection; concept: Concept; shown: boolean }) {
  const href = stages!.find((s) => s.name === c.stage)?.image_url ?? images.overlay;
  const size = result.image_size!;
  if (!href) return null;
  return (
    <motion.div aria-hidden={!shown} initial={false} animate={{ opacity: shown ? 1 : 0, scale: shown ? 1 : 1.06 }} transition={{ duration: 0.45, ease: "easeOut" }} className="absolute inset-0">
      <PhotoWindow href={href} alt={`What the stage "${c.step}" produced`} view={frame(photoCircles(result.slots!), size[0], c.stage === "quality" ? 2 : undefined)} size={size} className="size-full" />
    </motion.div>
  );
}

/** The project's own idea gets its own moment: decide twice. */
function Doubt({ inspection }: { inspection?: Inspection }) {
  const u = inspection?.result.uncertainty;
  const answers: [string, Decision | null | undefined][] = [["If the stone is missing", u?.decision_if_defect], ["If it is a false alarm", u?.decision_if_not_defect]];
  return (
    <section className="dark bg-background px-6 py-28 lg:px-12 lg:py-40">
      <div className="mx-auto max-w-[90rem]">
        <h2 className="display max-w-6xl text-[clamp(2.75rem,8vw,8rem)]">When it is not sure, it asks</h2>
        <div className="mt-14 grid items-stretch gap-4 lg:grid-cols-3">
          {answers.map(([when, decision], i) => (
            <motion.div key={when} initial={{ opacity: 0, y: 50 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true, amount: 0.4 }}
              transition={{ duration: 0.6, delay: i * 0.15, ease: [0.16, 1, 0.3, 1] }} className="rounded-card bg-card p-8">
              <p className="mb-6 text-lg text-muted-foreground">{when}</p>
              {decision ? <DecisionBadge decision={decision} large /> : <p>Waiting for the live run</p>}
            </motion.div>
          ))}
          <motion.div initial={{ opacity: 0, y: 50 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true, amount: 0.4 }}
            transition={{ duration: 0.6, delay: 0.3, ease: [0.16, 1, 0.3, 1] }} className="rounded-card bg-[#1230d8] p-8">
            <p className="mb-6 text-lg">So the final answer is</p>
            {inspection ? <DecisionBadge decision={inspection.result.decision} large /> : <p>Waiting for the live run</p>}
          </motion.div>
        </div>
        <p className="mt-10 max-w-2xl text-lg text-muted-foreground">
          The rules run twice, once with the doubtful finding and once without it. Only when the two answers differ does a person have to look.
        </p>
      </div>
    </section>
  );
}
