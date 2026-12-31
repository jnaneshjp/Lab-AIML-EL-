import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

/** Join class names; a later Tailwind class wins over an earlier one of the same kind (shadcn/ui convention). */
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/** "surface_anomaly" → "Surface anomaly" */
export function label(id: string) {
  const text = id.replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** A share as a percentage. A missing value is said in words, never shown as 0. */
export function percent(share: number | null | undefined) {
  return share == null ? "Not yet measured" : `${Math.round(share * 100)}%`;
}

export function shortDate(iso: string) {
  return new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}
