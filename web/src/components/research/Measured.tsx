import { CircleCheck, CircleDashed } from "lucide-react";
import { useState } from "react";
import { CartesianGrid, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from "recharts";
import { DataTable } from "@/components/DataTable";
import { EvidenceBars } from "@/components/EvidenceBars";
import { SelectField } from "@/components/Field";
import { Card, CardHeader } from "@/components/ui/card";
import { CONCEPTS } from "@/concepts";
import { label, percent } from "@/lib/utils";
import { From, NotYet, Say, type Results } from "./parts";

/* eslint-disable @typescript-eslint/no-explicit-any -- each results file has its own shape */
const two = (x: number | null) => (x == null ? "n/a" : x.toFixed(2));
const stage = (name: string) => CONCEPTS.find((c) => c.stage === name)!;

export function Measured({ results }: { results: Results }) {
  const f = results.files;
  const verify = stage("verify").evidence!(f, "HALO-01");
  const align = stage("register").evidence!(f, "HALO-01");
  const open = results.experiments.filter((e) => !e.measured).length;
  return (
    <div className="space-y-6">
      <Say>The system is strong on empty and shifted stones, and weak on rare defects.</Say>
      <p className="rounded-card bg-accent/10 px-5 py-3">
        These results come from <strong>validation images, made by computer</strong>. They are not real-world accuracy.
        {open > 0 && ` ${open} of ${results.experiments.length} final experiments are not yet measured; the list is at the end.`}
      </p>
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <Detector files={f} />
        <Card>
          <CardHeader title="Comparing the classifiers" />
          {verify ? <EvidenceBars evidence={verify} /> : <NotYet what="Classifier comparison" />}
        </Card>
      </div>
      <PerClass files={f} />
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title="Aligning the design" />
          {align ? <EvidenceBars evidence={align} /> : <NotYet what="Registration" />}
        </Card>
        <TradeOff files={f} />
      </div>
      <FinalTest experiments={results.experiments} />
    </div>
  );
}

function Detector({ files }: { files: Results["files"] }) {
  const models = (["yolo26n", "yolo11n"] as const).flatMap((m) => {
    const file = files[`train_detector_${m}_standard`];
    return file ? [{ m, file, v: (file.data as any).final_val_metrics }] : [];
  });
  return (
    <Card>
      <CardHeader title="Detecting stones and empty seats" />
      {models.length ? (
        <>
          <DataTable caption="Detector metrics on validation" strong={0} head={["Model", "Precision", "Recall", "mAP50", "mAP50-95"]}
            rows={models.map(({ m, v }) => [m === "yolo26n" ? "YOLO26n (used)" : "YOLO11n", ...["precision", "recall", "mAP50", "mAP50-95"].map((k) => two(v[`metrics/${k}(B)`]))])} />
          <p className="mt-4">High precision: what it reports is almost always right. The recall is low because it is averaged over four classes, and the two rare ones were not learned.</p>
          <From file={models.map((x) => x.file.file).join(", ")} source={models[0].file.data_source} />
        </>
      ) : <NotYet what="Detector" />}
    </Card>
  );
}

const MODELS = [["fusion", "Fusion (used)"], ["hist_gb", "Gradient boosting"], ["random_forest", "Random forest"], ["svm_rbf", "SVM (RBF)"], ["logreg", "Logistic regression"], ["cnn", "MobileNetV3 (CNN)"]] as const;

function PerClass({ files }: { files: Results["files"] }) {
  const [model, setModel] = useState("fusion");
  const file = files.train_stage2_standard;
  const d = file?.data as any;
  const rows: [string, any][] = Object.entries((d?.[model] ?? d?.classical[model])?.val.per_class ?? {});
  const never = rows.filter(([, v]) => v.recall === 0).map(([k]) => label(k).toLowerCase());
  return (
    <Card>
      <CardHeader title="Which stone problems are found">
        <SelectField label="Model" value={model} onChange={setModel} options={MODELS} className="w-60" />
      </CardHeader>
      {file && rows.length ? (
        <>
          <DataTable caption="Precision, recall and F1 for each class" head={["Class", "Precision", "Recall", "F1", "Stones"]}
            rows={rows.map(([k, v]) => [label(k), two(v.precision), two(v.recall), two(v.f1), v.support])} />
          {never.length > 0 && <p className="mt-4">This model never finds: <strong>{never.join(", ")}</strong>. There are few examples to learn from.</p>}
          <p className="mt-2 text-sm text-muted-foreground">Recall: of all stones with this problem, how many were found. Precision: of all alarms, how many were right.</p>
          <From file={file.file} source={file.data_source} />
        </>
      ) : <NotYet what="Scores per class" />}
    </Card>
  );
}

/** Every setting we tried is one point. Lower left is better; the chosen one is a square and not only blue. */
function TradeOff({ files }: { files: Results["files"] }) {
  const file = files.calibration_val;
  if (!file) return <Card><CardHeader title="Choosing how careful to be" /><NotYet what="Calibration" /></Card>;
  const d = file.data as any;
  const tick = { fill: "var(--muted-foreground)", fontSize: "0.8rem" };
  const point = (g: any) => ({ review: g.review_rate, escape: g.escape_rate });
  const top = Math.max(...d.grid.map((g: any) => Math.max(g.escape_rate, g.review_rate)));
  return (
    <Card>
      <CardHeader title="Choosing how careful to be" />
      <div className="h-72" role="img" aria-label={`${d.grid.length} settings compared. Chosen: ${percent(d.chosen.escape_rate)} of defective pieces passed, ${percent(d.chosen.review_rate)} of pieces sent to a person.`}>
        <ResponsiveContainer>
          <ScatterChart margin={{ left: 0, right: 12, top: 8, bottom: 20 }} accessibilityLayer={false}>
            <CartesianGrid stroke="var(--border)" />
            <XAxis type="number" dataKey="review" name="Sent to a person" domain={[0, Math.ceil(top * 10) / 10]} tickFormatter={percent} tick={tick} stroke="var(--control)"
              label={{ value: "Sent to a person", position: "insideBottom", offset: -12, ...tick }} />
            <YAxis type="number" dataKey="escape" name="Defective pieces passed" domain={[0, "auto"]} tickFormatter={percent} tick={tick} stroke="var(--control)"
              label={{ value: "Defective pieces passed", angle: -90, position: "insideLeft", offset: 12, style: { textAnchor: "middle" }, ...tick }} />
            <Tooltip formatter={(v) => percent(Number(v))} itemStyle={{ color: "var(--foreground)" }}
              contentStyle={{ background: "var(--card)", border: "1px solid var(--control)", borderRadius: 8 }} />
            <ReferenceLine y={d.escape_target} stroke="var(--reject)" strokeDasharray="6 4" label={{ value: `Target ${percent(d.escape_target)}`, position: "insideBottomRight", ...tick }} />
            <Scatter name="Setting" data={d.grid.map(point)} fill="var(--control)" isAnimationActive={false} />
            <Scatter name="Chosen" data={[point(d.chosen)]} isAnimationActive={false}
              shape={({ cx, cy }: any) => <rect x={cx - 8} y={cy - 8} width={16} height={16} fill="var(--accent)" stroke="var(--card)" strokeWidth={2} />} />
          </ScatterChart>
        </ResponsiveContainer>
      </div>
      <p className="mt-3">Each dot is one setting. Blue square: the one we use, with {percent(d.chosen.escape_rate)} of defective pieces passed and {percent(d.chosen.review_rate)} sent to a person.
        {d.chosen.escape_rate > d.escape_target && " No setting reaches the target yet."}</p>
      <From file={file.file} source={file.data_source} />
    </Card>
  );
}

function FinalTest({ experiments }: { experiments: Results["experiments"] }) {
  return (
    <Card>
      <CardHeader title="Final experiments on untouched test images" />
      <ul>
        {experiments.map((e) => (
          <li key={e.key} className="border-b py-3 last:border-0">
            {e.measured ? (
              <details>
                <summary className="flex cursor-pointer items-center gap-3"><CircleCheck aria-hidden className="size-5 text-pass" /> <strong>{e.key.slice(0, 2)}</strong> <span className="flex-1">{e.title}</span> Measured, open</summary>
                <div className="space-y-5 pt-4">
                  {e.tables!.map((t, i) => <DataTable key={i} caption={e.title} head={t.header} rows={t.rows} />)}
                  {e.figure_url && <img src={e.figure_url} alt={`Figure: ${e.title}`} loading="lazy" className="max-h-[32rem] rounded-lg bg-white p-2" />}
                  <From file={e.file} source={e.data_source!} />
                </div>
              </details>
            ) : (
              <p className="flex items-center gap-3"><CircleDashed aria-hidden className="size-5 text-muted-foreground" /> <strong>{e.key.slice(0, 2)}</strong> <span className="flex-1">{e.title}</span> <span className="text-muted-foreground">{e.status ? label(e.status) : "Not yet measured"}</span></p>
            )}
          </li>
        ))}
      </ul>
      <p className="mt-3 text-sm text-muted-foreground">Confusion matrices belong to E4 and E6. They appear here as soon as the result files are in the project.</p>
    </Card>
  );
}
