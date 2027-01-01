import type { Evidence } from "@/concepts";
import { cn } from "@/lib/utils";
import { SourceBadge } from "./badges";

/** Measured numbers as bars, with the file they come from. The row we use in the app is blue. */
export function EvidenceBars({ evidence }: { evidence: Evidence }) {
  const { title, rows, note, file } = evidence;
  return (
    <section>
      <h3 className="mb-2 flex flex-wrap items-center justify-between gap-2">{title} <SourceBadge sources={[file.data_source]} /></h3>
      <dl className="space-y-1.5">
        {rows.map((r) => (
          <div key={r.name} className={cn("grid grid-cols-[11rem_minmax(0,1fr)_auto] items-center gap-3 text-sm", r.used && "font-semibold")}>
            <dt>{r.name}</dt>
            <dd className="contents">
              {r.share == null ? <span /> : (
                <span className="h-2.5 overflow-hidden rounded-r-sm bg-muted">
                  <span className={cn("block h-full rounded-r-sm", r.used ? "bg-accent" : "bg-control")} style={{ width: `${r.share * 100}%` }} />
                </span>
              )}
              <span className="text-right font-mono tabular-nums">{r.text}</span>
            </dd>
          </div>
        ))}
      </dl>
      <p className="mt-2 text-sm text-muted-foreground">{note} <span className="font-mono text-xs">{file.file}</span></p>
    </section>
  );
}
