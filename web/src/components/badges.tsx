import { CircleCheck, Eye, FlaskConical, OctagonX, Wrench } from "lucide-react";
import type { Decision } from "@/lib/api";
import { cn } from "@/lib/utils";

// Fixed meaning in the whole app. Colour is always paired with an icon and the word.
const DECISIONS = {
  PASS: { icon: CircleCheck, style: "bg-pass text-on-decision" },
  REVIEW: { icon: Eye, style: "bg-review text-on-review" },
  REWORK: { icon: Wrench, style: "bg-rework text-on-decision" },
  REJECT: { icon: OctagonX, style: "bg-reject text-on-decision" },
};

export function DecisionBadge({ decision, large }: { decision: Decision; large?: boolean }) {
  const { icon: Icon, style } = DECISIONS[decision];
  return (
    <span className={cn("inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-sm font-semibold", large && "gap-2 rounded-lg px-4 py-2 text-2xl", style)}>
      <Icon aria-hidden className={large ? "size-7" : "size-4"} />
      {decision}
    </span>
  );
}

/** Where the data comes from. It must stand next to every number, chart and table. */
export function SourceBadge({ sources }: { sources: string[] }) {
  if (sources.length === 0) return null;
  return (
    <span className="inline-flex items-center gap-1.5 rounded-md border border-control px-2 py-0.5 text-sm text-muted-foreground">
      <FlaskConical aria-hidden className="size-3.5 shrink-0" />
      <span className="sr-only">Data source: </span>
      {/* two sources may break over two lines, but never inside a name */}
      <span className="min-w-0">{sources.map((s, i) => <span key={s}>{i > 0 && " + "}<span className="whitespace-nowrap">{s}</span></span>)}</span>
    </span>
  );
}
