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
      { path: "/review", label: "Review queue", icon: ClipboardCheck, main: true },
      { path: "/batch", label: "Batch", icon: Layers, main: true },
      { path: "/history", label: "History", icon: History },
    ],
  },
  {
    group: "Insight",
    items: [
      { path: "/analytics", label: "Analytics", icon: ChartColumn, main: true },
      { path: "/designs", label: "Design library", icon: Gem },
      { path: "/simulator", label: "Simulator", icon: Factory },
      { path: "/research", label: "Research", icon: FlaskConical, main: true, phase: "U5",
        about: "Data cleaning, EDA, model choice, metrics and limitations, following the marking rubric." },
    ],
  },
  {
    group: "App",
    items: [
      { path: "/settings", label: "Settings", icon: Settings },
      { path: "/about", label: "About", icon: Info, phase: "U5",
        about: "The team, the guide, the course and the technology used." },
    ],
  },
];
