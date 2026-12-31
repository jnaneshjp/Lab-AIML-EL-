import { useQuery } from "@tanstack/react-query";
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
export const useAnalytics = () =>
  useQuery({ queryKey: ["analytics"], queryFn: () => get<Schemas["Analytics"]>("/api/analytics") });
export const useRecent = (limit: number) =>
  useQuery({
    queryKey: ["inspections", limit],
    queryFn: () => get<Schemas["InspectionPage"]>(`/api/inspections?limit=${limit}`),
  });
