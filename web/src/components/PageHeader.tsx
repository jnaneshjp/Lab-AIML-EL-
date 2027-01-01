import { Lightbulb } from "lucide-react";
import type { ReactNode } from "react";

type Props = {
  title: string;
  /** What the screen is for, in one line. */
  about: string;
  /** The course idea behind it: its name, and one sentence to say. */
  idea?: [name: string, sentence: string];
  children?: ReactNode;
};

/** Top of every screen. The idea is what the presenter explains here, so nobody has to remember it. */
export function PageHeader({ title, about, idea, children }: Props) {
  return (
    <header className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-4xl">{title}</h1>
          <p className="mt-1 text-lg text-muted-foreground">{about}</p>
        </div>
        {children && <div className="flex flex-wrap items-center gap-3">{children}</div>}
      </div>
      {idea && (
        <p className="flex items-start gap-3 rounded-card bg-accent/10 px-5 py-3 tour:hidden">
          <Lightbulb aria-hidden className="mt-0.5 size-5 shrink-0 text-accent" />
          <span><strong>{idea[0]}.</strong> {idea[1]}</span>
        </p>
      )}
    </header>
  );
}
