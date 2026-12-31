import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MotionConfig } from "motion/react";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, RouterProvider } from "react-router";
import { AppShell } from "./components/AppShell";
import "./index.css";
import { SettingsProvider } from "./lib/settings";
import { NAV } from "./nav";
import { Analytics } from "./screens/Analytics";
import { Batch } from "./screens/Batch";
import { Dashboard } from "./screens/Dashboard";
import { Designs } from "./screens/Designs";
import { History } from "./screens/History";
import { Inspect } from "./screens/Inspect";
import { NewDesign } from "./screens/NewDesign";
import { Opening } from "./screens/Opening";
import { Planned } from "./screens/Planned";
import { Reinspect } from "./screens/Reinspect";
import { Review } from "./screens/Review";
import { Settings } from "./screens/Settings";
import { Simulator } from "./screens/Simulator";

// networkMode "always": the server is on this computer, so the app must work when the laptop is offline
const queryClient = new QueryClient({
  defaultOptions: { queries: { networkMode: "always", retry: 1, refetchOnWindowFocus: false } },
});

const planned = NAV.flatMap((g) => g.items).filter((item) => item.phase);

const router = createBrowserRouter([
  { path: "/", element: <Opening /> }, // full screen, without the app's bar
  {
    element: <AppShell />,
    children: [
      { path: "/dashboard", element: <Dashboard /> },
      { path: "/inspect", element: <Inspect /> },
      { path: "/review", element: <Review /> },
      { path: "/batch", element: <Batch /> },
      { path: "/history", element: <History /> },
      { path: "/reinspect/:id", element: <Reinspect /> },
      { path: "/analytics", element: <Analytics /> },
      { path: "/designs", element: <Designs /> },
      { path: "/designs/new", element: <NewDesign /> },
      { path: "/simulator", element: <Simulator /> },
      { path: "/settings", element: <Settings /> },
      ...planned.map((s) => ({
        path: s.path,
        element: <Planned key={s.path} title={s.label} about={s.about ?? ""} phase={s.phase} />,
      })),
      { path: "/demo", element: <Planned title="Guided demo" phase="U6" about="A seven-step tour that follows the five-minute talk." /> },
      { path: "*", element: <Planned title="Nothing here" about="This address does not belong to any screen." /> },
    ],
  },
]);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <SettingsProvider>
        {/* "user" turns movement off for people who ask their system for less motion */}
        <MotionConfig reducedMotion="user">
          <RouterProvider router={router} />
        </MotionConfig>
      </SettingsProvider>
    </QueryClientProvider>
  </StrictMode>,
);
