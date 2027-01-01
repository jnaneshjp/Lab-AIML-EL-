import { useMotionValueEvent, useReducedMotion, useScroll, useSpring, useTransform, type MotionValue } from "motion/react";
import * as motion from "motion/react-client";
import { useEffect, useRef, useState } from "react";

/** What is said while the film is between `from` and `to` (0 = first frame, 1 = last). */
const SCENES = [
  { from: 0, to: 0.3, title: "Thirteen stones, thirteen seats", text: "The system knows the design, so it knows where every stone belongs." },
  { from: 0.36, to: 0.52, title: "One seat stays empty", text: "Twelve small stones look alike. A tired eye passes over the gap." },
  { from: 0.58, to: 0.84, title: "The AI finds it: seat H05", text: "A neural network finds the stones. Image registration gives every seat its name." },
  { from: 0.9, to: 1, title: "Whole again", text: "The jeweller resets the stone, and the ring is checked once more." },
];
// middle of seat H05 in the film, which is 1280 × 720; the camera does not move any more when it is shown
const SEAT = { x: 1127, y: 501, r: 60 };

/** A film that is played by scrolling: down is forward, up is back. The presenter decides how long each scene stays. */
export function Story() {
  const still = useReducedMotion();
  const section = useRef<HTMLElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const { scrollYProgress } = useScroll({ target: section, offset: ["start start", "end end"] });
  const played = useTransform(scrollYProgress, [0, 0.92], [0, 1]); // the finished ring stays a moment
  const time = useSpring(played, { stiffness: 120, damping: 28, mass: 0.4 }); // a mouse wheel moves in jumps
  const [film, setFilm] = useState<string>();

  // The whole film is loaded first: jumping inside a file that is still arriving would stutter.
  useEffect(() => {
    if (still) return;
    let url = "";
    let gone = false;
    fetch("/film/story.webm").then((r) => r.blob()).then((blob) => {
      if (gone) return;
      url = URL.createObjectURL(blob);
      setFilm(url);
    }).catch(() => {}); // the poster stays, and the text still tells the story
    return () => { gone = true; URL.revokeObjectURL(url); };
  }, [still]);

  const show = (t: number) => {
    const v = video.current;
    // while the browser is still looking for the last frame, wait: `onSeeked` asks again
    if (v?.duration && !v.seeking && Math.abs(v.currentTime - t * v.duration) > 0.02) v.currentTime = Math.min(t, 0.999) * v.duration;
  };
  useMotionValueEvent(time, "change", show);
  const found = useTransform(time, [0.7, 0.74, 0.84, 0.87], [0, 1, 1, 0]);

  if (still) {
    return (
      <section id="story" className="dark bg-[#0a2f86] px-6 py-24 lg:px-12">
        <div className="mx-auto max-w-5xl space-y-12">
          <img src="/film/story.jpg" alt="A halo ring seen from above. One of its twelve small seats is empty." className="rounded-card" />
          {SCENES.map((s) => <div key={s.title}><h2 className="display text-5xl">{s.title}</h2><p className="mt-3 text-lg">{s.text}</p></div>)}
        </div>
      </section>
    );
  }
  return (
    <section id="story" ref={section} className="dark relative h-[500vh] bg-[#0a2f86]">
      <div className="sticky top-0 h-dvh overflow-hidden">
        <video ref={video} src={film} poster="/film/story-start.jpg" muted playsInline preload="auto" aria-hidden tabIndex={-1}
          onLoadedData={() => show(time.get())} onSeeked={() => show(time.get())} className="film-top absolute inset-0 size-full object-cover max-md:object-right" />
        <motion.svg aria-hidden style={{ opacity: found }} viewBox="0 0 1280 720" preserveAspectRatio="xMidYMid slice" className="film-top absolute inset-0 size-full max-md:hidden">
          <circle cx={SEAT.x} cy={SEAT.y} r={SEAT.r} fill="none" stroke="#fff" strokeWidth="3" />
        </motion.svg>
        <div className="relative mx-auto h-full max-w-[90rem] px-6 lg:px-12">
          {SCENES.map((s) => <Scene key={s.title} {...s} time={time} />)}
        </div>
        <p className="absolute bottom-5 left-6 text-sm text-white/85 lg:left-12">3D illustration of our halo ring design</p>
      </div>
    </section>
  );
}

function Scene({ from, to, title, text, time }: (typeof SCENES)[number] & { time: MotionValue<number> }) {
  const edge = 0.04;
  const at = [from - edge, from, to, to + edge];
  const opacity = useTransform(time, at, [0, 1, 1, 0]);
  const y = useTransform(time, at, [60, 0, 0, -60]);
  return (
    <motion.div style={{ opacity, y }} className="pointer-events-none absolute bottom-20 left-6 max-w-[34rem] lg:bottom-28 lg:left-12 xl:max-w-[38rem]">
      <h2 className="display text-[clamp(2.5rem,5.2vw,5.5rem)]">{title}</h2>
      <p className="mt-5 max-w-md text-lg">{text}</p>
    </motion.div>
  );
}
