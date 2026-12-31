import {
  ChartColumn, ClipboardCheck, Factory, FlaskConical, Gem, History, LayoutDashboard, Info, Layers, ScanSearch, Settings,
  type LucideIcon,
} from "lucide-react";

export type NavItem = { path: string; label: string; icon: LucideIcon; main?: boolean; phase?: string; about?: string };

/** Every screen, in the order of the menu. `main` screens are always visible in the bar, the others are under "More".
 *  `phase` marks a screen that is not built yet, `about` says what it will do. */
export const NAV: { group: string; items: NavItem[] }[] = [
  {
    group: "Inspection",
    items: [
      { path: "/dashboard", label: "Dashboard", icon: LayoutDashboard, main: true },
      { path: "/inspect", label: "Inspect", icon: ScanSearch, main: true },
      { path: "/review", label: "Review queue", icon: ClipboardCheck, main: true, phase: "U4",
        about: "Uncertain pieces wait here for a person, who accepts or overrides the decision." },
      { path: "/batch", label: "Batch", icon: Layers, main: true, phase: "U4",
        about: "Inspect a whole tray of photos and get one summary." },
      { path: "/history", label: "History", icon: History, phase: "U4",
        about: "Find earlier inspections, and compare a piece before and after rework." },
    ],
  },
  {
    group: "Insight",
    items: [
      { path: "/analytics", label: "Analytics", icon: ChartColumn, main: true, phase: "U4",
        about: "Which defects happen most, in which designs and at which stone positions." },
      { path: "/designs", label: "Design library", icon: Gem, phase: "U4",
        about: "Every design with its stone slots, and a wizard to add a new one." },
      { path: "/simulator", label: "Simulator", icon: Factory, phase: "U4",
        about: "A simulated production line that raises an alert when one slot starts to drift." },
      { path: "/research", label: "Research", icon: FlaskConical, main: true, phase: "U5",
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
