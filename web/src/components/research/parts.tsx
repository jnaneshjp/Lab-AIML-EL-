import type { ReactNode } from "react";
import { SourceBadge } from "@/components/badges";
import type { Schemas } from "@/lib/api";

export type Results = Schemas["Results"];
export type Eda = Schemas["Eda"];

/** The one sentence to say when this tab opens. */
export function Say({ children }: { children: ReactNode }) {
  return <p className="max-w-5xl font-heading text-3xl leading-tight font-semibold tracking-tight text-balance projector:text-2xl">{children}</p>;
}

/** Every chart and table ends with where its numbers come from. */
export function From({ file, source, children }: { file: string; source: string; children?: ReactNode }) {
  return (
    <p className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted-foreground">
      <SourceBadge sources={[source]} /> <span className="font-mono text-xs">{file}</span> {children}
    </p>
  );
}

export const NotYet = ({ what }: { what: string }) => <p className="text-muted-foreground">{what}: not yet measured.</p>;
