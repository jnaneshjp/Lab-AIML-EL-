import type { Schemas } from "./api";

type Defect = Schemas["Defect"];
type Slot = Schemas["SlotVerdict"];
type Status = Slot["status"];

/** Short code, words and colour of each slot state. The code is drawn on the photo, so colour is never alone. */
export const STATUS: Record<Status, { code: string; words: string }> = {
  ok: { code: "OK", words: "In place" },
  missing: { code: "MISS", words: "Missing stone" },
  misaligned: { code: "OFF", words: "Out of position" },
  wrong_stone: { code: "WRONG", words: "Wrong stone" },
  tilted: { code: "TILT", words: "Tilted stone" },
  prong_defect: { code: "PRONG", words: "Damaged prong" },
  unverified: { code: "?", words: "Could not be checked" },
};

/** An uncertain slot is always shown as uncertain, whatever status it leans to. */
export function slotLook(slot: Slot) {
  if (!slot.uncertain) return { ...STATUS[slot.status], colour: `var(--slot-${slot.status})` };
  const doubt = slot.uncertain_alt_status ?? slot.status;
  return { code: "?", words: `Uncertain: ${STATUS[doubt].words.toLowerCase()}?`, colour: "var(--slot-uncertain)" };
}

const SAYS: Record<Defect["type"], [certain: string, uncertain: string]> = {
  missing_stone: ["is missing", "may be missing"],
  misaligned_stone: ["is out of position", "may be out of position"],
  wrong_stone: ["does not match the design", "may not match the design"],
  tilted_stone: ["is tilted", "may be tilted"],
  prong_defect: ["has a damaged prong", "may have a damaged prong"],
  scratch: ["Scratch on the metal", "Possible scratch on the metal"],
  surface_anomaly: ["Unusual area on the metal", "Possible unusual area on the metal"],
};

/** "Centre stone C01 is missing" */
export function defectSentence(d: Defect) {
  const says = SAYS[d.type][d.uncertain ? 1 : 0];
  if (d.type === "scratch" || d.type === "surface_anomaly") return says;
  const role = d.role ? `${d.role[0].toUpperCase()}${d.role.slice(1)} stone` : "Stone";
  return `${role} ${d.slot_id ?? ""} ${says}`;
}

/** The headline under the decision, and the rule behind it. It repeats the order of the rules in inspect/decision.py. */
export function explain(r: Schemas["InspectionResult"]): { headline: string; rule: string } {
  const defects = r.defects ?? [];
  const certain = defects.filter((d) => !d.uncertain);
  const doubts = defects.filter((d) => d.uncertain);
  const u = r.uncertainty!;
  if (r.decision === "REVIEW") {
    return u.triggers?.length
      ? { headline: "This result cannot be trusted, so a person must look", rule: "A failed check on the whole photo always sends the piece to a person." }
      : { headline: doubts.length === 1 ? `${defectSentence(doubts[0])}. A person should look` : `${doubts.length} uncertain findings. A person should look`,
          rule: "The decision would change if the doubt were real, so the machine does not guess." };
  }
  if (r.decision === "PASS") {
    return { headline: certain.length ? "Only minor findings" : "Every stone is in place",
      rule: "No major or critical defect, and the quality score is high enough." };
  }
  const worst = [...certain].sort((a, b) => b.severity - a.severity)[0];
  const more = certain.length - 1;
  return {
    headline: worst ? `${defectSentence(worst)}${more > 0 ? `, and ${more} more ${more === 1 ? "finding" : "findings"}` : ""}` : "The quality score is too low",
    rule: r.decision === "REWORK" ? "One major or critical defect is enough to send a piece to rework."
      : `Rule that applied: ${r.decision_reasons?.[0] ?? "too many critical defects"}.`,
  };
}
