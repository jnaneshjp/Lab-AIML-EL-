import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from "react";
import { search, type Schemas } from "./api";
import { events } from "./stream";

export type SimPiece = Schemas["SimEvent"];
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
};
const Context = createContext<Simulation | null>(null);

/** The production line lives above the screens, so it keeps running while the presenter shows something else. */
export function SimulationProvider({ children }: { children: ReactNode }) {
  const [setup, change] = useState(SIM_DEFAULT);
  const [pieces, setPieces] = useState<SimPiece[]>([]);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const abort = useRef<AbortController>(null);

  const stop = useCallback(() => abort.current?.abort(), []);
  const clear = useCallback(() => { stop(); setPieces([]); setError(null); setRunning(false); change(SIM_DEFAULT); }, [stop]);
  const setSetup = useCallback((c: Partial<SimSetup>) => { change((s) => ({ ...s, ...c })); setPieces([]); }, []);
  const start = useCallback(async () => {
    stop();
    const mine = new AbortController();
    abort.current = mine;
    setPieces([]);
    setError(null);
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

  const value = useMemo(() => ({ setup, setSetup, pieces, running, error, start, stop, clear }), [setup, setSetup, pieces, running, error, start, stop, clear]);
  return <Context value={value}>{children}</Context>;
}

export function useSimulation() {
  const simulation = useContext(Context);
  if (!simulation) throw new Error("useSimulation must be used inside SimulationProvider");
  return simulation;
}
