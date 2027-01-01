import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight, CircleCheck, CircleDot, CirclePlus, ImageUp } from "lucide-react";
import { useRef } from "react";
import { Link, useParams } from "react-router";
import { DecisionBadge, SourceBadge } from "@/components/badges";
import { PhotoWindow, resultView } from "@/components/inspect/PhotoWindow";
import { PageHeader } from "@/components/PageHeader";
import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { get, useInspection, useSamples, type Schemas } from "@/lib/api";
import { slotLook, STATUS } from "@/lib/explain";
import type { Inspection } from "@/lib/inspect";
import { label } from "@/lib/utils";

type Comparison = Schemas["Comparison"];

/** Inspect a repaired piece once more and compare it with the first time. */
export function Reinspect() {
  const { id } = useParams();
  const before = useInspection(id);
  const samples = useSamples().data?.filter((s) => s.design_id === before.data?.result.design_id);
  const client = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const again = useMutation({
    mutationFn: (photo: { file: File } | { sample: string }) => {
      const body = new FormData();
      if ("file" in photo) body.set("file", photo.file);
      else body.set("sample_id", photo.sample);
      return get<Schemas["Reinspection"]>(`/api/inspections/${id}/reinspect`, { method: "POST", body });
    },
    onSuccess: () => { for (const key of ["inspections", "analytics", "review"]) client.invalidateQueries({ queryKey: [key] }); },
  });
  const back = <Button asChild><Link to="/history"><ArrowLeft aria-hidden /> History</Link></Button>;
  if (before.isError) return <div className="space-y-4"><ErrorState error={before.error} retry={() => before.refetch()} />{back}</div>;
  if (!before.data) return <Skeleton className="h-96" />;
  const piece = before.data.result.piece_id ?? before.data.result.inspection_id!;

  return (
    <div className="space-y-6 projector:space-y-4">
      <PageHeader title="Before and after rework" about={`${piece}, design ${before.data.result.design_id}`}>{back}</PageHeader>
      {again.data && <Changes comparison={again.data.comparison} before={before.data.result} after={again.data.after.result} />}
      <div className="grid items-start gap-6 projector:gap-4 lg:grid-cols-2">
        <Side title="Before" inspection={before.data} />
        {again.data ? <Side title="After" inspection={again.data.after} /> : again.isPending ? (
          <Card className="dark bg-background"><CardHeader title="After" /><Skeleton className="aspect-4/3" /><p role="status" className="mt-4">Inspecting the repaired piece</p></Card>
        ) : (
          <Card className="space-y-4">
            <CardHeader title="Photo after the repair" />
            <p>Take a new photo of the same piece. It is checked against the same design.</p>
            <Button variant="primary" onClick={() => input.current?.click()}><ImageUp aria-hidden /> Choose a photo</Button>
            <input ref={input} hidden type="file" accept="image/*" aria-label="Photo after the repair" onChange={(e) => e.target.files?.[0] && again.mutate({ file: e.target.files[0] })} />
            {!!samples?.length && (
              <div>
                <h3 className="mb-2">Or use a sample of this design</h3>
                <div className="grid grid-cols-3 gap-2">
                  {samples.slice(0, 6).map((s) => (
                    <button key={s.id} type="button" onClick={() => again.mutate({ sample: s.id })} className="overflow-hidden rounded-xl bg-background text-left text-sm hover:bg-muted">
                      <span className="block aspect-4/3 overflow-hidden"><img src={s.image_url} alt="" className="size-full scale-[2.4] object-cover" /></span>
                      <span className="block p-2 leading-snug">{s.title}</span>
                    </button>
                  ))}
                </div>
              </div>
            )}
            {again.isError && <p role="alert" className="text-reject">{again.error.message}</p>}
          </Card>
        )}
      </div>
      {again.data && <Button onClick={() => again.reset()}>Try another photo</Button>}
    </div>
  );
}

