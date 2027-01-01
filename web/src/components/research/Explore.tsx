import { X } from "lucide-react";
import { Dialog } from "radix-ui";
import { DataTable } from "@/components/DataTable";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { label } from "@/lib/utils";
import { From, NotYet, Say, type Eda } from "./parts";

type Figure = Eda["figures"][number];
const title = (f: Figure) => label(f.key.replace(/^eda_\d+_/, ""));

// the finding in everyday words, by figure number; the exact text from the analysis stands below it
const PLAIN: Record<string, string> = {
  3: "Surface damage has no labels, so we learn from good pieces only.",
  4: "Rejects are rare, so we report every class on its own.",
  7: "Lamps change the colour, so we correct it first.",
  8: "Glare hides stones, so it counts as doubt.",
  11: "Many stones are tiny, so we measure them by size.",
  16: "An empty seat can look like a dark stone, so it gets its own class.",
  17: "Some good stones look shifted, so close cases count as doubt.",
  20: "Round designs look the same when turned, so we check the outline.",
  23: "Almost all stones are fine, so we do not trust accuracy alone.",
};

/** Exploratory data analysis: first what we saw and what we did about it, then the tests and every figure. */
export function Explore({ eda }: { eda: Eda | null }) {
  if (!eda) return <NotYet what="Exploratory data analysis" />;
  const from = <From file={eda.file} source={eda.data_source} />;
  const sections = [...new Set(eda.figures.map((f) => f.section))];
  // a finding names its figure as "(Fig. 11)"; the picture is then shown beside it
  const number = (text: string) => text.match(/Fig\. (\d+)/)?.[1] ?? "";
  const figure = (text: string) => eda.figures.find((f) => f.key.startsWith(`eda_${number(text).padStart(2, "0")}_`));
  return (
    <div className="space-y-6">
      <Say>We looked at the data first, and each finding changed something we built.</Say>
      <Card>
        <CardHeader title="What we saw, and what we changed" />
        <ul className="grid gap-x-8 gap-y-5 lg:grid-cols-2">
          {eda.decisions.map((d) => {
            const f = figure(d.insight);
            return (
              <li key={d.insight} className="flex items-start gap-4">
                {f && <FigureButton figure={f} className="w-32 shrink-0" />}
                <div className="min-w-0">
                  <p className="font-semibold">{PLAIN[number(d.insight)]}</p>
                  <p className="mt-1 text-sm text-muted-foreground">{d.insight.replace(/ \(Fig\. \d+\)/, "")}. {label(d.decision)}.</p>
                </div>
              </li>
            );
          })}
        </ul>
        {from}
      </Card>
      <Card>
        <CardHeader title="Statistical tests" />
        <DataTable text caption="Statistical tests" head={["Question", "Test", "p-value", "Answer"]}
          rows={eda.tests.map((t) => [t.question, t.test, <span key="p" className="font-mono whitespace-nowrap">{t.p_value < 0.001 ? "< 0.001" : t.p_value.toFixed(3)}</span>, label(t.conclusion)])} />
        <p className="mt-3 text-sm text-muted-foreground">A p-value below 0.05 means the difference is unlikely to be chance.</p>
        {from}
      </Card>
      {sections.map((s) => (
        <section key={s}>
          <h2 className="mb-3 text-2xl">{label(s)}</h2>
          <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {eda.figures.filter((f) => f.section === s).map((f) => (
              <li key={f.key} className="rounded-card bg-card p-4">
                <FigureButton figure={f} />
                <h3 className="mt-3">{title(f)}</h3>
                <p className="mt-1 line-clamp-3 text-sm text-muted-foreground">{f.insight}</p>
              </li>
            ))}
          </ul>
        </section>
      ))}
      {from}
    </div>
  );
}

/** A small figure that opens in full size with its finding. */
function FigureButton({ figure: f, className }: { figure: Figure; className?: string }) {
  return (
    <Dialog.Root>
      <Dialog.Trigger aria-label={`Open the figure: ${title(f)}`} title={f.image_url.split("/").pop()} className={className}>
        <img src={f.image_url} alt="" loading="lazy" className="aspect-2/1 w-full rounded-lg bg-white object-contain p-1" />
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/60" />
        <Dialog.Content className="fixed top-1/2 left-1/2 z-50 flex max-h-[94vh] w-[min(70rem,94vw)] -translate-1/2 flex-col gap-3 overflow-y-auto rounded-card bg-background p-5">
          <div className="flex items-center justify-between gap-3">
            <Dialog.Title className="text-2xl">{title(f)}</Dialog.Title>
            <Dialog.Close asChild><Button size="icon" variant="quiet" aria-label="Close"><X aria-hidden /></Button></Dialog.Close>
          </div>
          <img src={f.image_url} alt={f.insight} className="min-h-0 flex-1 rounded-lg bg-white object-contain" />
          <Dialog.Description className="text-lg projector:text-base">{f.insight}</Dialog.Description>
          <From file={`reports/figures/${f.image_url.split("/").pop()}`} source="synthetic" />
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
