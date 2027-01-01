/** Read Server-Sent Events from an ordinary request (EventSource can only do GET without a body, and reconnects by itself).
 *  Gives [event name, data] one by one; an `error` event becomes an exception with the server's own sentence. */
export async function* events<T extends Record<string, unknown>>(path: string, init?: RequestInit): AsyncGenerator<{ [K in keyof T]: [K, T[K]] }[keyof T]> {
  const response = await fetch(path, init).catch((e) => {
    if (init?.signal?.aborted) throw e;
    throw new Error("The JewelInspect server is not answering. Check that `python -m jewelinspect serve` is still running.");
  });
  if (!response.ok || !response.body) {
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : "The server could not start this job.");
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let text = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) return;
    text += value;
    const parts = text.split("\n\n"); // an empty line ends an event; the last piece may be incomplete
    text = parts.pop()!;
    for (const part of parts) {
      const [name, data] = part.split("\n").map((line) => line.slice(line.indexOf(": ") + 2));
      const body = JSON.parse(data);
      if (name === "error") throw new Error(body.detail);
      yield [name, body];
    }
  }
}
