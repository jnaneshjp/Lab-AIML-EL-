import {
  Boxes, Camera, Crosshair, Fingerprint, Gem, Scale, SlidersHorizontal, type LucideIcon,
} from "lucide-react";
import type { Schemas } from "./lib/api";
import { label, percent } from "./lib/utils";

type Inspection = Schemas["Inspection"];
/** One file from results/, read at runtime. Its shape depends on the file, so it is not typed further. */
type File = { file: string; data_source: string; data: any }; // eslint-disable-line @typescript-eslint/no-explicit-any
type Files = Record<string, File | undefined>;

export type Evidence = {
  title: string;
  /** `share` draws a bar from 0 to 1; without it only the text is shown. */
  rows: { name: string; text: string; share?: number; used?: boolean }[];
  note: string;
  file: File;
};

export type Concept = {
  stage: Schemas["Stage"]["name"];
  step: string; // short name in the strip
  icon: LucideIcon;
  idea: string; // the AIML concept
  line: string; // one sentence to say aloud
  how: string;
  why: string;
  rubric: string;
  eda?: string; // the EDA figure whose finding led to this step
  test?: string; // the experiment that will measure it on the test split
  here: (i: Inspection) => string[]; // what it did on this piece, from the live result
  evidence?: (files: Files, designId: string) => Evidence | null;
};

const DATA = "Data cleansing and preprocessing";
const MODEL = "Algorithm selection and model building";
const RESULT = "Evaluation and results";
const n = (x: number, digits = 2) => x.toFixed(digits);
const plural = (count: number, word: string) => `${count} ${word}${count === 1 ? "" : "s"}`;

