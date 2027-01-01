import { useState, type ReactNode } from "react";

type Props = { before: ReactNode; after: ReactNode; beforeLabel: string; afterLabel: string };

/** Two pictures of the same view, one on top of the other. A range input does the dragging, so keys work too. */
export function BeforeAfter({ before, after, beforeLabel, afterLabel }: Props) {
  const [at, setAt] = useState(50);
  return (
    <div className="relative overflow-hidden rounded-lg has-focus-visible:outline-3 has-focus-visible:outline-accent">
      {after}
      <div className="absolute inset-0" style={{ clipPath: `inset(0 ${100 - at}% 0 0)` }}>{before}</div>
      <div aria-hidden className="absolute inset-y-0 w-0.5 -translate-x-1/2 bg-accent" style={{ left: `${at}%` }}>
        <span className="absolute top-1/2 left-1/2 flex size-9 -translate-1/2 items-center justify-center rounded-full bg-accent font-mono text-on-accent">↔</span>
      </div>
      <span className="absolute bottom-2 left-2 rounded-md bg-black/75 px-2 py-1 text-sm text-white">{beforeLabel}</span>
      <span className="absolute right-2 bottom-2 rounded-md bg-black/75 px-2 py-1 text-sm text-white">{afterLabel}</span>
      <input type="range" min={0} max={100} value={at} onChange={(e) => setAt(+e.target.value)}
        aria-label={`Slide between: ${beforeLabel}, ${afterLabel}`} className="absolute inset-0 size-full cursor-ew-resize opacity-0" />
    </div>
  );
}
