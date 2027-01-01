import { Link } from "react-router";
import type { Schemas } from "@/lib/api";
import { cn, shortDate } from "@/lib/utils";
import { DecisionBadge, SourceBadge } from "./badges";

type Row = Schemas["InspectionRow"];

/** Saved inspections. The piece opens the full result; `action` adds a last column. */
export function InspectionTable({ rows, action }: { rows: Row[]; action?: (row: Row) => React.ReactNode }) {
  return (
    // "relative" keeps the hidden screen-reader labels inside the scrolling area
    <div className="relative overflow-x-auto">
      <table className="w-full text-left">
        <thead className="border-b text-sm text-muted-foreground">
          <tr>
            {["Piece", "Design", "Decision", "Quality", "Stones", "Source", "Time"].map((h) => (
              <th key={h} scope="col" className={cn("py-2 pr-4 font-medium", h === "Time" && "projector:hidden")}>{h}</th>
            ))}
            {action && <th scope="col"><span className="sr-only">Action</span></th>}
          </tr>
        </thead>
        <tbody className="divide-y">
          {rows.map((i) => (
            <tr key={i.inspection_id} className="whitespace-nowrap">
              <td className="py-3 pr-4">
                <Link to={`/inspect?id=${i.inspection_id}`} className="font-medium underline decoration-control underline-offset-4 hover:text-accent">{i.piece_id ?? i.inspection_id}</Link>
                {i.parent_inspection_id && <span className="ml-2 rounded-md bg-accent/10 px-2 py-0.5 text-sm">after rework</span>}
              </td>
              <td className="pr-4">{i.design_id}</td>
              <td className="pr-4"><DecisionBadge decision={i.decision} /></td>
              <td className="pr-4 font-mono tabular-nums">{Math.round(i.quality_score)}</td>
              <td className="pr-4 font-mono tabular-nums">{i.found_count}/{i.expected_count}</td>
              <td className="pr-4"><SourceBadge sources={[i.data_source]} /></td>
              <td className="pr-4 text-muted-foreground projector:hidden">{shortDate(i.timestamp)}</td>
              {action && <td className="text-right">{action(i)}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
