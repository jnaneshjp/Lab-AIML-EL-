import { CONCEPTS } from "./concepts";

/** Id of the inspection of each sample that was run during this tour. */
export type Runs = Record<string, string | undefined>;

/** One press of "next". The screen, the big title and one sentence are for the audience, the rest is for the notes window.
 *  No text here says what the system answered: the answer is worked out live and read from the screen. */
export type Beat = {
  step: number; // 1 to 7, the steps of the talk
  title: string;
  line: string;
  idea: string; // the AIML concept
  seconds: number; // planned time
  to: (runs: Runs) => string;
  sample?: string; // this beat shows the live run of this sample
  focus?: string; // element id that is scrolled into view
  press?: string; // what to press besides "next"
  say: string[];
  ask?: [question: string, answer: string][];
};

export const STEPS = ["The problem", "A good ring", "A missing stone", "A doubtful case", "A person decides", "The whole line", "Honest results"];

const result = (sample: string) => (runs: Runs) => (runs[sample] ? `/inspect?id=${runs[sample]}` : `/inspect?sample=${sample}`);

const STAGE_ANSWERS: Record<string, [string, string]> = {
  quality: ["Why not delete bad photos?", "A factory camera takes imperfect photos too. We flag them and carry the doubt forward."],
  preprocess: ["Why CLAHE only on lightness?", "So the hue stays as it is. Stone colours are compared later."],
  detect: ["Why YOLO26n?", "It is small enough for a laptop. YOLO11n scored almost the same on validation; we report both."],
  register: ["Why two methods?", "Each one fails on different photos. Keeping the best fit fails less often than either alone; the bars show it."],
  anomaly: ["Why not a normal classifier?", "Surface damage is rare and never looks the same twice. PatchCore needs only good pieces."],
  verify: ["Why macro-F1 and not accuracy?", "Almost all stones are fine, so a model that always says \"ok\" would have high accuracy."],
  decide: ["Who chose the rules?", "We did, as written assumptions in one settings file. A jeweller has not reviewed them yet."],
};

