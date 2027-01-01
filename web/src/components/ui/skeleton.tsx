import { cn } from "@/lib/utils";

/** Grey block that keeps the space of content that is still loading, so the page does not jump. */
export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden className={cn("animate-pulse rounded-lg bg-muted", className)} />;
}
