import { ChevronLeft, ChevronRight, RefreshCw, SearchX } from "lucide-react";
import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { Field, SelectField, SOURCES } from "@/components/Field";
import { InspectionTable } from "@/components/InspectionTable";
import { PageHeader } from "@/components/PageHeader";
import { EmptyState, ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useDesigns, useInspections } from "@/lib/api";

const PAGE = 15;

/** The filters live in the address, so the back button returns to the same list. */
export function History() {
  const [params, setParams] = useSearchParams();
  const value = (key: string) => params.get(key) ?? "";
  const page = Number(value("page") || 1);
  const [typed, setTyped] = useState(value("piece")); // the address follows a moment later, so fast typing loses no letter
  const set = (key: string, v: string) => {
    const p = new URLSearchParams(location.search); // the newest address, also if two filters change at almost the same time
    if (v) p.set(key, v); else p.delete(key);
    if (key !== "page") p.delete("page"); // another filter starts on the first page again
    setParams(p, { replace: true });
  };
  const designs = useDesigns().data;
  const list = useInspections({ design: value("design"), decision: value("decision"), source: value("source"), piece: value("piece"), limit: PAGE, offset: (page - 1) * PAGE });
  const pages = Math.max(Math.ceil((list.data?.total ?? 0) / PAGE), 1);
  return (
    <div className="space-y-6 projector:space-y-4">
      <PageHeader title="History" about="Every saved inspection. Check a piece again after it has been repaired."
        idea={["Closed loop", "The second inspection of a repaired piece shows which problems are gone, which remain and which are new."]} />
      <Card className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Field label="Piece"><input type="search" className="field" placeholder="Part of the piece id" value={typed} onChange={(e) => { setTyped(e.target.value); set("piece", e.target.value); }} /></Field>
        <SelectField label="Design" all="All designs" value={value("design")} onChange={(v) => set("design", v)} options={designs?.map((d) => d.design_id) ?? []} />
        <SelectField label="Decision" all="All decisions" value={value("decision")} onChange={(v) => set("decision", v)} options={["PASS", "REVIEW", "REWORK", "REJECT"]} />
        <SelectField label="Data source" all="All sources" value={value("source")} onChange={(v) => set("source", v)} options={SOURCES} />
      </Card>
      {list.isError ? <ErrorState error={list.error} retry={() => list.refetch()} />
        : !list.data ? <Skeleton className="h-96" />
          : !list.data.total ? (
            <EmptyState icon={<SearchX aria-hidden />} title="Nothing found">
              <p>No saved inspection fits these filters. Inspections appear here after you press Save.</p>
              <Button onClick={() => { setTyped(""); setParams({}); }}>Clear the filters</Button>
            </EmptyState>
          ) : (
            <Card>
              <InspectionTable rows={list.data.items} action={(row) => (
                <Button asChild variant="quiet" size="icon"><Link to={`/reinspect/${row.inspection_id}`} aria-label={`Inspect ${row.piece_id ?? row.inspection_id} again`} title="Inspect again after rework"><RefreshCw aria-hidden /></Link></Button>
              )} />
              <nav aria-label="Pages" className="mt-4 flex items-center justify-end gap-2">
                <span className="mr-auto text-muted-foreground">{list.data.total} inspections</span>
                <Button size="icon" aria-label="Previous page" disabled={page <= 1} onClick={() => set("page", String(page - 1))}><ChevronLeft aria-hidden /></Button>
                <span className="px-2 font-mono tabular-nums">{page} / {pages}</span>
                <Button size="icon" aria-label="Next page" disabled={page >= pages} onClick={() => set("page", String(page + 1))}><ChevronRight aria-hidden /></Button>
              </nav>
            </Card>
          )}
    </div>
  );
}
