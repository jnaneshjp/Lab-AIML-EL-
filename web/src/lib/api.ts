import { keepPreviousData, useQuery } from "@tanstack/react-query";
import type { components } from "./schema"; // generated from the FastAPI schema: npm run types

export type Schemas = components["schemas"];
export type Decision = Schemas["InspectionRow"]["decision"];

/** Ask for a JSON answer (GET unless `init` says otherwise). The API always explains an error in `detail`, so that sentence can be shown as it is. */
export async function get<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, init);
  } catch {
    throw new Error("The JewelInspect server is not answering. Check that `python -m jewelinspect serve` is still running.");
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) throw new Error(body?.detail ?? "The server could not answer this request.");
  return body as T;
}

export const useHealth = () => useQuery({ queryKey: ["health"], queryFn: () => get<Schemas["Health"]>("/api/health") });
export const useDesigns = () =>
  useQuery({ queryKey: ["designs"], queryFn: () => get<Schemas["DesignSummary"][]>("/api/designs") });
export const useDesign = (id: string) =>
  useQuery({ queryKey: ["designs", id], queryFn: () => get<Schemas["DesignDetail"]>(`/api/designs/${id}`) });
export const useSamples = () =>
  useQuery({ queryKey: ["samples"], queryFn: () => get<Schemas["SampleCase"][]>("/api/samples") });
export const useResults = () => useQuery({ queryKey: ["results"], queryFn: () => get<Schemas["Results"]>("/api/results") });
export const useEda = () => useQuery({ queryKey: ["eda"], queryFn: () => get<Schemas["Eda"] | null>("/api/eda") });

/** Filters as an address, without the empty ones: { design: "HALO-01", source: "" } → "?design=HALO-01" */
export function search(filters: Record<string, string | number | undefined>) {
  const text = new URLSearchParams(Object.entries(filters).filter(([, v]) => v !== "" && v != null).map(([k, v]) => [k, String(v)])).toString();
  return text && `?${text}`;
}

export const useAnalytics = (filters: { source?: string; design?: string; batch?: string } = {}) =>
  useQuery({
    queryKey: ["analytics", filters],
    queryFn: () => get<Schemas["Analytics"]>(`/api/analytics${search(filters)}`),
    placeholderData: keepPreviousData, // the old charts stay until the new ones are there, so nothing jumps
  });
export type InspectionFilters = { design?: string; decision?: string; source?: string; batch?: string; piece?: string; limit?: number; offset?: number };
export const useInspections = (filters: InspectionFilters) =>
  useQuery({
    queryKey: ["inspections", filters],
    queryFn: () => get<Schemas["InspectionPage"]>(`/api/inspections${search(filters)}`),
    placeholderData: keepPreviousData,
  });
export const useInspection = (id: string | null | undefined) =>
  useQuery({
    queryKey: ["inspection", id],
    queryFn: () => get<Schemas["Inspection"]>(`/api/inspections/${id}`),
    enabled: !!id,
    staleTime: Infinity, // a finished inspection never changes, except through the buttons that update it here
  });
export const useReviews = () => useQuery({ queryKey: ["review"], queryFn: () => get<Schemas["ReviewQueue"]>("/api/review") });
