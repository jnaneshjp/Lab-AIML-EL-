import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ImageUp, Trash2 } from "lucide-react";
import { useRef, useState } from "react";
import { Link, useNavigate } from "react-router";
import { SourceBadge } from "@/components/badges";
import { DesignMap } from "@/components/DesignMap";
import { Field, SelectField, SOURCES, type Source } from "@/components/Field";
import { PageHeader } from "@/components/PageHeader";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { get, useDesigns, type Schemas } from "@/lib/api";
import { label } from "@/lib/utils";

type Slot = Schemas["SlotDraft"];
type Role = Slot["role"];
const TOLERANCE: Record<Role, number> = { centre: 0.15, side: 0.2, accent: 0.25 }; // the same defaults as designs/golden.py
const COLOUR: Record<Role, string> = { centre: "var(--slot-missing)", side: "var(--slot-misaligned)", accent: "var(--slot-ok)" };

/** Three steps: photo of a good piece, check the stones the computer found, name it and save. */
export function NewDesign() {
  const [photo, setPhoto] = useState<{ file: File; source: Source } | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const propose = useMutation({
    mutationFn: ({ file }: { file: File; source: Source }) => {
      const body = new FormData();
      body.set("file", file);
      return get<Schemas["DesignProposal"]>("/api/designs/propose", { method: "POST", body });
    },
  });
  const choose = (file: File, source: Source) => { setPhoto({ file, source }); propose.mutate({ file, source }); };
  const trySample = async () => choose(new File([await (await fetch("/api/samples/pass.png")).blob()], "pass.png"), "synthetic");
  return (
    <div className="space-y-6 projector:space-y-4">
      <PageHeader title="Add a design" about="One photo of a perfect piece is enough. The computer finds the stones, and you check them.">
        <Button asChild><Link to="/designs"><ArrowLeft aria-hidden /> Library</Link></Button>
      </PageHeader>
      {propose.data && photo ? <Editor key={propose.data.image_url} proposal={propose.data} photo={photo} onBack={() => propose.reset()} />
        : propose.isPending ? <Card role="status" className="space-y-4"><p>Looking for the stones</p><Skeleton className="h-80" /></Card> : (
          <Card className="space-y-5">
            <CardHeader title="Step 1: photo of a perfect piece" />
            <p className="max-w-prose">Photograph it straight from above, on a plain background. It becomes the reference for every later piece, so it must not have a defect.</p>
            {propose.isError && <p role="alert" className="text-reject">{propose.error.message}</p>}
            <div className="flex flex-wrap gap-3">
              <Button variant="primary" onClick={() => input.current?.click()}><ImageUp aria-hidden /> Choose a photo</Button>
              <Button onClick={trySample}>Try it with a sample ring</Button>
            </div>
            <input ref={input} hidden type="file" accept="image/*" aria-label="Photo of a perfect piece" onChange={(e) => e.target.files?.[0] && choose(e.target.files[0], "real")} />
          </Card>
        )}
    </div>
  );
}