function Side({ title, inspection: { result: r, images } }: { title: string; inspection: Inspection }) {
  return (
    <Card className="dark bg-background">
      <CardHeader title={title}><SourceBadge sources={[r.data_source]} /></CardHeader>
      {images.photo && (
        <PhotoWindow href={images.photo} alt={`${title}: the piece, with every slot that was not in order marked`} view={resultView(r)} size={r.image_size ?? [640, 640]}>
          {r.slots!.map((s) => {
            const look = slotLook(s), quiet = s.status === "ok" && !s.uncertain, [x, y] = s.expected_xy, radius = s.expected_diameter * 0.55;
            return (
              <g key={s.slot_id}>
                <circle cx={x} cy={y} r={radius} fill="none" stroke={look.colour} strokeWidth={quiet ? 2 : 5} strokeDasharray={s.uncertain ? "7 4" : undefined} vectorEffect="non-scaling-stroke" />
                {!quiet && <text x={x} y={y} textAnchor="middle" dominantBaseline="central" fontSize={resultView(r).w * 0.03} fontWeight={700} fill="white" stroke="black" strokeWidth={resultView(r).w * 0.006} paintOrder="stroke" className="font-mono">{s.slot_id}</text>}
              </g>
            );
          })}
        </PhotoWindow>
      )}
      <p className="mt-4 flex flex-wrap items-center gap-3"><DecisionBadge decision={r.decision} /> quality {Math.round(r.quality_score)}, {r.found_count} of {r.expected_count} stones
        <Link to={`/inspect?id=${r.inspection_id}`} className="ml-auto inline-flex items-center gap-1 underline underline-offset-4">Full result <ArrowRight aria-hidden className="size-4" /></Link></p>
    </Card>
  );
}

const GROUPS = [
  ["resolved", "Resolved", CircleCheck, "text-pass"], ["remaining", "Still there", CircleDot, "text-reject"], ["new", "New", CirclePlus, "text-reject"],
] as const;

type Result = Inspection["result"];
const doubts = (r: Result) => r.slots!.filter((s) => s.uncertain).map((s) => s.slot_id);

function Changes({ comparison: c, before, after }: { comparison: Comparison; before: Result; after: Result }) {
  // The three groups only count findings the system is sure of. A doubt that is gone is said in words below them.
  const still = doubts(after), cleared = doubts(before).filter((s) => !still.includes(s) && !(s in c.after));
  // "H05" → "H05 missing stone"; a finding on the metal is called "scratch@Z_FRONT" by the server
  const words = (key: string, group: "resolved" | "remaining" | "new") => {
    const state = (group === "resolved" ? c.before : c.after)[key];
    return key.includes("@") ? label(state) : `${key} ${(STATUS[state as keyof typeof STATUS]?.words ?? label(state)).toLowerCase()}`;
  };
  return (
    <Card role="status" className="grid gap-5 sm:grid-cols-3">
      {GROUPS.map(([key, title, Icon, colour]) => (
        <div key={key}>
          <h2 className="mb-2 flex items-center gap-2 text-lg"><Icon aria-hidden className={`size-5 ${colour}`} /> {title}: {c[key].length}</h2>
          <ul className="flex flex-wrap gap-2">
            {c[key].map((k) => <li key={k} className="rounded-full border border-control px-3 py-1 text-sm">{words(k, key)}</li>)}
          </ul>
        </div>
      ))}
      <p className="sm:col-span-3">
        {!GROUPS.some(([key]) => c[key].length) && "No certain finding in either photo. "}
        {cleared.length > 0 && `In doubt before, in order now: ${cleared.join(", ")}. `}
        {still.length > 0 && `Still in doubt: ${still.join(", ")}. `}
        {before.decision === after.decision ? `The decision is ${after.decision} both times.` : `The decision changed from ${before.decision} to ${after.decision}.`}
      </p>
    </Card>
  );
}
