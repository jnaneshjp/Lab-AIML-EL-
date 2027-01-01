import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useLocation, useNavigate } from "react-router";
import { BEATS, START_LINE_AT, type Runs } from "@/tour";
import { useSamples } from "./api";
import { post, type Inspection } from "./inspect";
import { useSettings } from "./settings";
import { useSimulation } from "./simulation";

type State = { active: boolean; at: number; runs: Runs; jump: string | null; startedAt: number; beatAt: number };
const OFF: State = { active: false, at: 0, runs: {}, jump: null, startedAt: 0, beatAt: 0 };

/** What the notes window receives, and what it may send back. */
export type TourNews = Pick<State, "active" | "at" | "jump" | "startedAt" | "beatAt"> & { decision: string | null; cached: boolean; line: string };
export type TourMessage = { news: TourNews } | { command: "next" | "back" | "hello" };
export const openChannel = () => new BroadcastChannel("jewelinspect-tour");

type Tour = State & {
  start: () => void;
  exit: () => void;
  next: () => void;
  back: () => void;
  busy: boolean; // the live run of this beat is still going
  restarting: boolean; // R was pressed once
  noteRun: (sample: string, id: string) => void;
};
const Context = createContext<Tour | null>(null);
const PATIENCE_MS = 12000;
const LINE_PATIENCE_MS = 8000;

function restore(): State {
  try {
    return JSON.parse(sessionStorage.getItem("tour") ?? "") as State;
  } catch {
    return OFF;
  }
}

