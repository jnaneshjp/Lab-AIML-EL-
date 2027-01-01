import { BeforeAfter } from "@/components/inspect/BeforeAfter";
import { frame, photoCircles, PhotoWindow } from "@/components/inspect/PhotoWindow";
import { DataTable } from "@/components/DataTable";
import { EvidenceBars } from "@/components/EvidenceBars";
import { Card, CardHeader } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { CONCEPTS } from "@/concepts";
import { useLiveSample } from "@/lib/inspect";
import { From, NotYet, Say, type Results } from "./parts";

// what each check asks, in plain words; the key is its number in the cleaning code
const CHECKS: Record<string, [name: string, question: string]> = {
  1: ["Broken files", "Can every image be opened?"],
  2: ["Duplicates", "Is the same picture there twice?"],
  3: ["Photo quality", "Is it blurred, too dark, too bright or full of glare?"],
  4: ["Labels", "Does every image have a valid label file?"],
  5: ["Design match", "Do the labels agree with the design's stone list?"],
  6: ["Metadata", "Are design, piece and lighting recorded?"],
  7: ["Leakage", "Is a piece used for training and for testing?"],
  8: ["Class balance", "How rare is each class?"],
};
const SPLITS: Record<string, string> = {
  train: "Training", val: "Validation", test: "Test", test_corrupt: "Test, bad photos",
  test_unseen_design: "Test, new designs", test_unseen_lighting: "Test, new lighting",
};
type Step = { check: string; flagged: number; dropped: number };

export function Cleaning({ results }: { results: Results }) {
  const file = results.files.cleaning_standard;
  const test = results.cleaning_test;
  if (!file) return <NotYet what="Data cleaning" />;
  const d = file.data as any; // eslint-disable-line @typescript-eslint/no-explicit-any
  const split: [string, number][] = Object.keys(SPLITS).flatMap((k) => (k in d.balance.images_per_split ? [[k, d.balance.images_per_split[k]]] : []));
  return (
    <div className="space-y-6">
      <Say>We checked all {d.n_before} images in eight ways before any model saw them.</Say>
      <div className="grid items-start gap-6 lg:grid-cols-[7fr_5fr]">
        <Card>
          <CardHeader title="Eight cleaning checks" />
          <DataTable caption="The eight cleaning checks with their counts" head={["Check", "Flagged", "Removed"]}
            rows={d.steps.map((s: Step) => {
              const [name, question] = CHECKS[s.check[0]] ?? [s.check, ""];
              return [<span key="n"><span className="font-medium">{name}</span><br /><span className="text-sm text-muted-foreground">{question}</span></span>, s.check[0] === "2" ? `${s.flagged} pairs` : s.flagged, s.dropped];
            })} />
          <From file={file.file} source={file.data_source} />
        </Card>
        <div className="space-y-6">
          <Card>
            <h2 className="text-xl">{d.n_before === d.n_after ? "Why was nothing removed?" : `${d.n_before - d.n_after} images were removed`}</h2>
            <p className="mt-2">Our own generator makes the images, so the files are in order. The checks matter for real photos.</p>
            {test && (
              <>
                <p className="mt-3">To prove that they work, we damaged a copy of the data on purpose. The checks caught <strong>{test.caught} of {test.injected}</strong> faults and wrongly removed {test.false_drops} good images.</p>
                <From file={test.file} source="synthetic" />
              </>
            )}
          </Card>
          <Card>
            <h2 className="text-xl">Similar is not the same</h2>
            <p className="mt-2">Near-duplicates are flagged and kept. Two photos of one design look alike, even when they show two different pieces.</p>
          </Card>
        </div>
      </div>
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <Preprocessing />
        <Card>
          <CardHeader title="Split by piece, not by photo" />
          <p className="mb-4">All photos of one piece stay on the same side, so the model is never tested on a ring it has already seen.</p>
          <EvidenceBars evidence={{
            title: "Images in each part", file, note: "Two designs and one lighting are kept away from training completely.",
            rows: split.map(([k, count]) => ({ name: SPLITS[k] ?? k, text: String(count), share: count / d.n_after, used: k === "train" })),
          }} />
        </Card>
      </div>
    </div>
  );
}

/** Before and after on a live sample, so the pictures always come from the code that runs in the app. */
function Preprocessing() {
  const run = useLiveSample();
  const c = CONCEPTS.find((x) => x.stage === "preprocess")!;
  const i = run.data;
  const after = i?.stages!.find((s) => s.name === "preprocess")?.image_url;
  const size: [number, number] = i?.result.image_size ?? [640, 640];
  const show = (href: string, alt: string) => <PhotoWindow href={href} alt={alt} size={size} view={frame(photoCircles(i!.result.slots!), size[0])} />;
  return (
    <Card>
      <CardHeader title="Preprocessing, before and after" />
      {i?.images.photo && after ? (
        <div className="dark"><BeforeAfter before={show(i.images.photo, "Photo")} after={show(after, "Corrected")} beforeLabel="Photo" afterLabel="Corrected" /></div>
      ) : run.isError ? <p>{run.error.message}</p> : <Skeleton className="aspect-4/3" />}
      <p className="mt-4">{c.how}</p>
      <p className="mt-2 text-muted-foreground">{c.why}</p>
      <From file="live run on a sample" source="synthetic" />
    </Card>
  );
}
