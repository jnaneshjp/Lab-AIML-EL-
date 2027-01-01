import { ArrowLeft, ArrowRight } from "lucide-react";
import { SourceBadge } from "@/components/badges";
import { EvidenceBars } from "@/components/EvidenceBars";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { CONCEPTS } from "@/concepts";
import { useEda, useResults } from "@/lib/api";
import type { Inspection } from "@/lib/inspect";
import { useTour } from "@/lib/tour";
import { BeforeAfter } from "./BeforeAfter";
import { frame, photoCircles, PhotoWindow } from "./PhotoWindow";

/** One pipeline stage explained: its real picture, the AIML concept in plain words, what it did here, and the proof. */
export function StageDetail({ index, inspection, onOpen }: { index: number; inspection: Inspection; onOpen: (step: number) => void }) {
  const c = CONCEPTS[index];
  const inTour = useTour().active; // the evidence then stands beside the picture, so that nothing is hidden by the bar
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
      <Card className="dark bg-background p-3 tour:[&_svg]:max-h-[calc(100dvh-20rem)]">
        {c.stage === "preprocess" && photo && picture ? (
          <BeforeAfter before={show(photo, "Photo")} after={show(picture, "Corrected")} beforeLabel="Photo" afterLabel="Corrected" />
        ) : (picture ?? photo) ? (
          show((picture ?? photo)!, `What the stage "${c.step}" produced`)
        ) : (
          <p className="p-8 text-center text-muted-foreground">This stage has no picture for this inspection.</p>
        )}
      </Card>
      {evidence && !inTour && <EvidenceBars evidence={evidence} />}
      </div>

      <div className="space-y-5 projector:space-y-3">
        <header className="space-y-2 tour:hidden">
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
        {evidence && inTour && <EvidenceBars evidence={evidence} />}
        {finding && (
          <section className="tour:hidden">
            <h3 className="flex flex-wrap items-center justify-between gap-2">What our EDA showed <SourceBadge sources={[eda!.data_source]} /></h3>
            <p className="mt-1 text-sm text-muted-foreground">{finding.insight}</p>
          </section>
        )}
        {missing && <p className="text-sm text-muted-foreground tour:hidden">{missing.title}, final test: not yet measured.</p>}
        <div className="flex justify-between gap-3 tour:hidden">
          <Button disabled={index === 0} onClick={() => onOpen(index - 1)}><ArrowLeft aria-hidden /> Back</Button>
          <Button variant="primary" onClick={() => onOpen(index + 1)}>
            {index + 1 < CONCEPTS.length ? `Next: ${CONCEPTS[index + 1].step}` : "See the result"} <ArrowRight aria-hidden />
          </Button>
        </div>
      </div>
    </div>
  );
}
