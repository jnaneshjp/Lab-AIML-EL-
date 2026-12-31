import { ArrowLeft, ArrowRight } from "lucide-react";
import { SourceBadge } from "@/components/badges";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { CONCEPTS, type Evidence } from "@/concepts";
import { useEda, useResults } from "@/lib/api";
import type { Inspection } from "@/lib/inspect";
import { cn } from "@/lib/utils";
import { BeforeAfter } from "./BeforeAfter";
import { frame, photoCircles, PhotoWindow } from "./PhotoWindow";

/** One pipeline stage explained: its real picture, the AIML concept in plain words, what it did here, and the proof. */
export function StageDetail({ index, inspection, onOpen }: { index: number; inspection: Inspection; onOpen: (step: number) => void }) {
  const c = CONCEPTS[index];
  const results = useResults().data;
  const eda = useEda().data;
  const evidence = results ? c.evidence?.(results.files, inspection.result.design_id) : null;
  const finding = eda?.figures.find((f) => f.key === c.eda);
  const missing = results?.missing.find((m) => m.file.includes(c.test ?? "none"));
  const picture = inspection.stages!.find((s) => s.name === c.stage)?.image_url;
  const photo = inspection.images.photo;

  const size: [number, number] = inspection.result.image_size ?? [640, 640];
  // the quality stage outlines the whole piece, so it needs more room around the stones
  const view = frame(photoCircles(inspection.result.slots!), size[0], c.stage === "quality" ? 2 : undefined);
  const show = (href: string, alt: string) => <PhotoWindow href={href} alt={alt} view={view} size={size} />;

  return (
    <div className="grid items-start gap-6 projector:gap-4 lg:grid-cols-[5fr_6fr]">
      <div className="space-y-5 projector:space-y-3">
      <Card className="dark bg-background p-3">
        {c.stage === "preprocess" && photo && picture ? (
          <BeforeAfter before={show(photo, "Photo")} after={show(picture, "Corrected")} beforeLabel="Photo" afterLabel="Corrected" />
        ) : (picture ?? photo) ? (
          show((picture ?? photo)!, `What the stage "${c.step}" produced`)
        ) : (
          <p className="p-8 text-center text-muted-foreground">This stage has no picture for this inspection.</p>
        )}
      </Card>
      {evidence && <EvidenceBars evidence={evidence} />}
      </div>

      <div className="space-y-5 projector:space-y-3">
        <header className="space-y-2">
          <p className="text-sm font-medium text-accent">Rubric: {c.rubric}</p>
          <h2 className="text-4xl leading-tight">{c.idea}</h2>
          <p className="text-xl">{c.line}</p>
        </header>
        <div className="grid gap-x-6 gap-y-4 sm:grid-cols-2">
          <section><h3>How it works</h3><p className="mt-1 text-muted-foreground">{c.how}</p></section>
          <section><h3>Why we chose it</h3><p className="mt-1 text-muted-foreground">{c.why}</p></section>
        </div>
        <section className="rounded-lg border-l-3 border-accent bg-accent/10 px-4 py-3">
          <h3 className="mb-1 flex flex-wrap items-center justify-between gap-2">
            On this piece <SourceBadge sources={[inspection.result.data_source]} />
          </h3>
          {c.here(inspection).map((line) => <p key={line}>{line}</p>)}
        </section>
        {finding && (
          <section>
            <h3 className="flex flex-wrap items-center justify-between gap-2">What our EDA showed <SourceBadge sources={[eda!.data_source]} /></h3>
            <p className="mt-1 text-sm text-muted-foreground">{finding.insight}</p>
          </section>
        )}
        {missing && <p className="text-sm text-muted-foreground">{missing.title}, final test: not yet measured.</p>}
        <div className="flex justify-between gap-3">
          <Button disabled={index === 0} onClick={() => onOpen(index - 1)}><ArrowLeft aria-hidden /> Back</Button>
          <Button variant="primary" onClick={() => onOpen(index + 1)}>
            {index + 1 < CONCEPTS.length ? `Next: ${CONCEPTS[index + 1].step}` : "See the result"} <ArrowRight aria-hidden />
          </Button>
        </div>
      </div>
    </div>
  );
}

function EvidenceBars({ evidence }: { evidence: Evidence }) {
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
