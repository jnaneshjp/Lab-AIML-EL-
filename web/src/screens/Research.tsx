import { Tabs } from "radix-ui";
import { useSearchParams } from "react-router";
import { PageHeader } from "@/components/PageHeader";
import { Cleaning } from "@/components/research/Cleaning";
import { Explore } from "@/components/research/Explore";
import { Limits } from "@/components/research/Limits";
import { Measured } from "@/components/research/Measured";
import { Models } from "@/components/research/Models";
import { ErrorState } from "@/components/states";
import { Skeleton } from "@/components/ui/skeleton";
import { useEda, useResults } from "@/lib/api";

// the numbers and the order are those of the marking rubric
const TABS = [["cleaning", "1", "Cleaning"], ["eda", "2", "EDA"], ["models", "3", "Models"], ["results", "4a", "Results"], ["limits", "", "Limitations"]] as const;

export function Research() {
  const [params, setParams] = useSearchParams();
  const results = useResults();
  const eda = useEda();
  const failed = [results, eda].find((q) => q.isError);
  const tab = TABS.find(([id]) => id === params.get("tab"))?.[0] ?? "cleaning";
  return (
    <div className="space-y-6 projector:space-y-4">
      <PageHeader title="Research" about="How we built and measured the system, in the order of the marking rubric." />
      <Tabs.Root value={tab} onValueChange={(t) => setParams({ tab: t }, { replace: true })}>
        <Tabs.List aria-label="Parts of the marking rubric" className="mb-8 flex gap-2 overflow-x-auto p-1 projector:mb-5">
          {TABS.map(([id, number, name]) => (
            <Tabs.Trigger key={id} value={id}
              className="flex h-12 shrink-0 items-center gap-2 rounded-full bg-card px-5 font-medium transition-colors duration-200 hover:bg-muted data-[state=active]:bg-foreground data-[state=active]:text-background">
              {number && <span className="font-mono opacity-75">{number}</span>}{name}
            </Tabs.Trigger>
          ))}
        </Tabs.List>
        {failed ? <ErrorState error={failed.error!} retry={() => failed.refetch()} />
          : !results.data || eda.data === undefined ? <Skeleton className="h-96" /> : (
            <>
              <Tabs.Content value="cleaning"><Cleaning results={results.data} /></Tabs.Content>
              <Tabs.Content value="eda"><Explore eda={eda.data} /></Tabs.Content>
              <Tabs.Content value="models"><Models results={results.data} /></Tabs.Content>
              <Tabs.Content value="results"><Measured results={results.data} /></Tabs.Content>
              <Tabs.Content value="limits"><Limits results={results.data} /></Tabs.Content>
            </>
          )}
      </Tabs.Root>
    </div>
  );
}
