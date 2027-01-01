import type { ReactNode } from "react";
import type { Schemas } from "@/lib/api";

export const RATIO = 3 / 4; // height ÷ width of every window on a photo
/** The visible part of a picture, in its own pixels. */
export type View = { x: number; y: number; w: number };

type Circle = { x: number; y: number; d: number };
export const photoCircles = (slots: Schemas["SlotVerdict"][]): Circle[] =>
  slots.map((s) => ({ x: s.expected_xy[0], y: s.expected_xy[1], d: s.expected_diameter }));
export const designCircles = (slots: Schemas["Slot"][]): Circle[] => slots.map((s) => ({ x: s.x, y: s.y, d: s.diameter }));

/** The view that shows all stones as large as possible; the metal around them is mostly empty. */
export function frame(circles: Circle[], width: number, room = 1.12): View {
  if (!circles.length) return { x: 0, y: (width * (1 - RATIO)) / 2, w: width };
  const min = (f: (c: Circle) => number) => Math.min(...circles.map(f)), max = (f: (c: Circle) => number) => Math.max(...circles.map(f));
  const [x0, x1] = [min((c) => c.x - c.d), max((c) => c.x + c.d)];
  const [y0, y1] = [min((c) => c.y - c.d), max((c) => c.y + c.d)];
  const w = Math.max(x1 - x0, (y1 - y0) / RATIO) * room;
  return { w, x: (x0 + x1 - w) / 2, y: (y0 + y1 - w * RATIO) / 2 };
}

/** Where to look on an inspected photo. If the design could not be matched to it, the slot places are guesses: show it all. */
export function resultView(result: Schemas["InspectionResult"]): View {
  const width = result.image_size?.[0] ?? 640;
  return frame(result.registration?.ok ? photoCircles(result.slots!) : [], width);
}

/** A picture seen through a window. `size` is the size the coordinates refer to, not the size of the file. */
export function PhotoWindow({ href, alt, view, size, className, children }: { href: string; alt: string; view: View; size: [number, number]; className?: string; children?: ReactNode }) {
  return (
    <svg viewBox={`${view.x} ${view.y} ${view.w} ${view.w * RATIO}`} role="img" aria-label={alt} className={className ?? "block aspect-4/3 w-full rounded-lg bg-black"}>
      <image href={href} width={size[0]} height={size[1]} />
      {children}
    </svg>
  );
}
