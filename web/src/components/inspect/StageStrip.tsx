import { Check, ClipboardList, LoaderCircle } from "lucide-react";
import { CONCEPTS } from "@/concepts";
import type { Stage } from "@/lib/inspect";
import { cn } from "@/lib/utils";

type Props = {
  done: Stage[];
  running: boolean;
  /** Index of the open step; 7 is the result. */
  open: number;
  onOpen: (step: number) => void;
};

const time = (ms: number | null) => (ms == null ? "Skipped" : ms < 1 ? "<1 ms" : `${Math.round(ms)} ms`);

/** The seven stages in the order they run, then the result. While a run is going it shows progress; afterwards it is
 *  the way to walk through the explanation. */
export function StageStrip({ done, running, open, onOpen }: Props) {
  return (
    <nav aria-label="Pipeline stages" className="dark overflow-x-auto rounded-card bg-background p-2">
      <ol className="grid min-w-3xl grid-cols-8 gap-1">
        {[...CONCEPTS, null].map((c, i) => {
          const stage = done.find((s) => s.name === c?.stage);
          const finished = c ? !!stage : !running;
          const active = running && i === done.length && i < CONCEPTS.length;
          const Icon = active ? LoaderCircle : (c?.icon ?? ClipboardList);
          return (
            <li key={i}>
              <button type="button" disabled={running} onClick={() => onOpen(i)} aria-current={!running && open === i ? "step" : undefined}
                className={cn(
                  "flex h-full w-full flex-col items-start gap-1 rounded-lg border border-transparent px-3 py-2 text-left projector:px-2 transition-colors duration-200 enabled:hover:bg-muted",
                  !finished && !active && "text-muted-foreground",
                  !running && open === i && "border-accent bg-accent/15",
                )}>
                <span className={cn("flex w-full items-center justify-between", !running && "tour:hidden")}>
                  <Icon aria-hidden className={cn("size-5", (finished || active) && "text-accent", active && "motion-safe:animate-spin")} />
                  {running && finished && <Check aria-hidden className="size-4 text-pass" />}
                </span>
                <span className="font-medium projector:text-[0.9rem]">{c?.step ?? "Result"}</span>
                <span className="font-mono text-xs whitespace-nowrap text-muted-foreground tabular-nums">
                  {c ? (stage ? time(stage.ms) : active ? "Running" : "Waiting") : running ? "Waiting"
                    
                    : `in ${Math.round(done.reduce((sum, s) => sum + (s.ms ?? 0), 0))} ms`}
                </span>
              </button>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
