import { useState } from "react";
import { EvidenceBars } from "@/components/EvidenceBars";
import { Card, CardHeader } from "@/components/ui/card";
import { CONCEPTS } from "@/concepts";
import { cn, label } from "@/lib/utils";
import { Say, type Results } from "./parts";

// what the measured features mean, for the importance chart
const FEATURES: Record<string, string> = {
  delta_e: "Colour difference", offset_norm_tol: "Offset against tolerance", a_mean: "Green to red tone",
  dark_fraction: "Dark share", diam_ratio: "Size against design", det_conf: "Detector confidence",
};
type Importance = { feature: string; importance_mean: number };

/** The pipeline as a row of steps. The chosen step explains its algorithm and shows what it was compared with. */
export function Models({ results }: { results: Results }) {
  const [open, setOpen] = useState(2); // the detector, the first trained model
  const c = CONCEPTS[open];
  const evidence = c.evidence?.(results.files, "HALO-01");
  const stage2 = results.files.train_stage2_standard;
  const top = ((stage2?.data as any)?.permutation_importance as Importance[] | undefined)?.slice(0, 6) ?? []; // eslint-disable-line @typescript-eslint/no-explicit-any
  return (
    <div className="space-y-6">
      <Say>One model cannot do this job. Seven small steps can, and we can explain each one.</Say>
      <div className="dark rounded-card bg-background p-3">
        <div className="overflow-x-auto">
          <ol className="grid min-w-3xl grid-cols-7 gap-1">
            {CONCEPTS.map(({ stage, step, icon: Icon }, i) => (
              <li key={stage}>
                <button type="button" aria-pressed={i === open} onClick={() => setOpen(i)}
                  className={cn("flex w-full flex-col gap-2 rounded-lg border border-transparent p-3 text-left transition-colors duration-200 hover:bg-muted", i === open && "border-accent bg-accent/15")}>
                  <Icon aria-hidden className="size-6 text-accent" />
                  <span className="font-medium projector:text-[0.9rem]">{i + 1}. {step}</span>
                </button>
              </li>
            ))}
          </ol>
        </div>
      </div>
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <div className="space-y-4">
          <h2 className="text-4xl leading-tight">{c.idea}</h2>
          <p className="text-xl">{c.line}</p>
          <h3>How it works</h3>
          <p className="-mt-3 text-muted-foreground">{c.how}</p>
          <h3>Why we chose it</h3>
          <p className="-mt-3 text-muted-foreground">{c.why}</p>
        </div>
        <Card>{evidence ? <EvidenceBars evidence={evidence} /> : <p>This step corrects the picture and has no score of its own. The Cleaning tab shows it before and after.</p>}</Card>
      </div>
      {stage2 && top.length > 0 && (
        <Card>
          <CardHeader title="What the classifier looks at" />
          <EvidenceBars evidence={{
            title: "Loss of macro-F1 when one feature is shuffled", file: stage2,
            rows: top.map((f) => ({ name: FEATURES[f.feature] ?? label(f.feature), text: f.importance_mean.toFixed(2), share: f.importance_mean / top[0].importance_mean, used: true })),
            note: "Permutation importance: shuffle one feature and see how much worse the best classical model gets.",
          }} />
        </Card>
      )}
    </div>
  );
}
