import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

export function Card({ className, ...props }: ComponentProps<"section">) {
  return <section className={cn("min-w-0 rounded-card border bg-card p-5 shadow-card", className)} {...props} />;
}

/** Title row of a card; `children` sits on the right, usually the data-source badge. */
export function CardHeader({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
      <h2 className="text-2xl leading-tight">{title}</h2>
      {children}
    </div>
  );
}
