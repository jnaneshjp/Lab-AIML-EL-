import { ArrowLeft, ArrowRight, Lightbulb, LoaderCircle, X } from "lucide-react";
import { useSamples } from "@/lib/api";
import { useTour } from "@/lib/tour";
import { cn } from "@/lib/utils";
import { BEATS, STEPS } from "@/tour";
import { Button } from "./ui/button";

/** The bar of the guided demo: what the audience reads, and one button that does everything. */
export function TourBar() {
  const tour = useTour();
  const samples = useSamples().data;
  if (!tour.active) return null;
  const beat = BEATS[tour.at];
  const asked = tour.jump && samples?.find((s) => s.id === tour.jump);
  return (
    <aside aria-label="Guided demo" className="dark fixed inset-x-0 bottom-0 z-40 border-t bg-background text-foreground">
      <ol aria-label="Steps of the demo" className="flex gap-1 px-4 pt-3 lg:px-8">
        {STEPS.map((name, i) => (
          <li key={name} aria-current={beat.step === i + 1 ? "step" : undefined} className={cn("h-1 flex-1 rounded-full", i + 1 < beat.step ? "bg-accent/60" : i + 1 === beat.step ? "bg-accent" : "bg-muted")}>
            <span className="sr-only">{name}</span>
          </li>
        ))}
      </ol>
      <div className="flex items-center gap-4 px-4 py-3 lg:px-8">
        <div aria-live="polite" className="min-w-0 flex-1">
          <p className="truncate font-heading text-3xl leading-tight font-bold tracking-tight projector:text-2xl">{asked ? asked.title : beat.title}</p>
          <p className="mt-0.5 text-lg text-muted-foreground projector:text-base">
            {tour.restarting ? "Press R again to start the demo from the beginning." : asked ? "A sample you asked for. The back button returns to the demo." : beat.line}
          </p>
        </div>
        {!asked && <p className="hidden max-w-60 items-center gap-2 rounded-2xl bg-card px-4 py-2 text-sm lg:flex"><Lightbulb aria-hidden className="size-5 shrink-0 text-accent" /> {beat.idea}</p>}
        <Button size="icon" aria-label="Back" disabled={tour.at === 0 && !asked} onClick={tour.back}><ArrowLeft aria-hidden /></Button>
        {tour.at < BEATS.length - 1 && (
          <Button variant="primary" size="lg" disabled={tour.busy} onClick={tour.next} className="w-36 projector:px-3">
            {tour.busy ? <><LoaderCircle aria-hidden className="motion-safe:animate-spin" /> Running</> : <>Next <ArrowRight aria-hidden /></>}
          </Button>
        )}
        <Button variant="quiet" size="icon" aria-label="Leave the guided demo" onClick={tour.exit}><X aria-hidden /></Button>
      </div>
    </aside>
  );
}
