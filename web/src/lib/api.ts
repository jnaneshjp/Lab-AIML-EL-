import { useQuery } from "@tanstack/react-query";
import type { components } from "./schema"; // generated from the FastAPI schema: npm run types

export type Schemas = components["schemas"];
export type Decision = Schemas["InspectionRow"]["decision"];

/** GET a JSON answer. The API always explains an error in `detail`, so that sentence can be shown as it is. */
export async function get<T>(path: string): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path);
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
export const useAnalytics = () =>
  useQuery({ queryKey: ["analytics"], queryFn: () => get<Schemas["Analytics"]>("/api/analytics") });
export const useRecent = (limit: number) =>
  useQuery({
    queryKey: ["inspections", limit],
    queryFn: () => get<Schemas["InspectionPage"]>(`/api/inspections?limit=${limit}`),
  });
