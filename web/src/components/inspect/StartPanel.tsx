import { useQuery } from "@tanstack/react-query";
import { Camera, ImageUp, X } from "lucide-react";
import { useEffect, useRef, useState, type DragEvent } from "react";
import { SourceBadge } from "@/components/badges";
import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { get, useDesigns, useSamples, type Schemas } from "@/lib/api";
import type { Job } from "@/lib/inspect";
import { cn } from "@/lib/utils";

/** Before an inspection: pick a sample case, or bring a photo. */
export function StartPanel({ onRun }: { onRun: (job: Job) => void }) {
  const samples = useSamples();
  const [photo, setPhoto] = useState<{ file: File; url: string } | null>(null);
  const choose = (file: File) => setPhoto({ file, url: URL.createObjectURL(file) });
  if (photo) return <ConfirmDesign {...photo} onRun={onRun} onCancel={() => { URL.revokeObjectURL(photo.url); setPhoto(null); }} />;
  return (
    <div className="grid items-start gap-6 projector:gap-4 xl:grid-cols-[minmax(0,1fr)_20rem]">
      {samples.isError ? <ErrorState error={samples.error} retry={() => samples.refetch()} /> : (
        <Card className="dark bg-background">
          <CardHeader title="Pick a sample piece"><SourceBadge sources={[...new Set(samples.data?.map((s) => s.data_source))]} /></CardHeader>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
            {samples.data?.map((s, i) => (
              <button key={s.id} type="button" onClick={() => onRun({ sampleId: s.id })}
                className="group flex flex-col overflow-hidden rounded-lg border bg-card text-left transition-colors duration-200 hover:border-accent">
                <span className="block aspect-4/3 w-full overflow-hidden">
                  {/* enlarged, because the stones are a small part of the photo */}
                  <img src={s.image_url} alt="" className="size-full scale-[2.6] object-cover transition-transform duration-300 group-hover:scale-[2.9]" />
                </span>
                <span className="flex flex-1 items-start justify-between gap-2 p-2.5 text-sm leading-snug font-medium">
                  {s.title}
                  {i < 9 && <kbd className="rounded border border-control px-1.5 font-mono text-xs text-muted-foreground">{i + 1}</kbd>}
                </span>
              </button>
            )) ?? Array.from({ length: 10 }, (_, i) => <Skeleton key={i} className="h-36" />)}
          </div>
          <p className="mt-4 text-sm text-muted-foreground">
            The title says what was built into each picture. The answer is always worked out live, and it can be wrong.
          </p>
        </Card>
      )}
      <OwnPhoto onPhoto={choose} />
    </div>
  );
}

function OwnPhoto({ onPhoto }: { onPhoto: (file: File) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [camera, setCamera] = useState(false);
  const drop = (e: DragEvent) => {
    e.preventDefault();
    setOver(false);
    if (e.dataTransfer.files[0]) onPhoto(e.dataTransfer.files[0]);
  };
  return (
    <Card>
      <CardHeader title="Use your own photo" />
      {camera ? <CameraBox onPhoto={onPhoto} onClose={() => setCamera(false)} /> : (
        <div className="space-y-3">
          <button type="button" onClick={() => input.current?.click()} onDrop={drop} onDragLeave={() => setOver(false)}
            onDragOver={(e) => { e.preventDefault(); setOver(true); }}
            className={cn("flex w-full flex-col items-center gap-2 rounded-lg border-2 border-dashed border-control px-4 py-8 text-center transition-colors hover:bg-muted", over && "border-accent bg-accent/10")}>
            <ImageUp aria-hidden className="size-8 text-accent" />
            <span className="font-medium">Drop a photo here</span>
            <span className="text-sm text-muted-foreground">or click to choose a file</span>
          </button>
          <input ref={input} type="file" accept="image/*" hidden aria-label="Photo file" onChange={(e) => e.target.files?.[0] && onPhoto(e.target.files[0])} />
          <Button className="w-full" onClick={() => setCamera(true)}><Camera aria-hidden /> Use the camera</Button>
        </div>
      )}
      <p className="mt-4 text-sm text-muted-foreground">
        The models learned from computer-made images. On a real photo, expect more pieces to be sent to a person.
      </p>
    </Card>
  );
}

function CameraBox({ onPhoto, onClose }: { onPhoto: (file: File) => void; onClose: () => void }) {
  const video = useRef<HTMLVideoElement>(null);
  const [problem, setProblem] = useState("");
  const [ready, setReady] = useState(false);
  useEffect(() => {
    let stream: MediaStream | undefined;
    let closed = false;
    navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment", width: { ideal: 1920 } } }).then((s) => {
      if (closed) return s.getTracks().forEach((t) => t.stop());
      stream = s;
      video.current!.srcObject = s;
    }).catch(() => setProblem("The camera could not be opened. Allow it in the browser, or choose a file instead."));
    return () => { closed = true; stream?.getTracks().forEach((t) => t.stop()); }; // switches the camera light off
  }, []);
  const take = () => {
    const v = video.current!;
    const canvas = document.createElement("canvas");
    [canvas.width, canvas.height] = [v.videoWidth, v.videoHeight];
    canvas.getContext("2d")!.drawImage(v, 0, 0);
    canvas.toBlob((blob) => blob && onPhoto(new File([blob], "camera.jpg", { type: "image/jpeg" })), "image/jpeg", 0.95);
  };
  return (
    <div className="space-y-3">
      {problem ? <p role="alert" className="text-sm">{problem}</p>
        : <video ref={video} autoPlay muted playsInline onLoadedMetadata={() => setReady(true)} className="w-full rounded-lg bg-black" />}
      <div className="flex gap-2">
        {!problem && <Button variant="primary" className="flex-1" disabled={!ready} onClick={take}><Camera aria-hidden /> Take photo</Button>}
        <Button className={cn(problem && "flex-1")} onClick={onClose}><X aria-hidden /> Close</Button>
      </div>
    </div>
  );
}

