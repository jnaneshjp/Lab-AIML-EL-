import {
  ChartColumn, ClipboardCheck, Factory, FlaskConical, Gem, History, House, Info, Layers, ScanSearch, Settings,
  type LucideIcon,
} from "lucide-react";

export type NavItem = { path: string; label: string; icon: LucideIcon; phase?: string; about?: string };

/** Every screen, in sidebar order. `phase` marks a screen that is not built yet, `about` says what it will do. */
export const NAV: { group: string; items: NavItem[] }[] = [
  {
    group: "Inspection",
    items: [
      { path: "/", label: "Home", icon: House },
      { path: "/inspect", label: "Inspect", icon: ScanSearch, phase: "U3",
        about: "Check a photo against its design, watch every pipeline stage, and see why the decision was made." },
      { path: "/review", label: "Review queue", icon: ClipboardCheck, phase: "U4",
        about: "Uncertain pieces wait here for a person, who accepts or overrides the decision." },
      { path: "/batch", label: "Batch", icon: Layers, phase: "U4",
        about: "Inspect a whole tray of photos and get one summary." },
      { path: "/history", label: "History", icon: History, phase: "U4",
        about: "Find earlier inspections, and compare a piece before and after rework." },
    ],
  },
  {
    group: "Insight",
    items: [
      { path: "/analytics", label: "Analytics", icon: ChartColumn, phase: "U4",
        about: "Which defects happen most, in which designs and at which stone positions." },
      { path: "/designs", label: "Design library", icon: Gem, phase: "U4",
        about: "Every design with its stone slots, and a wizard to add a new one." },
      { path: "/simulator", label: "Simulator", icon: Factory, phase: "U4",
        about: "A simulated production line that raises an alert when one slot starts to drift." },
      { path: "/research", label: "Research", icon: FlaskConical, phase: "U5",
        about: "Data cleaning, EDA, model choice, metrics and limitations, following the marking rubric." },
    ],
  },
  {
    group: "App",
    items: [
      { path: "/settings", label: "Settings", icon: Settings, phase: "U4",
        about: "Decision policy, appearance and demo data." },
      { path: "/about", label: "About", icon: Info, phase: "U5",
        about: "The team, the guide, the course and the technology used." },
    ],
  },
];
