import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MotionConfig } from "motion/react";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, Outlet, RouterProvider } from "react-router";
import { AppShell } from "./components/AppShell";
import { TourBar } from "./components/TourBar";
import "./index.css";
import { SettingsProvider } from "./lib/settings";
import { SimulationProvider } from "./lib/simulation";
import { TourProvider } from "./lib/tour";
import { About } from "./screens/About";
import { Analytics } from "./screens/Analytics";
import { Batch } from "./screens/Batch";
import { Dashboard } from "./screens/Dashboard";
import { Demo } from "./screens/Demo";
import { Designs } from "./screens/Designs";
import { History } from "./screens/History";
import { Inspect } from "./screens/Inspect";
import { NewDesign } from "./screens/NewDesign";
import { Opening } from "./screens/Opening";
import { NotFound } from "./screens/NotFound";
import { Presenter } from "./screens/Presenter";
import { Reinspect } from "./screens/Reinspect";
import { Research } from "./screens/Research";
import { Review } from "./screens/Review";
import { Settings } from "./screens/Settings";
import { Simulator } from "./screens/Simulator";

// networkMode "always": the server is on this computer, so the app must work when the laptop is offline
const queryClient = new QueryClient({
  defaultOptions: { queries: { networkMode: "always", retry: 1, refetchOnWindowFocus: false } },
});

/** The demo and the production line stand above the screens, so they go on when the screen changes. */
function Root() {
  return <SimulationProvider><TourProvider><Outlet /><TourBar /></TourProvider></SimulationProvider>;
}

const router = createBrowserRouter([
  { path: "/presenter", element: <Presenter /> }, // the speaker's own window; it only follows the demo
  {
    element: <Root />,
    children: [
      { path: "/", element: <Opening /> }, // full screen, without the app's bar
      { path: "/demo", element: <Demo /> },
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
          { path: "/research", element: <Research /> },
          { path: "/about", element: <About /> },
          { path: "*", element: <NotFound /> },
        ],
      },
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
