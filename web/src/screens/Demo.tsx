import { ArrowRight, CircleCheck, Monitor, Presentation, TriangleAlert } from "lucide-react";
import { useReducedMotion } from "motion/react";
import * as motion from "motion/react-client";
import { Link } from "react-router";
import { Logo } from "@/components/TopNav";
import { Button } from "@/components/ui/button";
import { CONCEPTS } from "@/concepts";
import { useHealth, useSamples } from "@/lib/api";
import { useTour } from "@/lib/tour";
import { BEATS, clock, planned } from "@/tour";

const KEYS = [["→  ←", "Next and back (a clicker works too)"], ["1 to 9", "Run a sample"], ["F", "Full screen"], ["P", "Projector mode"], ["R, R", "Start again"], ["Esc", "Leave"]];

/** The pages of the guided demo that are not screens of the app: the start, the problem, the overview and the end. */
export function Demo() {
  const tour = useTour();
  const page = !tour.active ? <Lobby /> : tour.at === 0 ? <Problem /> : tour.at === BEATS.length - 1 ? <End /> : <Overview />;
  return <main id="main" className={tour.active ? "h-dvh" : ""}>{page}</main>;
}

function Lobby() {
  const { start } = useTour();
  const health = useHealth();
  const ok = health.data?.status === "ok";
  return (
    <div className="dark min-h-dvh bg-background px-6 py-6 text-foreground lg:px-12">
      <div className="mx-auto flex max-w-[90rem] items-center justify-between"><Logo /><Button asChild variant="quiet"><Link to="/dashboard">Open the app</Link></Button></div>
      <div className="mx-auto mt-10 grid max-w-[90rem] items-end gap-12 lg:grid-cols-[3fr_2fr]">
        <div>
          <h1 className="display text-[clamp(3rem,7vw,7rem)]">Guided demo</h1>
          <p className="mt-6 max-w-xl text-xl text-muted-foreground">Seven steps in about {Math.round(planned(BEATS.length) / 60)} minutes. Press one key to go on; the app does the rest, live.</p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Button variant="primary" size="lg" autoFocus onClick={start}>Start the demo <ArrowRight aria-hidden /></Button>
            <Button size="lg" onClick={() => window.open("/presenter", "jewelinspect-notes", "width=900,height=800")}><Monitor aria-hidden /> Open my notes</Button>
          </div>
          <p role="status" className="mt-8 flex max-w-xl items-start gap-3">
            {health.isPending ? "Checking the models." : ok ? <><CircleCheck aria-hidden className="size-6 shrink-0 text-pass" /> All models are ready on this computer.</>
              : <><TriangleAlert aria-hidden className="size-6 shrink-0 text-review" /> {health.error?.message ?? health.data?.warnings.join(" ")}</>}
          </p>
        </div>
        <div className="rounded-card bg-card p-6">
          <h2 className="flex items-center gap-2 text-xl"><Presentation aria-hidden className="size-5 text-accent" /> Keys</h2>
          <dl className="mt-4 space-y-3">
            {KEYS.map(([k, what]) => <div key={k} className="flex gap-4"><dt className="w-20 shrink-0 font-mono text-accent">{k}</dt><dd>{what}</dd></div>)}
          </dl>
          <p className="mt-5 border-t pt-4 text-sm text-muted-foreground">Put the notes on the laptop screen and this window on the projector. Planned time: {clock(planned(BEATS.length))}.</p>
        </div>
      </div>
    </div>
  );
}

const FOUND = 0.78; // here the ring of light is around the empty seat; afterwards the film repairs the ring

/** The stones fly in, one seat stays empty. Our own 3D film, played slowly and stopped at the empty seat. */
function Problem() {
  const still = useReducedMotion();
  return (
    <div className="dark relative h-full overflow-hidden bg-[#0a2f86] text-foreground">
      <video src="/film/story.webm" poster={still ? "/film/story.jpg" : "/film/story-start.jpg"} autoPlay={!still} muted playsInline aria-hidden tabIndex={-1}
        onPlay={(e) => { e.currentTarget.playbackRate = 0.5; }}
        onTimeUpdate={(e) => { const v = e.currentTarget; if (v.currentTime >= FOUND * v.duration) v.pause(); }}
        className="absolute inset-0 size-full object-cover object-right" />
      <div className="relative flex h-full max-w-[90rem] flex-col justify-center px-6 pb-32 lg:px-12">
        <h1 className="display max-w-[38vw] text-[clamp(2.25rem,5vw,6rem)]">Can you find the empty seat?</h1>
        <p className="mt-6 text-lg">3D illustration of our design HALO-01</p>
      </div>
    </div>
  );
}

function Overview() {
  return (
    <div className="dark flex h-full flex-col justify-center bg-[#1230d8] px-6 pb-32 text-foreground lg:px-12">
      <h1 className="display text-[clamp(2.5rem,5.5vw,5.5rem)]">Seven AI ideas, one decision</h1>
      <ol className="mt-10 grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-7 projector:mt-6 projector:gap-2">
        {CONCEPTS.map(({ stage, step, idea, icon: Icon }, i) => (
          <motion.li key={stage} initial={{ opacity: 0, y: 40 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, delay: 0.15 + i * 0.12, ease: [0.16, 1, 0.3, 1] }}
            className="flex flex-col gap-3 rounded-card bg-[#070b1f] p-4 lg:min-h-56 projector:min-h-0 projector:p-3">
            <Icon aria-hidden className="size-8 text-accent" />
            <p className="font-heading text-xl font-bold projector:text-base">{i + 1}. {step}</p>
            <p className="text-sm text-muted-foreground">{idea}</p>
          </motion.li>
        ))}
      </ol>
    </div>
  );
}

function End() {
  const samples = useSamples().data ?? [];
  return (
    <div className="dark flex h-full flex-col justify-center overflow-y-auto bg-[#1230d8] px-6 pb-32 text-foreground lg:px-12">
      <h1 className="display text-[clamp(3rem,7vw,7rem)]">Questions?</h1>
      <p className="mt-4 max-w-3xl text-lg">Jnanesh J P, Jhenkar H N and Likhith. Guide: Prof. Sahana D Shejwadkar. RV College of Engineering, Bengaluru.</p>
      <ol className="mt-8 grid gap-2 sm:grid-cols-3 projector:mt-4">
        {samples.slice(0, 9).map((s, i) => <li key={s.id} className="flex items-center gap-3 rounded-2xl bg-[#070b1f] px-4 py-3 projector:py-2"><kbd className="font-mono text-xl text-accent">{i + 1}</kbd> {s.title}</li>)}
      </ol>
    </div>
  );
}
