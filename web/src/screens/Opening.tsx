import { ArrowDown, ArrowRight } from "lucide-react";
import { useScroll, useTransform } from "motion/react";
import * as motion from "motion/react-client";
import { useRef } from "react";
import { Link } from "react-router";
import { Collection } from "@/components/opening/Collection";
import { LoopFilm } from "@/components/opening/LoopFilm";
import { Pipeline } from "@/components/opening/Pipeline";
import { Story } from "@/components/opening/Story";
import { Logo } from "@/components/TopNav";
import { Button } from "@/components/ui/button";

/** The first thing the audience sees: the problem as a film, then the AI ideas in the order the talk explains them.
 *  The rest of the app stays calm; this page is the only one that is made to impress. */
export function Opening() {
  return (
    <div className="bg-background">
      <a href="#main" className="sr-only z-50 rounded-full bg-accent px-4 py-3 text-on-accent focus:not-sr-only focus:fixed focus:top-2 focus:left-2">
        Skip to content
      </a>
      <header className="dark fixed inset-x-0 top-4 z-30 mx-auto flex h-14 w-[min(60rem,calc(100%-2rem))] items-center justify-between gap-4 rounded-full border border-white/20 bg-[#0b1a5c]/85 pr-1.5 pl-3 backdrop-blur-xl">
        <Logo />
        <nav aria-label="On this page" className="hidden gap-6 font-medium sm:flex">
          <a href="#story" className="hover:underline">The problem</a>
          <a href="#pipeline" className="hover:underline">How the AI works</a>
          <Link to="/demo" className="hover:underline">Guided demo</Link>
          <Link to="/dashboard" className="hover:underline">Dashboard</Link>
        </nav>
        <Button asChild variant="primary"><Link to="/inspect">Inspect a ring</Link></Button>
      </header>
      <main id="main">
        <Hero />
        <Story />
        <Pipeline />
        <Collection />
        <Finish />
      </main>
    </div>
  );
}

function Hero() {
  const section = useRef<HTMLElement>(null);
  const { scrollYProgress } = useScroll({ target: section, offset: ["start start", "end start"] });
  const lift = useTransform(scrollYProgress, [0, 1], ["0%", "-35%"]);
  const fade = useTransform(scrollYProgress, [0, 0.7], [1, 0]);
  const zoom = useTransform(scrollYProgress, [0, 1], [1, 1.18]);
  return (
    <section ref={section} className="dark relative h-dvh min-h-[36rem] overflow-hidden bg-[#0a2f86]">
      <motion.div style={{ scale: zoom }} className="absolute inset-0"><LoopFilm /></motion.div>
      <motion.div style={{ y: lift, opacity: fade }} className="relative mx-auto flex h-full max-w-[90rem] flex-col justify-end px-6 pb-16 lg:px-12 lg:pb-20">
        <h1 aria-label="Every stone counts" className="display text-[clamp(3.5rem,min(9.6vw,18vh),11rem)]">
          {["Every", "stone", "counts"].map((word, i) => (
            // each word rises out of its own line
            <span key={word} aria-hidden className="-mb-[0.12em] block overflow-hidden pb-[0.12em]">
              <motion.span className="block" initial={{ y: "110%" }} animate={{ y: 0 }} transition={{ duration: 0.9, delay: 0.15 + i * 0.12, ease: [0.16, 1, 0.3, 1] }}>
                {word}
              </motion.span>
            </span>
          ))}
        </h1>
        <motion.div initial={{ opacity: 0, y: 24 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.7, delay: 0.65, ease: "easeOut" }}
          className="mt-7 space-y-6">
          <p className="max-w-md text-lg">An AI inspector that checks jewellery against its own design, stone by stone, and explains every decision.</p>
          <div className="flex gap-3">
            <Button asChild variant="primary" size="lg"><Link to="/inspect">Inspect a ring <ArrowRight aria-hidden /></Link></Button>
            <a href="#story" className="flex h-13 items-center gap-2 rounded-full border border-white/50 px-6 whitespace-nowrap text-lg font-medium transition-colors hover:bg-white/15">
              See how <ArrowDown aria-hidden className="size-5" />
            </a>
          </div>
        </motion.div>
      </motion.div>
    </section>
  );
}

function Finish() {
  return (
    <section className="dark bg-[#1230d8] px-6 py-28 text-center lg:py-40">
      <h2 className="display mx-auto max-w-6xl text-[clamp(2.75rem,8vw,8rem)]">Put a ring under the lens</h2>
      <p className="mx-auto mt-8 max-w-xl text-lg">Pick a sample piece. The answer is worked out live, on this computer, without the internet.</p>
      <Button asChild variant="primary" size="lg" className="mt-8"><Link to="/inspect">Inspect a ring <ArrowRight aria-hidden /></Link></Button>
      <footer className="mx-auto mt-24 max-w-4xl border-t border-white/30 pt-6 text-sm leading-relaxed">
        Jnanesh J P, Jhenkar H N and Likhith. Guide: Prof. Sahana D Shejwadkar.
        <br />RV College of Engineering, Bengaluru. Artificial Intelligence and Machine Learning (IS353IA), Experiential Learning 2026–27.
      </footer>
    </section>
  );
}
