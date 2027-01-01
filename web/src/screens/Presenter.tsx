import { ArrowLeft, ArrowRight, MousePointerClick, TriangleAlert } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useSamples } from "@/lib/api";
import { openChannel, type TourMessage, type TourNews } from "@/lib/tour";
import { cn } from "@/lib/utils";
import { BEATS, clock, planned, STEPS } from "@/tour";

/** The speaker's own window: what to say, what to press, the clock and what comes next. It follows the demo window. */
export function Presenter() {
  const [news, setNews] = useState<TourNews | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const channel = useRef<BroadcastChannel>(null);
  const samples = useSamples().data;
  const send = (command: "next" | "back" | "hello") => channel.current?.postMessage({ command } satisfies TourMessage);

  useEffect(() => {
    const c = openChannel();
    channel.current = c;
    c.onmessage = ({ data }: MessageEvent<TourMessage>) => { if ("news" in data) setNews(data.news); };
    c.postMessage({ command: "hello" } satisfies TourMessage);
    const timer = setInterval(() => setNow(Date.now()), 500);
    const onKey = (e: KeyboardEvent) => {
      const command = { ArrowRight: "next", PageDown: "next", ArrowLeft: "back", PageUp: "back" }[e.key] as "next" | "back" | undefined;
      if (command) { e.preventDefault(); c.postMessage({ command } satisfies TourMessage); }
    };
    addEventListener("keydown", onKey);
    return () => { c.close(); clearInterval(timer); removeEventListener("keydown", onKey); };
  }, []);

  if (!news?.active) {
    return (
      <main className="dark flex min-h-dvh flex-col items-center justify-center gap-4 bg-background p-8 text-center text-foreground">
        <h1 className="text-4xl">Presenter notes</h1>
        <p className="max-w-md text-lg text-muted-foreground">Press "Start the demo" in the other window. These notes then follow it.</p>
      </main>
    );
  }
  const beat = BEATS[news.at];
  const after = BEATS[news.at + 1];
  const elapsed = Math.max(0, (now - news.startedAt) / 1000);
  const late = elapsed - planned(news.at + 1); // later than this beat should have ended
  const last = !after;
  const jumped = news.jump && samples?.find((s) => s.id === news.jump)?.title;
  return (
    <main className="dark min-h-dvh bg-background p-5 text-foreground">
      <div className="mx-auto max-w-5xl space-y-5">
        <header className="flex flex-wrap items-center justify-between gap-4">
          <p className="text-lg text-muted-foreground">Step {beat.step} of {STEPS.length}: <strong className="text-foreground">{STEPS[beat.step - 1]}</strong></p>
          <p role="timer" aria-label="Time since the start" className="text-right">
            <span className="font-mono text-5xl font-semibold tabular-nums">{clock(elapsed)}</span>
            <span className="ml-3 text-muted-foreground">of {clock(planned(BEATS.length))}</span>
            <span className={cn("block text-sm", late > 15 ? "font-semibold text-review" : "text-muted-foreground")}>
              {last ? "Time for questions" : late > 15 ? `${Math.round(late)} s late: say less, go on` : "On time"}
            </span>
          </p>
        </header>
        <Card className="space-y-4 p-6">
          {jumped ? <h1 className="text-3xl">Sample: {jumped}</h1> : <h1 className="text-3xl">{beat.title}</h1>}
          <p className="text-accent">{beat.idea}</p>
          {jumped ? <p className="text-2xl leading-snug">Read the decision from the screen, then press next to go on with the talk.</p> : (
            <ul className="space-y-3 text-2xl leading-snug">{beat.say.map((s) => <li key={s} className="border-l-3 border-accent pl-4">{s}</li>)}</ul>
          )}
          {beat.press && !jumped && <p className="flex gap-3 rounded-2xl bg-muted px-4 py-3 text-lg"><MousePointerClick aria-hidden className="mt-0.5 size-6 shrink-0 text-accent" /> {beat.press}</p>}
          <dl className="flex flex-wrap gap-x-8 gap-y-1">
            {news.decision && <div className="flex gap-2"><dt className="text-muted-foreground">Live answer</dt><dd className="font-semibold">{news.decision}</dd></div>}
            {beat.step >= 4 && beat.step <= 6 && <div className="flex gap-2"><dt className="text-muted-foreground">Production line</dt><dd className="font-semibold">{news.line}</dd></div>}
          </dl>
          {news.cached && <p className="flex gap-2 text-review"><TriangleAlert aria-hidden className="size-6 shrink-0" /> The live run failed. The screen shows a cached result and says so. Say it too.</p>}
        </Card>
        {beat.ask && !jumped && (
          <Card>
            <h2 className="text-lg">If the examiner asks</h2>
            <dl className="mt-3 space-y-3">{beat.ask.map(([q, a]) => <div key={q}><dt className="font-semibold">{q}</dt><dd className="text-muted-foreground">{a}</dd></div>)}</dl>
          </Card>
        )}
        <footer className="flex items-center gap-4">
          <p className="min-w-0 flex-1 text-lg text-muted-foreground">{after ? <>Next: <span className="text-foreground">{after.title}</span></> : "This is the last page."}</p>
          <Button size="lg" onClick={() => send("back")}><ArrowLeft aria-hidden /> Back</Button>
          <Button size="lg" variant="primary" disabled={last} onClick={() => send("next")}>Next <ArrowRight aria-hidden /></Button>
        </footer>
      </div>
    </main>
  );
}
