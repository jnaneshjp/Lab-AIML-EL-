import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MotionConfig } from "motion/react";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, RouterProvider } from "react-router";
import { AppShell } from "./components/AppShell";
import "./index.css";
import { SettingsProvider } from "./lib/settings";
import { NAV } from "./nav";
import { Dashboard } from "./screens/Dashboard";
import { Inspect } from "./screens/Inspect";
import { Opening } from "./screens/Opening";
import { Planned } from "./screens/Planned";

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
