import * as motion from "motion/react-client";
import { cn } from "@/lib/utils";
import { SourceBadge } from "./badges";
import { Card } from "./ui/card";
import { Skeleton } from "./ui/skeleton";

type Props = {
  title: string;
  hint: string;
  loading: boolean;
  sources: string[];
  /** A number, a text (such as a defect name), or null when there is no result. */
  value: number | string | null | undefined;
  format?: (n: number) => string;
};

export function KpiCard({ title, hint, loading, sources, value, format = (n) => String(Math.round(n)) }: Props) {
  const isNumber = typeof value === "number";
  return (
    <Card className="flex flex-col gap-1 projector:p-4">
      <h2 className="font-sans text-sm font-medium text-muted-foreground">{title}</h2>
      {loading ? (
        <Skeleton className="h-10 w-24" />
      ) : (
        // The true value fades in. It does not count up, because that would show numbers that are not in the data.
        <motion.p initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.2, ease: "easeOut" }}
          className={cn("flex min-h-10 items-center font-semibold wrap-anywhere",
          isNumber ? "font-mono text-3xl tabular-nums" : "text-xl leading-tight")}>
          {isNumber ? format(value) : (value ?? "Not yet measured")}
        </motion.p>
      )}
      <p className="text-sm text-muted-foreground projector:hidden">{hint}</p>
      <div className="mt-auto pt-2"><SourceBadge sources={sources} /></div>
    </Card>
  );
}