const SOURCES: Record<Schemas["SampleCase"]["data_source"], string> = {
  real: "Real photo", synthetic: "Computer-made image", "simulated-demo": "Simulated demo",
};

/** The silhouette sorts the designs, but a person chooses: checking against the wrong design would be useless. */
function ConfirmDesign({ file, url, onRun, onCancel }: { file: File; url: string; onRun: (job: Job) => void; onCancel: () => void }) {
  const designs = useDesigns().data;
  const [chosen, setChosen] = useState(""); // nothing is chosen in advance: two rings can have the same outline
  const [source, setSource] = useState<Schemas["SampleCase"]["data_source"]>("real");
  const suggestion = useQuery({
    queryKey: ["suggest", url],
    queryFn: async () => {
      const body = new FormData();
      body.set("file", file);
      const matches = await get<Schemas["DesignMatch"][]>("/api/designs/suggest", { method: "POST", body });
      return matches.map((m) => m.design_id);
    },
  });
  const ranked = suggestion.data;

  if (suggestion.isError) {
    return (
      <div className="space-y-4">
        <ErrorState error={suggestion.error} retry={() => suggestion.refetch()} />
        <Button onClick={onCancel}><X aria-hidden /> Choose another photo</Button>
      </div>
    );
  }
  const order = ranked && [...ranked, ...(designs?.map((d) => d.design_id).filter((d) => !ranked.includes(d)) ?? [])];
  return (
    <div className="grid items-start gap-6 lg:grid-cols-2">
      <Card className="dark bg-background p-3"><img src={url} alt="Your photo" className="mx-auto max-h-[60vh] rounded-lg" /></Card>
      <Card className="space-y-5">
        <CardHeader title="Which design is this?" />
        {!order ? <Skeleton className="h-48" /> : (
          <fieldset>
            <legend className="mb-3 text-muted-foreground">Likely designs come first, judged by outline only. Choose the one that matches your piece.</legend>
            <div className="grid max-h-80 grid-cols-2 gap-3 overflow-y-auto p-1 sm:grid-cols-3">
              {order.map((id) => {
                const d = designs?.find((x) => x.design_id === id);
                return (
                  <label key={id} className="cursor-pointer overflow-hidden rounded-lg border has-checked:border-accent has-checked:ring-2 has-checked:ring-accent has-focus-visible:outline-3 has-focus-visible:outline-accent">
                    <input type="radio" name="design" value={id} checked={chosen === id} onChange={() => setChosen(id)} className="sr-only" />
                    {d && <img src={d.golden_url} alt="" className="aspect-4/3 w-full object-cover" />}
                    <span className="block p-2 text-sm font-medium">{id}</span>
                  </label>
                );
              })}
            </div>
          </fieldset>
        )}
        <label className="block">
          <span className="mb-1 block font-medium">What kind of picture is it?</span>
          <select value={source} onChange={(e) => setSource(e.target.value as typeof source)} className="h-11 w-full rounded-lg border border-control bg-card px-3">
            {Object.entries(SOURCES).map(([value, name]) => <option key={value} value={value}>{name}</option>)}
          </select>
        </label>
        <div className="flex flex-wrap gap-3">
          <Button variant="primary" disabled={!chosen} onClick={() => onRun({ file, designId: chosen, source })}>Inspect this photo</Button>
          <Button onClick={onCancel}>Choose another photo</Button>
        </div>
      </Card>
    </div>
  );
}
