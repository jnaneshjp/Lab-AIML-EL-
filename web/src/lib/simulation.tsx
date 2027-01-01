import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from "react";
import { get, search, type Schemas } from "./api";
import { events } from "./stream";

export type SimPiece = Schemas["SimEvent"];
/** Every slot that raised an alert, in the order of its first one. */
export function alertsBySlot(pieces: SimPiece[]) {
  const slots = new Map<string, { slot: string; at: number[]; latest: SimPiece["alerts"][number] }>();
  for (const { piece, alerts } of pieces) {
    for (const latest of alerts) {
      const slot = latest.slot_id;
      slots.set(slot, { slot, at: [...(slots.get(slot)?.at ?? []), piece], latest });
    }
  }
  return [...slots.values()];
}

export type Recording = Schemas["SimRecording"];
export type SimSetup = { design: string; slot: string; after: string; kind: string; seed: string; count: string };
// Every run draws its own random pieces. The same seed always gives the same run, so a demo can be rehearsed.
export const SIM_DEFAULT: SimSetup = { design: "HALO-01", slot: "H01", after: "10", kind: "missing", seed: "2", count: "40" };

type Simulation = {
  setup: SimSetup;
  setSetup: (change: Partial<SimSetup>) => void;
  pieces: SimPiece[];
  running: boolean;
  error: Error | null;
  start: () => void;
  stop: () => void;
  clear: () => void;
  recording: Recording | null; // an earlier run that is shown instead of the live line
  showRecorded: () => void;
  showLive: () => void;
  liveWanted: boolean; // the presenter chose the live line, so it is not replaced again
};
const Context = createContext<Simulation | null>(null);

/** The production line lives above the screens, so it keeps running while the presenter shows something else. */
export function SimulationProvider({ children }: { children: ReactNode }) {
  const [setup, change] = useState(SIM_DEFAULT);
  const [pieces, setPieces] = useState<SimPiece[]>([]);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const [recording, setRecording] = useState<Recording | null>(null);
  const [liveWanted, setLiveWanted] = useState(false);
  const abort = useRef<AbortController>(null);

  const stop = useCallback(() => abort.current?.abort(), []);
  const clear = useCallback(() => { stop(); setPieces([]); setError(null); setRunning(false); setRecording(null); setLiveWanted(false); change(SIM_DEFAULT); }, [stop]);
  // kept by `demo start` on this computer; null if there is none
  const showRecorded = useCallback(() => { get<Recording | null>("/api/sim/recorded").then(setRecording, () => {}); }, []);
  const showLive = useCallback(() => { setRecording(null); setLiveWanted(true); }, []);
  const setSetup = useCallback((c: Partial<SimSetup>) => { change((s) => ({ ...s, ...c })); setPieces([]); }, []);
  const start = useCallback(async () => {
    stop();
    const mine = new AbortController();
    abort.current = mine;
    setPieces([]);
    setError(null);
    setRecording(null);
    setRunning(true);
    const { design, count, slot, after, kind, seed } = setup;
    try {
      const path = `/api/sim/stream${search({ design, pieces: count, drift_slot: slot, drift_after: after, kind, seed })}`;
      for await (const event of events<{ piece: SimPiece; done: Schemas["SimDone"] }>(path, { signal: mine.signal })) {
        if (event[0] === "piece" && !mine.signal.aborted) setPieces((p) => [...p, event[1]]);
      }
    } catch (e) {
      if (!mine.signal.aborted) setError(e as Error);
    }
    if (abort.current === mine) setRunning(false); // a newer run may already be going
  }, [setup, stop]);

  const value = useMemo(() => ({ setup, setSetup, pieces, running, error, start, stop, clear, recording, showRecorded, showLive, liveWanted }), [setup, setSetup, pieces, running, error, start, stop, clear, recording, showRecorded, showLive, liveWanted]);
  return <Context value={value}>{children}</Context>;
}

export function useSimulation() {
  const simulation = useContext(Context);
  if (!simulation) throw new Error("useSimulation must be used inside SimulationProvider");
  return simulation;
}
