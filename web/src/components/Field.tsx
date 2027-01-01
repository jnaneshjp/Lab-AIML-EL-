import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

/** A label above its input. Put `className="field"` on the input, select or textarea inside. */
export function Field({ label, hint, className, children }: { label: string; hint?: string; className?: string; children: ReactNode }) {
  return (
    <label className={cn("block min-w-0", className)}>
      <span className="mb-1 block text-sm font-medium">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-sm text-muted-foreground">{hint}</span>}
    </label>
  );
}

type Options = readonly (string | readonly [value: string, text: string])[];

export function SelectField({ label, value, options, onChange, all, className, disabled }: {
  label: string; value: string; options: Options; onChange: (value: string) => void;
  /** Text of a first option that means "no filter". */
  all?: string; className?: string; disabled?: boolean;
}) {
  return (
    <Field label={label} className={className}>
      <select className="field" value={value} disabled={disabled} onChange={(e) => onChange(e.target.value)}>
        {all && <option value="">{all}</option>}
        {options.map((o) => { const [v, text] = typeof o === "string" ? [o, o] : o; return <option key={v} value={v}>{text}</option>; })}
      </select>
    </Field>
  );
}

export const SOURCES = [["real", "Real photos"], ["synthetic", "Computer-made (synthetic)"], ["simulated-demo", "Simulated demo"]] as const;
export type Source = (typeof SOURCES)[number][0];
