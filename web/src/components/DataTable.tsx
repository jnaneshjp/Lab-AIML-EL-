import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

/** A plain table: the first column is text, the others are numbers. `strong` marks the row we use in the app. */
export function DataTable({ head, rows, strong, caption, text }: {
  head: string[]; rows: ReactNode[][]; strong?: number; caption: string;
  /** All columns are sentences, so nothing is set as a number. */
  text?: boolean;
}) {
  return (
    <div className="relative overflow-x-auto">
      <table className="w-full">
        <caption className="sr-only">{caption}</caption>
        <thead className="text-sm text-muted-foreground">
          <tr className="border-b">
            {head.map((h, i) => <th key={h} scope="col" className={cn("py-2 pr-4 align-bottom font-medium last:pr-0", i && !text ? "text-right" : "text-left")}>{h}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, r) => (
            <tr key={r} className={cn("border-b last:border-0", r === strong && "font-semibold")}>
              {row.map((cell, i) => (
                <td key={i} className={cn("py-2.5 pr-4 align-top last:pr-0", i && !text && "text-right font-mono whitespace-nowrap tabular-nums")}>{cell}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
