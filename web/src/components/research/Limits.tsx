import { Card } from "@/components/ui/card";
import { Say, type Results } from "./parts";

/** The texts are kept in docs/LIMITATIONS.md, so the report and this screen always say the same. */
export function Limits({ results }: { results: Results }) {
  return (
    <div className="space-y-6">
      <Say>We know what this system cannot do yet, and what we would do next.</Say>
      <ol className="grid gap-4 lg:grid-cols-2">
        {results.limitations.map((l) => (
          <li key={l.title} className="flex">
            <Card className="flex flex-1 flex-col gap-3">
              <h2 className="text-2xl">{l.title}</h2>
              <p>{l.text}</p>
              <p className="mt-auto border-t pt-3"><strong className="text-accent">Next step.</strong> {l.next_step.charAt(0).toUpperCase() + l.next_step.slice(1)}</p>
            </Card>
          </li>
        ))}
      </ol>
      <p className="font-mono text-xs text-muted-foreground">docs/LIMITATIONS.md</p>
    </div>
  );
}