/** The guided demo. It only opens real screens and presses real buttons, so what it shows is what the app does. */
export function TourProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState(restore); // a reload in the middle of the talk does not lose the place
  const [restarting, setRestarting] = useState(false);
  const [patience, setPatience] = useState(false);
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const client = useQueryClient();
  const samples = useSamples().data;
  const sim = useSimulation();
  const { projector, setProjector } = useSettings();
  const sent = useRef(new Set<string>());
  const { active, at, runs, jump } = state;
  const beat = BEATS[at];
  const waiting = active && !jump && !!beat.sample && !runs[beat.sample];
  const busy = waiting && !patience;

  useEffect(() => sessionStorage.setItem("tour", JSON.stringify(state)), [state]);

  useEffect(() => { document.documentElement.classList.toggle("tour", active); }, [active]); // for the "tour:" styles

  // A run that hangs must not lock the talk: after a while "next" works again.
  useEffect(() => {
    if (!waiting) return;
    const timer = setTimeout(() => setPatience(true), PATIENCE_MS);
    return () => { clearTimeout(timer); setPatience(false); };
  }, [waiting, at]);

  const go = useCallback(async (to: number) => {
    const target = BEATS[to];
    if (!target) return;
    const id = runs.missing_accent;
    if (target.step === 5 && id && !sent.current.has(id)) {
      // the same button as on the Inspect screen; if it fails, the queue still opens with the pieces that wait there
      sent.current.add(id);
      await post(`/api/inspections/${id}/send-to-review`, { reason: "sent during the guided demo" }).catch(() => sent.current.delete(id));
      await client.invalidateQueries({ queryKey: ["review"] });
    }
    setState((s) => ({ ...s, at: to, jump: null, beatAt: Date.now() }));
    navigate(target.to(runs));
  }, [runs, client, navigate]);

  const start = useCallback(() => {
    sim.clear();
    sent.current.clear();
    if (!localStorage.getItem("reviewer")) localStorage.setItem("reviewer", "Presenter"); // the queue asks who decided
    setState({ ...OFF, active: true, startedAt: Date.now(), beatAt: Date.now() });
    setRestarting(false);
    navigate("/demo");
  }, [sim, navigate]);
  const exit = useCallback(() => { setState(OFF); setRestarting(false); navigate("/demo"); }, [navigate]);
  const next = useCallback(() => { if (!busy) go(at + 1); }, [busy, go, at]);
  // from a sample that was asked for in between, "back" returns to the place in the talk
  const back = useCallback(() => { go(jump ? at : at - 1); }, [go, jump, at]);
  const noteRun = useCallback((sample: string, id: string) => setState((s) => (s.active ? { ...s, runs: { ...s.runs, [sample]: id } } : s)), []);

  // The production line starts in the background after the first live sample, so its alert is there in time. The live
  // samples that follow go first: the server makes the line wait for them.
  const { pieces, running, start: startLine, showRecorded, recording, liveWanted } = sim;
  const alert = pieces.find((p) => p.alerts.length);
  useEffect(() => {
    const due = active && !jump && at >= START_LINE_AT && (!!runs.pass || at > START_LINE_AT);
    if (due && !running && !pieces.length && !sim.error) startLine();
  }, [active, jump, at, runs.pass, running, pieces.length, sim.error, startLine]);

  // On a slow laptop the alert can still be late. Then the screen shows the run that `demo start` recorded, and says so.
  // A live run that ended without an alert stays as it is: that is a result too.
  const late = active && !jump && pathname === "/simulator" && !alert && !recording && !liveWanted && (running || !!sim.error);
  useEffect(() => {
    if (!late) return;
    const timer = setTimeout(showRecorded, LINE_PATIENCE_MS);
    return () => clearTimeout(timer);
  }, [late, showRecorded]);

  // Bring the part this beat is about into view. It may still be loading, so look for it a few times.
  useEffect(() => {
    if (!active || jump) return;
    if (!beat.focus) { window.scrollTo(0, 0); return; }
    let tries = 0;
    const timer = setInterval(() => {
      const el = document.getElementById(beat.focus!);
      if (!el && ++tries < 30) return;
      clearInterval(timer);
      el?.classList.add("tour-focus"); // a blue frame, so the audience knows where to look
      const tall = !!el && el.offsetHeight > innerHeight * 0.7; // then its top matters most
      el?.scrollIntoView({ block: tall ? "start" : "nearest", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    }, 150);
    return () => { clearInterval(timer); document.querySelector(".tour-focus")?.classList.remove("tour-focus"); };
  }, [active, jump, at, beat.focus, recording]); // a recorded run adds its label at the top

  useEffect(() => {
    if (!active) return;
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement;
      if (e.ctrlKey || e.metaKey || e.altKey || target.closest("input:not([type=range]), textarea, select, [role=dialog]")) return;
      const key = e.key.toLowerCase();
      const sample = /^[1-9]$/.test(key) && pathname !== "/review" ? samples?.[Number(key) - 1] : undefined; // the queue uses 1 to 3 itself
      if (key === "arrowright" || key === "pagedown") next(); // a presentation clicker sends Page Down and Page Up
      else if (key === "arrowleft" || key === "pageup") back();
      else if (key === "f") { if (document.fullscreenElement) document.exitFullscreen(); else document.documentElement.requestFullscreen().catch(() => {}); }
      else if (key === "p") setProjector(!projector);
      else if (key === "r") { if (restarting) start(); else setRestarting(true); }
      else if (key === "escape") exit();
      else if (sample) { setState((s) => ({ ...s, jump: sample.id })); navigate(`/inspect?sample=${sample.id}`); }
      else return;
      if (key !== "r") setRestarting(false);
      e.preventDefault();
    };
    addEventListener("keydown", onKey);
    return () => removeEventListener("keydown", onKey);
  }, [active, pathname, samples, next, back, exit, start, restarting, projector, setProjector, navigate]);
  useEffect(() => {
    if (!restarting) return;
    const timer = setTimeout(() => setRestarting(false), 3000);
    return () => clearTimeout(timer);
  }, [restarting]);

  // Tell the notes window where we are, and let it turn the page.
  const shown = jump ?? beat.sample;
  const result = shown && runs[shown] ? client.getQueryData<Inspection>(["inspection", runs[shown]]) : undefined;
  const line = recording ? "A recorded run is on the screen. Say so." : alert ? `Alert at piece ${alert.piece}, slot ${alert.alerts[0].slot_id}` : running ? `Running, piece ${pieces.length}` : pieces.length ? "Finished without an alert" : "Not started";
  const decision = result?.result.decision ?? null;
  const cached = !!result?.cached;
  useEffect(() => {
    const channel = openChannel();
    const tell = () => channel.postMessage({ news: { active, at, jump, startedAt: state.startedAt, beatAt: state.beatAt, decision, cached, line } } satisfies TourMessage);
    channel.onmessage = ({ data }: MessageEvent<TourMessage>) => {
      if (!("command" in data)) return;
      if (data.command === "hello") tell();
      else if (active) (data.command === "next" ? next : back)();
    };
    tell();
    return () => channel.close();
  }, [active, at, jump, state.startedAt, state.beatAt, decision, cached, line, next, back]);

  const value = useMemo(() => ({ ...state, start, exit, next, back, busy, restarting, noteRun }), [state, start, exit, next, back, busy, restarting, noteRun]);
  return <Context value={value}>{children}</Context>;
}

export function useTour() {
  const tour = useContext(Context);
  if (!tour) throw new Error("useTour must be used inside TourProvider");
  return tour;
}
