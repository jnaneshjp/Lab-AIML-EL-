import { Pause, Play } from "lucide-react";
import { useReducedMotion } from "motion/react";
import { useRef, useState } from "react";

/** The ring turning in the background. It is our own 3D render (tools/render_ring_film.py), not footage. */
export function LoopFilm() {
  const still = useReducedMotion();
  const video = useRef<HTMLVideoElement>(null);
  const [playing, setPlaying] = useState(!still);
  return (
    <>
      <video ref={video} src="/film/loop.webm" poster="/film/loop.jpg" autoPlay={!still} loop muted playsInline aria-hidden tabIndex={-1}
        onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)} className="film-top size-full object-cover max-md:object-[84%_50%]" />
      <button type="button" aria-label={playing ? "Pause the film" : "Play the film"}
        onClick={() => (playing ? video.current?.pause() : video.current?.play())}
        className="absolute right-6 bottom-6 z-10 flex size-11 items-center justify-center rounded-full border border-white/40 bg-black/25 text-white hover:bg-black/45">
        {playing ? <Pause aria-hidden className="size-5" /> : <Play aria-hidden className="size-5" />}
      </button>
    </>
  );
}