/** The seven stages in the order the code runs them. The texts explain; every number comes from a file or the result. */
export const CONCEPTS: Concept[] = [
  {
    stage: "quality", step: "Quality", icon: Camera, idea: "Image quality checks", rubric: DATA, eda: "eda_08_glare_blur",
    line: "First check whether the photo can be trusted.",
    how: "The piece is separated from the background. Then blur, brightness and glare are measured on the piece.",
    why: "A bad photo can hide a defect. We flag it and carry the doubt forward, instead of deleting the photo.",
    here: ({ result: r }) => {
      const glare = r.quality_metrics?.glare_frac_piece;
      return [
        r.quality_flags?.length ? `Flagged: ${r.quality_flags.map(label).join(", ").toLowerCase()}.` : "No quality problem was flagged.",
        ...(glare == null ? [] : [`Bright reflections cover ${percent(glare)} of the piece. They are the coloured areas in the picture.`]),
      ];
    },
    evidence: (f) => {
      const file = f.cleaning_standard;
      const step = file?.data.steps.find((s: { check: string }) => s.check.includes("Quality flags"));
      return file && step ? {
        title: "Cleaning our dataset", file,
        rows: [
          { name: "Images flagged", text: `${step.flagged} of ${step.before}`, share: step.flagged / step.before, used: true },
          { name: "Images dropped", text: `${step.dropped}`, share: step.dropped / step.before },
        ],
        note: "Flagged photos stay in the data, because a factory camera takes imperfect photos too.",
      } : null;
    },
  },
  {
    stage: "preprocess", step: "Preprocess", icon: SlidersHorizontal, idea: "Colour and contrast correction", rubric: DATA, eda: "eda_07_colour_cast",
    line: "Remove the colour of the lamp, then bring out the detail.",
    how: "Gray-world balancing removes the colour cast. CLAHE then raises local contrast on the lightness channel only.",
    why: "Stone colours are compared later, so the lamp must not change them. Working on lightness leaves the hue alone.",
    here: () => ["Drag the slider to compare the photo with the corrected image."],
  },
  {
    stage: "detect", step: "Detect", icon: Boxes, idea: "Object detection with transfer learning", rubric: MODEL, eda: "eda_11_box_sizes", test: "E1_detection",
    line: "A neural network finds the stones and the empty seats.",
    how: "YOLO26n was already trained on everyday photos. We fine-tuned it on our jewellery images. It looks once and returns boxes, each with a confidence.",
    why: "The nano size is small enough to train and run on a laptop without a GPU. We trained YOLO11n the same way to compare.",
    here: ({ result: r }) => {
      const conf = r.slots!.flatMap((s) => (s.observed?.source === "detector" && s.observed.cls === "stone" ? [s.observed.confidence!] : []));
      return [
        `Stones found: ${r.found_count} of ${r.expected_count} expected.`,
        ...(conf.length ? [`Lowest confidence of a found stone: ${n(Math.min(...conf))}. Highest: ${n(Math.max(...conf))}.`] : []),
      ];
    },
    evidence: (f) => {
      const a = f.train_detector_yolo26n_standard, b = f.train_detector_yolo11n_standard;
      if (!a || !b) return null;
      const row = (name: string, file: File, used: boolean) => {
        const map = file.data.final_val_metrics["metrics/mAP50(B)"];
        return { name, text: n(map), share: map, used };
      };
      return {
        title: "mAP50 on validation, higher is better", file: a,
        rows: [row("YOLO26n (used)", a, true), row("YOLO11n", b, false)],
        note: "Close after a short CPU training. The average covers all four classes, and the rare ones, scratches and bent prongs, pull it down.",
      };
    },
  },
  {
    stage: "register", step: "Align", icon: Crosshair, idea: "Image registration", rubric: MODEL, eda: "eda_22_view_angle",
    line: "Lay the design drawing over the photo, so every seat has a name.",
    how: "Two methods propose an alignment: one from the outline and surface (AKAZE and ECC), one from the stone positions (RANSAC and ICP). The best fit is kept.",
    why: "This makes the system design-aware. Without it we could count stones, but not say which seat is empty.",
    here: ({ result: { registration: g, slots } }) => g?.H ? [
      `The design outline overlaps the metal by ${percent(g.silhouette_iou)}.`,
      `${g.n_matched} of ${slots!.length} seats have a stone or an empty seat in the expected place.`,
    ] : ["No reliable alignment was found, so the piece goes to a person."],
    evidence: (f) => {
      const file = f.registration_eval_standard_val;
      const names: Record<string, string> = { A: "Outline and surface only", B: "Stone positions only", auto: "Best of both (used)" };
      return file ? {
        title: "Failed alignments on validation, lower is better", file,
        rows: file.data.overall.map((o: { strategy: string; failure_rate: number }) => ({
          name: names[o.strategy], text: percent(o.failure_rate), share: o.failure_rate, used: o.strategy === "auto",
        })),
        note: "Letting both methods compete fails less often than either one alone.",
      } : null;
    },
  },
  {
    stage: "anomaly", step: "Anomaly", icon: Fingerprint, idea: "One-class learning with PatchCore", rubric: MODEL, eda: "eda_03_defect_types", test: "E5_anomaly",
    line: "Learn what good metal looks like, and flag what looks different.",
    how: "A pretrained ResNet-18 turns small patches into features. Each patch is compared with its nearest neighbour in a memory of good pieces.",
    why: "Surface damage is rare and never looks the same twice, so there is little to train a classifier on. This needs only good pieces.",
    here: ({ result: r, anomaly_threshold: t }) => {
      if (r.anomaly_score == null) return ["This stage did not run on this piece."];
      const regions = r.defects!.filter((d) => d.type === "surface_anomaly").length;
      return [
        `Anomaly score ${n(r.anomaly_score)}${t == null ? "" : `, alarm level ${n(t)}`}.`,
        regions ? `${plural(regions, "area")} reported as unusual metal.`
          : t != null && r.anomaly_score > t ? "No separate metal defect: any marked area belongs to a stone problem or is too small."
            : "Nothing unusual on the metal.",
        "The stronger the pink, the closer that spot is to the alarm level.",
      ];
    },
    evidence: (f, design) => {
      const file = f.train_anomaly_standard;
      const d = file?.data.per_design[design];
      return file && d ? {
        title: `Memory for ${design}`, file,
        rows: [
          { name: "Good photos learned from", text: `${d.n_train_good}` },
          { name: "Patches seen", text: `${d.n_patches}` },
          { name: "Patches kept", text: `${d.bank_size}` },
        ],
        note: "A coreset keeps a small, varied subset of the patches, so the search stays fast on a CPU.",
      } : null;
    },
  },
  {
    stage: "verify", step: "Verify", icon: Gem, idea: "Classifier fusion at every seat", rubric: MODEL, eda: "eda_13_features_by_status", test: "E4_stage2",
    line: "Compare every stone with its own place in the design.",
    how: "Hungarian matching pairs stones with seats, one to one. Gradient boosting on measured position, size and colour is then combined with a small CNN that looks at the crop.",
    why: "Two different views of one stone catch more than either alone. When they disagree, the seat is marked uncertain.",
    here: ({ result: r }) => {
      const bad = r.slots!.filter((s) => s.status !== "ok" && !s.uncertain).length;
      const doubt = r.slots!.filter((s) => s.uncertain);
      return [
        `${plural(r.slots!.length, "seat")} checked: ${bad} with a clear problem, ${doubt.length} uncertain.`,
        ...doubt.slice(0, 1).flatMap((s) => {
          const top = Object.entries(s.stage2_probs ?? {}).sort((a, b) => b[1] - a[1])[0];
          return top ? [`At ${s.slot_id} the classifier says "${label(top[0]).toLowerCase()}" with probability ${n(top[1])}.`] : [];
        }),
      ];
    },
    evidence: (f) => {
      const file = f.train_stage2_standard;
      if (!file) return null;
      const names: Record<string, string> = { logreg: "Logistic regression", svm_rbf: "SVM (RBF)", random_forest: "Random forest", hist_gb: "Gradient boosting" };
      const rows = [
        ...Object.entries(names).map(([k, name]) => ({ name, value: file.data.classical[k].val.macro_f1 as number })),
        { name: "MobileNetV3 (CNN)", value: file.data.cnn.val.macro_f1 as number },
        { name: "Fusion of both (used)", value: file.data.fusion.val.macro_f1 as number },
      ].sort((a, b) => a.value - b.value);
      return {
        title: "Macro-F1 on validation, higher is better", file,
        rows: rows.map((r) => ({ name: r.name, text: n(r.value), share: r.value, used: r.name.includes("used") })),
        note: "Macro-F1 counts every class equally. Accuracy would look good even for a model that always says \"ok\".",
      };
    },
  },
  {
    stage: "decide", step: "Decide", icon: Scale, idea: "Decide twice, then ask a person if needed", rubric: RESULT, eda: "eda_04_decision_mix", test: "E6_decisions",
    line: "The machine decides alone only when the doubt does not matter.",
    how: "Each defect gets a severity from its type, the stone's role and its place. The rules run twice: once counting the uncertain findings, once ignoring them.",
    why: "If both answers agree, the doubt is harmless. If they differ, the piece goes to a person instead of being guessed.",
    here: ({ result: r }) => {
      const { decision_if_defect: a, decision_if_not_defect: b, triggers } = r.uncertainty!;
      return [
        `Quality score ${Math.round(r.quality_score)} of 100.`,
        triggers?.length ? "A check on the whole photo failed, so a person must look." : a === b ? `Both answers are ${a}.` : `The two answers differ: ${a} and ${b}.`,
      ];
    },
    evidence: (f) => {
      const file = f.calibration_val;
      return file ? {
        title: "Decisions on validation, lower is better", file,
        rows: [
          { name: "Defective pieces passed", text: percent(file.data.chosen.escape_rate), share: file.data.chosen.escape_rate },
          { name: "Good pieces rejected", text: percent(file.data.chosen.false_reject_rate), share: file.data.chosen.false_reject_rate },
          { name: "Sent to a person", text: percent(file.data.chosen.review_rate), share: file.data.chosen.review_rate },
        ],
        note: `Our target was at most ${percent(file.data.escape_target)} defective pieces passed. ${file.data.chosen.escape_rate > file.data.escape_target ? "We have not reached it yet, and we say so." : "It is reached."}`,
      } : null;
    },
  },
];
