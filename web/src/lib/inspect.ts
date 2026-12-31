import { get, type Schemas } from "./api";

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

/** Run the pipeline. `onStage` is called as each real stage ends; the promise gives the finished inspection.
 *  EventSource cannot send a photo, so the event stream is read from an ordinary POST. */
export async function runInspection(job: Job, onStage: (stage: Stage) => void): Promise<Inspection> {
  const response = await fetch("/api/inspect/stream", { method: "POST", body: form(job) }).catch(() => {
    throw new Error("The JewelInspect server is not answering. Check that `python -m jewelinspect serve` is still running.");
  });
  if (!response.ok || !response.body) {
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : "The server could not inspect this photo.");
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let text = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) throw new Error("The inspection stopped before it was finished. Please try again.");
    text += value;
    const events = text.split("\n\n"); // an empty line ends an event; the last piece may be incomplete
    text = events.pop()!;
    for (const event of events) {
      const [name, data] = event.split("\n").map((line) => line.slice(line.indexOf(": ") + 2));
      const body = JSON.parse(data);
      if (name === "stage") onStage(body.stage);
      if (name === "error") throw new Error(body.detail);
      if (name === "result") return body;
    }
  }
}

/** POST without a photo: save, send to review. */
export const post = <T>(path: string, body?: object) => get<T>(path, {
  method: "POST", ...(body && { body: JSON.stringify(body), headers: { "Content-Type": "application/json" } }),
});
