import { useQuery } from "@tanstack/react-query";
import { get, type Schemas } from "./api";
import { events } from "./stream";

export type Inspection = Schemas["Inspection"];
export type Stage = Schemas["Stage"];
/** What to inspect: one of the sample cases, or the person's own photo with the design to check it against. */
export type Job = { sampleId: string } | { file: File; designId: string; source: Schemas["SampleCase"]["data_source"] };

function form(job: Job) {
  const data = new FormData();
  if ("sampleId" in job) data.set("sample_id", job.sampleId);
  else {
    data.set("file", job.file);
    data.set("design_id", job.designId);
    data.set("data_source", job.source);
  }
  return data;
}

/** Run the pipeline. `onStage` is called as each real stage ends; the promise gives the finished inspection. */
export async function runInspection(job: Job, onStage: (stage: Stage) => void): Promise<Inspection> {
  const run = events<{ stage: { stage: Stage }; result: Inspection }>("/api/inspect/stream", { method: "POST", body: form(job) });
  for await (const event of run) {
    if (event[0] === "result") return event[1];
    onStage(event[1].stage);
  }
  throw new Error("The inspection stopped before it was finished. Please try again.");
}

/** POST without a photo: save, send to review, store a review. */
export const post = <T>(path: string, body?: object) => get<T>(path, {
  method: "POST", ...(body && { body: JSON.stringify(body), headers: { "Content-Type": "application/json" } }),
});

/** One live run on the sample with a missing accent stone, used as the example in explanations. It is not saved. */
export const useLiveSample = (enabled = true) => useQuery({
  queryKey: ["live-sample"], enabled, staleTime: Infinity,
  queryFn: () => get<Inspection>("/api/inspect", { method: "POST", body: form({ sampleId: "missing_accent" }) }),
});