export const BEATS: Beat[] = [
  {
    step: 1, title: "One empty seat is easy to miss", line: "A ring like this has 13 stones, and every one has to be checked.",
    idea: "The problem: visual inspection", seconds: 25, to: () => "/demo",
    say: ["Checking every stone by eye is slow, and people get tired.", "Our system compares each stone with the design.", "The film is our own 3D picture, and all test photos are made by computer."],
    ask: [["Why jewellery?", "The parts are tiny and shiny, and one missing stone ruins the piece. That makes it a hard and useful vision problem."]],
  },
  {
    step: 1, title: "Seven small steps, one decision", line: "Each step uses one idea from our AIML course.",
    idea: "A pipeline of models", seconds: 15, to: () => "/demo",
    say: ["One model cannot do everything.", "So we built seven steps, and we can explain each one."],
    ask: [["Why not only YOLO?", "YOLO returns boxes. It does not know how many stones the design has, or which seat a box belongs to."]],
  },
  {
    step: 2, title: "First, a ring without a defect", line: "This runs live on the laptop, without the internet.",
    idea: "Inference on a CPU", seconds: 20, to: result("pass"), sample: "pass",
    say: ["Watch the seven steps light up.", "Read the decision and the number of stones from the screen.", "Now I show what happened in each step."],
  },
  ...CONCEPTS.map((c, i): Beat => ({
    step: 2, title: `${i + 1}. ${c.idea}`, line: c.line, idea: `Rubric: ${c.rubric}`, seconds: 8, sample: "pass",
    to: ({ pass }) => (pass ? `/inspect?id=${pass}&step=${i}` : "/inspect?sample=pass"),
    press: c.stage === "preprocess" ? "Drag the slider on the picture (optional)." : undefined,
    say: [c.line, c.why], ask: [STAGE_ANSWERS[c.stage]],
  })),
  {
    step: 3, title: "Now the centre stone is gone", line: "The answer names the empty seat and gives the reason.",
    idea: "Object detection and severity rules", seconds: 30, to: result("missing_centre"), sample: "missing_centre",
    press: "\"Compare with design\" shows the slider (optional).",
    say: ["Read the decision, the number of stones and the name of the seat.", "The centre stone matters most, so this defect is critical.", "The system also says what to do next."],
    ask: [["How does it know which seat?", "The design is laid over the photo, so every seat has a name."]],
  },
  {
    step: 4, title: "A harder case: one small stone is missing", line: "Two models look at the same seat. Do they agree?",
    idea: "Model uncertainty", seconds: 25, to: result("missing_accent"), sample: "missing_accent",
    say: ["Read the decision from the screen.", "The detector and the classifier each give an opinion on this seat.", "When they disagree, the system does not guess."],
  },
  {
    step: 4, title: "Decide twice", line: "If the doubt changes the answer, a person has to look.",
    idea: "Uncertainty that matters for the decision", seconds: 25, to: result("missing_accent"), sample: "missing_accent", focus: "decide-twice",
    say: ["The rules run twice: once as if the doubt is real, once as if it is a false alarm.", "Read both answers.", "If they are the same, the doubt does not matter."],
    ask: [["Is this your own idea?", "The parts are known ideas. Using the doubt only when it changes the decision is our design choice."]],
  },
  {
    step: 5, title: "A person decides", line: "We keep the machine's answer and the person's answer.",
    idea: "Human in the loop", seconds: 25, to: ({ missing_accent: id }) => `/review${id ? `?id=${id}` : ""}`,
    press: "A accepts the suggestion. O lets you choose another answer.",
    say: ["The ring is now in the review queue.", "I look at the photo and decide.", "How often a person changes the answer tells us how good the machine is."],
    ask: [["Does it learn from these answers?", "Not yet. They are stored, so they can be used as new training labels."]],
  },
  {
    step: 6, title: "From one ring to a pattern", line: "Which stone position fails most often?",
    idea: "Analytics on past inspections", seconds: 15, to: () => "/analytics", focus: "slot-rates",
    say: ["One defect is an accident.", "The same seat again and again points to a worn tool.", "This history is simulated, and the label says so."],
  },
  {
    step: 6, title: "The line watches itself", line: "One tool starts to fail. The test at each slot finds it.",
    idea: "Statistical process control", seconds: 30, to: () => "/simulator", focus: "sim-result",
    press: "The line was started in the background. If its alert is late, a recorded run appears after 8 seconds. Then say that it is recorded.",
    say: ["This is a simulation. Every piece is really made and really inspected.", "The chart watches the whole line.", "A test at every slot names the one that fails too often."],
    ask: [["Why is a second seat named as well?", "That is a false alarm. We test every seat after every piece, so chance alone can trigger one. A stricter test would have fewer false alarms, but would find the real fault later."], ["Is this example chosen?", "Yes. We picked a run that raises the alert early. Other runs can take longer."]],
  },
  {
    step: 7, title: "What we measured", line: "Validation results on computer-made images, not real-world accuracy.",
    idea: "Honest evaluation", seconds: 20, to: () => "/research?tab=results",
    say: ["Read one or two numbers from the screen.", "Empty seats are found well, bent prongs are not.", "The list at the end shows which final tests are still open."],
    ask: [["Why is the average score low?", "It counts every class the same, and the rare classes were not learned in a short CPU training."]],
  },
  {
    step: 7, title: "What it cannot do yet", line: "We know the limits, and the next steps.",
    idea: "Limitations and future work", seconds: 20, to: () => "/research?tab=limits",
    say: ["It has only seen computer-made pictures.", "Too many defective pieces still pass.", "Real photos are the next step."],
  },
  {
    step: 7, title: "Thank you", line: "Ask for any sample: the keys 1 to 9 run one live.",
    idea: "Questions", seconds: 0, to: () => "/demo",
    press: "1 to 9 run a sample. Key 7 shows a scratch, which is hard for the system.",
    say: ["Thank you. I am happy to answer questions."],
    ask: [["Is it ready for a shop?", "No. It has seen only computer-made pictures."], ["What does it get wrong?", "Press 7 and read what the screen says about the scratch."]],
  },
];

/** The simulator needs a minute or more, so it starts in the background while the seven steps are explained. */
export const START_LINE_AT = BEATS.findIndex((b) => b.sample === "pass") + 1;

export const planned = (until: number) => BEATS.slice(0, until).reduce((sum, b) => sum + b.seconds, 0);
export const clock = (seconds: number) => `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;
