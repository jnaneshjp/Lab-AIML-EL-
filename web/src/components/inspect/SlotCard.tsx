import type { Schemas } from "@/lib/api";
import { slotLook } from "@/lib/explain";
import { label } from "@/lib/utils";

type Props = { slot: Schemas["SlotVerdict"]; design: Schemas["DesignDetail"]; aligned?: string | null };

/** Everything measured at one slot, next to the same place in the design. */
export function SlotCard({ slot, design, aligned }: Props) {
  const spec = design.spec.slots.find((s) => s.slot_id === slot.slot_id);
  const look = slotLook(slot);
  const probabilities = Object.entries(slot.stage2_probs ?? {}).sort((a, b) => b[1] - a[1]).slice(0, 3);
  const size = design.spec.canonical_size;
  return (
    <div className="@container p-1 text-sm" aria-live="polite">
    <div className="grid gap-x-6 gap-y-4 @md:grid-cols-[12rem_minmax(0,1fr)]">
      <div className="space-y-2">
        <div>
        <p className="font-mono text-lg font-semibold">{slot.slot_id} <span className="font-sans text-sm font-normal text-muted-foreground">{label(slot.role)} stone</span></p>
        <p className="font-semibold" style={{ color: look.colour }}>{look.words}</p>
        </div>
        {spec && (
          <div className="grid grid-cols-2 gap-2">
            {[[aligned, "This piece"], [design.golden_url, "Design"]].map(([url, name]) => url && (
              <figure key={name}>
                {/* both pictures are in the design frame, so the same window shows the same seat */}
                <svg viewBox={`${spec.x - spec.diameter} ${spec.y - spec.diameter} ${spec.diameter * 2} ${spec.diameter * 2}`}
                  role="img" aria-label={`${slot.slot_id}, ${name}`} className="aspect-square w-full rounded-md border bg-black">
                  <image href={url} width={size} height={size} />
                </svg>
                <figcaption className="mt-1 text-center text-muted-foreground">{name}</figcaption>
              </figure>
            ))}
          </div>
        )}
      </div>
      <div className="space-y-4">
      <dl className="grid content-start grid-cols-[1fr_auto] gap-x-3 gap-y-1 [&_dd]:text-right [&_dd]:font-mono [&_dt]:text-muted-foreground">
        <dt>Offset</dt>
        <dd>{slot.offset_norm == null ? "No stone" : `${slot.offset_norm.toFixed(2)} (limit ${spec?.tol_offset.toFixed(2) ?? "?"})`}</dd>
        <dt>Size</dt>
        <dd>{slot.diam_ratio == null ? "No stone" : `${Math.round(slot.diam_ratio * 100)}%`}</dd>
        <dt>Colour difference ΔE</dt>
        <dd>{slot.delta_e?.toFixed(1) ?? "Not measured"}</dd>
      </dl>
      {probabilities.length > 0 && (
        <div>
          <p className="mb-1 text-muted-foreground">Classifier probability</p>
          {probabilities.map(([name, p]) => (
            <div key={name} className="grid grid-cols-[6rem_1fr_2.5rem] items-center gap-2">
              <span>{label(name)}</span>
              <span className="h-2 rounded-sm bg-muted"><span className="block h-full rounded-sm bg-accent" style={{ width: `${p * 100}%` }} /></span>
              <span className="text-right font-mono">{p.toFixed(2)}</span>
            </div>
          ))}
        </div>
      )}
      {(slot.reasons?.length ?? 0) > 0 && (
        <ul className="space-y-1 border-t pt-2 text-muted-foreground">
          {slot.reasons!.map((r) => <li key={r}>{r}</li>)}
        </ul>
      )}
      </div>
    </div>
    </div>
  );
}
