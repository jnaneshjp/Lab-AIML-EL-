import type { MouseEvent } from "react";
import { designCircles, frame, RATIO } from "@/components/inspect/PhotoWindow";
import type { Schemas } from "@/lib/api";

type Circle = { slot_id: string; x: number; y: number; diameter: number };
export type Mark = { stroke?: string; fill?: string; opacity?: number; label?: string; title?: string; strong?: boolean };

type Props = {
  image: string;
  size: number;
  slots: Circle[];
  alt: string;
  mark: (slot: Circle) => Mark;
  /** Click on the picture, in design pixels. */
  onPoint?: (x: number, y: number) => void;
  onSlot?: (id: string) => void;
  whole?: boolean;
  /** Size of the labels, for a small picture. */
  labels?: number;
};

/** The design's reference picture with something drawn on every slot: ids, defect rates or an alert. */
export function DesignMap({ image, size, slots, alt, mark, onPoint, onSlot, whole, labels = 1 }: Props) {
  const view = whole || !slots.length ? { x: 0, y: 0, w: size } : frame(designCircles(slots as Schemas["Slot"][]), size, 1.2);
  const height = whole || !slots.length ? size : view.w * RATIO;
  const cx = slots.reduce((sum, s) => sum + s.x, 0) / (slots.length || 1), cy = slots.reduce((sum, s) => sum + s.y, 0) / (slots.length || 1);
  const point = (e: MouseEvent<SVGSVGElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    onPoint?.(view.x + ((e.clientX - box.left) / box.width) * view.w, view.y + ((e.clientY - box.top) / box.height) * height);
  };
  return (
    <svg viewBox={`${view.x} ${view.y} ${view.w} ${height}`} role="img" aria-label={alt} onClick={onPoint && point}
      className={`block w-full rounded-lg bg-black ${whole ? "" : "max-h-[62vh]"} ${onPoint ? "cursor-crosshair" : ""}`}>
      <image href={image} width={size} height={size} />
      {slots.map((s) => {
        const m = mark(s);
        const r = s.diameter / 2;
        const far = Math.hypot(s.x - cx, s.y - cy);
        const out = far < r ? 0 : (r + view.w * 0.035 * labels) / far; // labels sit outside the ring of stones
        return (
          <g key={s.slot_id} onClick={onSlot && ((e) => { e.stopPropagation(); onSlot(s.slot_id); })} className={onSlot && "cursor-pointer"}>
            {m.title && <title>{m.title}</title>}
            <circle cx={s.x} cy={s.y} r={r} fill={m.fill ?? "transparent"} fillOpacity={m.opacity ?? 1} stroke={m.stroke ?? "white"}
              strokeWidth={m.strong ? 5 : 2} vectorEffect="non-scaling-stroke" />
            {m.label && (
              <text x={s.x + (s.x - cx) * out} y={s.y + (s.y - cy) * out} textAnchor="middle" dominantBaseline="central" fontSize={view.w * 0.026 * labels}
                fontWeight={700} fill="white" stroke="black" strokeWidth={view.w * 0.006} paintOrder="stroke" className="font-mono">{m.label}</text>
            )}
          </g>
        );
      })}
    </svg>
  );
}