function Editor({ proposal, photo, onBack }: { proposal: Schemas["DesignProposal"]; photo: { file: File; source: Source }; onBack: () => void }) {
  const taken = useDesigns().data?.map((d) => d.design_id) ?? [];
  const free = Array.from({ length: 99 }, (_, i) => `NEW-${String(i + 1).padStart(2, "0")}`).find((x) => !taken.includes(x))!;
  const [slots, setSlots] = useState<Slot[]>(proposal.slots);
  const [picked, setPicked] = useState<string | null>(null);
  const [typedId, setId] = useState<string | null>(null);
  const id = typedId ?? free;
  const [name, setName] = useState("");
  const [source, setSource] = useState<Source>(photo.source);
  const client = useQueryClient();
  const navigate = useNavigate();
  const save = useMutation({
    mutationFn: () => {
      const body = new FormData();
      body.set("file", photo.file);
      body.set("design", JSON.stringify({ design_id: id, name, data_source: source, slots }));
      return get<Schemas["DesignDetail"]>("/api/designs", { method: "POST", body });
    },
    onSuccess: (d) => { client.invalidateQueries({ queryKey: ["designs"] }); navigate(`/designs?id=${d.spec.design_id}`); },
  });
  const change = (slot: string, part: Partial<Slot>) => setSlots((all) => all.map((s) => (s.slot_id === slot ? { ...s, ...part } : s)));
  const add = (x: number, y: number) => {
    const sizes = slots.map((s) => s.diameter).sort((a, b) => a - b);
    const next = Math.max(0, ...slots.map((s) => Number(s.slot_id.replace(/\D/g, "")) || 0)) + 1;
    const slot: Slot = { slot_id: `S${String(next).padStart(2, "0")}`, role: "accent", shape: "round", x: Math.round(x), y: Math.round(y), diameter: sizes[Math.floor(sizes.length / 2)] ?? 40,
      colour: "#F2F4F8", colour_name: "white", tol_offset: TOLERANCE.accent, tol_size: 0.15 };
    setSlots((all) => [...all, slot]);
    setPicked(slot.slot_id);
  };
  return (
    <div className="grid items-start gap-6 projector:gap-4 lg:grid-cols-2">
      <Card className="dark bg-background lg:sticky lg:top-20">
        <CardHeader title={`${slots.length} stones`}><SourceBadge sources={[source]} /></CardHeader>
        <DesignMap whole image={proposal.image_url} size={proposal.canonical_size} slots={slots} alt={`The piece with ${slots.length} marked stones`} onPoint={add} onSlot={setPicked}
          mark={(s) => ({ stroke: COLOUR[(s as Slot).role], strong: s.slot_id === picked, label: s.slot_id })} />
        <p className="mt-3 text-sm text-muted-foreground">Click on the photo to add a stone that was missed. Click on a circle to select it.</p>
      </Card>
      <div className="space-y-6 projector:space-y-4">
        <Card>
          <CardHeader title="Step 2: check the stones" />
          {!slots.length && <p>No stones were found. Add them by clicking on the photo, or choose a sharper one.</p>}
          <div className="relative max-h-96 overflow-auto">
            <table className="w-full text-left">
              <thead className="text-sm text-muted-foreground"><tr>{["Slot", "Role", "Diameter", "May be off by"].map((h) => <th key={h} scope="col" className="pr-3 pb-2 font-medium">{h}</th>)}<th><span className="sr-only">Remove</span></th></tr></thead>
              <tbody>
                {slots.map((s) => (
                  <tr key={s.slot_id} onFocus={() => setPicked(s.slot_id)} className={s.slot_id === picked ? "bg-muted" : ""}>
                    <th scope="row" className="py-1 pr-3 pl-1 font-mono font-medium">{s.slot_id}</th>
                    <td className="pr-3"><select aria-label={`Role of ${s.slot_id}`} className="field" value={s.role} onChange={(e) => { const role = e.target.value as Role; change(s.slot_id, { role, tol_offset: TOLERANCE[role] }); }}>{Object.keys(TOLERANCE).map((r) => <option key={r} value={r}>{label(r)}</option>)}</select></td>
                    <td className="pr-3"><input aria-label={`Diameter of ${s.slot_id}`} type="number" min={4} max={proposal.canonical_size} className="field" value={Math.round(s.diameter)} onChange={(e) => change(s.slot_id, { diameter: Number(e.target.value) })} /></td>
                    <td className="pr-3"><input aria-label={`Allowed offset of ${s.slot_id} in percent`} type="number" min={1} max={100} className="field" value={Math.round(s.tol_offset * 100)} onChange={(e) => change(s.slot_id, { tol_offset: Number(e.target.value) / 100 })} /></td>
                    <td><Button size="icon" variant="quiet" aria-label={`Remove ${s.slot_id}`} onClick={() => setSlots((all) => all.filter((x) => x !== s))}><Trash2 aria-hidden /></Button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-3 text-sm text-muted-foreground">Diameters are in pixels of the photo. The allowed offset is a percentage of the diameter.</p>
        </Card>
        <Card className="space-y-4">
          <CardHeader title="Step 3: name it and save" />
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Design id" hint="Letters, digits, - and _"><input className="field" value={id} maxLength={24} onChange={(e) => setId(e.target.value.toUpperCase())} /></Field>
            <Field label="Name"><input className="field" value={name} maxLength={60} placeholder="For example: Rose ring" onChange={(e) => setName(e.target.value)} /></Field>
            <SelectField label="Where the photo comes from" value={source} onChange={(v) => setSource(v as Source)} options={SOURCES} />
          </div>
          <p className="text-sm text-muted-foreground">The models were not trained on this design. Expect more pieces to be sent to a person until it has been tested.</p>
          {save.isError && <p role="alert" className="text-reject">{save.error.message}</p>}
          <div className="flex flex-wrap gap-3">
            <Button variant="primary" disabled={!slots.length || !name.trim() || save.isPending} onClick={() => save.mutate()}>Save the design</Button>
            <Button onClick={onBack}>Use another photo</Button>
          </div>
        </Card>
      </div>
    </div>
  );
}
