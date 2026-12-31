import { RotateCcw, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";
import { Button } from "./ui/button";
import { Card } from "./ui/card";

/** Nothing to show yet: say why, and what to do about it. */
export function EmptyState({ icon, title, children }: { icon: ReactNode; title: string; children: ReactNode }) {
  return (
    <Card className="flex flex-col items-center gap-3 px-6 py-14 text-center [&>svg]:size-10 [&>svg]:text-gold">
      {icon}
      <h2 className="text-xl font-semibold">{title}</h2>
      <div className="max-w-prose space-y-4 text-muted-foreground">{children}</div>
    </Card>
  );
}

/** Something failed: the server's own sentence and a way to try again, never a stack trace. */
export function ErrorState({ error, retry }: { error: Error; retry: () => void }) {
  return (
    <Card role="alert" className="flex flex-wrap items-center gap-4">
      <TriangleAlert aria-hidden className="size-6 shrink-0 text-reject" />
      <p className="min-w-0 flex-1 basis-64">{error.message}</p>
      <Button onClick={retry}>
        <RotateCcw aria-hidden /> Try again
      </Button>
    </Card>
  );
}
