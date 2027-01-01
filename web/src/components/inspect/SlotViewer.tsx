import { Minus, Plus, RotateCcw } from "lucide-react";
import { useEffect, useRef, useState, type PointerEvent } from "react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useDesign, type Schemas } from "@/lib/api";
import { slotLook } from "@/lib/explain";
import type { Inspection } from "@/lib/inspect";
import { BeforeAfter } from "./BeforeAfter";
import { designCircles, frame, PhotoWindow, RATIO, resultView, type View } from "./PhotoWindow";
import { SlotCard } from "./SlotCard";

const LAYERS = { boxes: "Boxes", ids: "Slot ids", heat: "Anomaly heatmap", glare: "Glare" } as const;
type Layer = keyof typeof LAYERS;

/** The photo with every slot on it. Everything is one SVG in photo pixels: zooming only changes its viewBox, so the
 *  marks can never slide off the stones. */
export function SlotViewer({ inspection }: { inspection: Inspection }) {
  const { result, images } = inspection;
  const slots = result.slots!;
  const design = useDesign(result.design_id).data;
  const [width, height] = result.image_size ?? [640, 640];
  const matched = !!result.registration?.ok;
  const start = resultView(result);
  const middle = [0, 1].map((i) => slots.reduce((sum, s) => sum + s.expected_xy[i], 0) / slots.length);
  const [view, setView] = useState<View>(start);
  const [layers, setLayers] = useState<Record<Layer, boolean>>({ boxes: false, ids: matched, heat: false, glare: false });
  const [compare, setCompare] = useState(false);
  const [hover, setHover] = useState<string | null>(null);
  // the first slot worth talking about is already open, so the presenter does not have to hunt for it
  const [picked, setPicked] = useState<string | null>(() => (slots.find((s) => s.status !== "ok" && !s.uncertain) ?? slots.find((s) => s.uncertain))?.slot_id ?? null);
  const svg = useRef<SVGSVGElement>(null);
  const drag = useRef<{ x: number; y: number; view: View } | null>(null);

  const zoom = (factor: number) => setView((v) => {
    const w = Math.min(Math.max(v.w * factor, width / 16), width * 1.4);
    return { w, x: v.x + (v.w - w) / 2, y: v.y + ((v.w - w) * RATIO) / 2 };
  });

  // Ctrl + wheel and trackpad pinch zoom. The plain wheel keeps scrolling the page. React's own wheel listener cannot
  // stop the browser from zooming the whole page, so this one is added by hand.
  useEffect(() => {
    const el = svg.current;
    const onWheel = (e: WheelEvent) => {
      if (!e.ctrlKey) return;
      e.preventDefault();
      zoom(Math.exp(e.deltaY / 200));
    };
    el?.addEventListener("wheel", onWheel, { passive: false });
    return () => el?.removeEventListener("wheel", onWheel);
  });

  const move = (e: PointerEvent<SVGSVGElement>) => {
    const from = drag.current;
    if (!from) return;
    if (Math.hypot(e.clientX - from.x, e.clientY - from.y) > 4) svg.current!.setPointerCapture(e.pointerId);
    const scale = from.view.w / svg.current!.clientWidth;
    setView({ ...from.view, x: from.view.x - (e.clientX - from.x) * scale, y: from.view.y - (e.clientY - from.y) * scale });
  };

  const shown = slots.find((s) => s.slot_id === (hover ?? picked));
  const canCompare = !!(images.aligned && design);

  return (
    <Card className="dark bg-background p-3">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div role="group" aria-label="What to show" className="flex rounded-lg border border-control p-0.5">
          {[false, true].map((c) => (
            <button key={String(c)} type="button" aria-pressed={compare === c} disabled={c && !canCompare} onClick={() => setCompare(c)}
              className="h-9 rounded-md px-3 text-sm font-medium disabled:opacity-50 aria-pressed:bg-accent aria-pressed:text-on-accent">
              {c ? "Compare with design" : "Slots"}
            </button>
          ))}
        </div>
        {!compare && Object.entries(LAYERS).map(([key, name]) => {
          const url = key === "heat" ? images.anomaly_layer : key === "glare" ? images.glare_layer : "drawn";
          return url && (
            <button key={key} type="button" aria-pressed={layers[key as Layer]}
              onClick={() => setLayers((l) => ({ ...l, [key]: !l[key as Layer] }))}
              className="h-10 rounded-lg border border-control px-3 text-sm aria-pressed:border-accent aria-pressed:bg-accent/20 aria-pressed:text-accent">
              {name}
            </button>
          );
        })}
      </div>

      {compare && canCompare ? (
        <Compare aligned={images.aligned!} design={design} />
      ) : (
        <div className="space-y-4">
          <div className="relative overflow-hidden rounded-lg bg-black">
            <svg ref={svg} viewBox={`${view.x} ${view.y} ${view.w} ${view.w * RATIO}`} role="group" aria-label="Photo with the stone slots"
              className="block aspect-4/3 w-full cursor-grab tour:max-h-[calc(100dvh-26rem)] touch-pan-y select-none active:cursor-grabbing"
              onPointerDown={(e) => { drag.current = { x: e.clientX, y: e.clientY, view }; }}
              onPointerMove={move} onPointerUp={() => { drag.current = null; }} onPointerLeave={() => { drag.current = null; }}
              onDoubleClick={() => zoom(0.6)}>
              {images.photo && <image href={images.photo} width={width} height={height} />}
              {layers.heat && <image href={images.anomaly_layer!} width={width} height={height} />}
              {layers.glare && <image href={images.glare_layer!} width={width} height={height} />}
              {layers.boxes && slots.map((s) => s.observed && (
                <rect key={s.slot_id} x={s.observed.bbox[0]} y={s.observed.bbox[1]} width={s.observed.bbox[2] - s.observed.bbox[0]}
                  height={s.observed.bbox[3] - s.observed.bbox[1]} fill="none" stroke="white" strokeWidth={1.5} vectorEffect="non-scaling-stroke" />
              ))}
              {result.defects!.filter((d) => !d.slot_id || d.type === "surface_anomaly").map((d) => d.bbox && (
                <rect key={d.defect_id} x={d.bbox[0]} y={d.bbox[1]} width={d.bbox[2] - d.bbox[0]} height={d.bbox[3] - d.bbox[1]}
                  fill="none" stroke="var(--slot-prong_defect)" strokeWidth={2} strokeDasharray="6 4" vectorEffect="non-scaling-stroke" />
              ))}
              {slots.map((s) => {
                const look = slotLook(s);
                const [x, y] = s.expected_xy;
                const r = s.expected_diameter / 2;
                const active = shown?.slot_id === s.slot_id;
                // labels sit outside the ring of stones, away from its middle; the centre stone has its label inside
                const [dx, dy] = [x - middle[0], y - middle[1]];
                const far = Math.hypot(dx, dy);
                const out = far < r ? 0 : (r * 1.1 + view.w * 0.026) / far;
                const quiet = s.status === "ok" && !s.uncertain;
                return (
                  <g key={s.slot_id} role="button" tabIndex={0} aria-label={`Slot ${s.slot_id}: ${look.words}`} aria-pressed={picked === s.slot_id}
                    className="cursor-pointer outline-none" onPointerEnter={() => setHover(s.slot_id)} onPointerLeave={() => setHover(null)}
                    onFocus={() => setHover(s.slot_id)} onBlur={() => setHover(null)} onClick={() => setPicked(s.slot_id)}
                    onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setPicked(s.slot_id); } }}>
                    <circle cx={x} cy={y} r={r * 1.1} fill="transparent" stroke={look.colour} strokeWidth={active ? 5 : quiet ? 2 : 4}
                      strokeDasharray={s.uncertain ? "7 4" : undefined} vectorEffect="non-scaling-stroke" />
                    {(layers.ids || active) && (
                      <text x={x + dx * out} y={y + dy * out} textAnchor="middle" dominantBaseline="central" fontSize={view.w * 0.022} fontWeight={700} fill={look.colour}
                        stroke="black" strokeWidth={view.w * 0.005} paintOrder="stroke" className="font-mono">
                        {quiet ? s.slot_id : `${s.slot_id} ${look.code}`}
                      </text>
                    )}
                  </g>
                );
              })}
            </svg>
            <div className="absolute right-2 bottom-2 flex gap-1">
              <Button size="icon" aria-label="Zoom in" onClick={() => zoom(0.7)}><Plus aria-hidden /></Button>
              <Button size="icon" aria-label="Zoom out" onClick={() => zoom(1.4)}><Minus aria-hidden /></Button>
              <Button size="icon" aria-label="Reset the view" onClick={() => setView(start)}><RotateCcw aria-hidden /></Button>
            </div>
          </div>
          {!matched && <p className="border-l-3 border-review pl-3">The design could not be matched to this photo, so the marks are only guesses. Trust your eyes here.</p>}
          {shown && design ? (
            <SlotCard slot={shown} design={design} aligned={images.aligned} />
          ) : (
            <p className="self-center p-4 text-center text-muted-foreground">Point at a stone to see what was measured. Click to keep it open.</p>
          )}
        </div>
      )}
    </Card>
  );
}

/** The piece and the design reference in the same frame, zoomed to the stones. */
function Compare({ aligned, design }: { aligned: string; design: Schemas["DesignDetail"] }) {
  const size = design.spec.canonical_size;
  const view = frame(designCircles(design.spec.slots), size);
  const picture = (href: string, alt: string) => <PhotoWindow href={href} alt={alt} view={view} size={[size, size]} />;
  return <BeforeAfter before={picture(aligned, "This piece")} after={picture(design.golden_url, "Design reference")} beforeLabel="This piece" afterLabel="Design reference" />;
}
