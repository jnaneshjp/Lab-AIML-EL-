import { useEffect, useRef } from "react";
import { Outlet, useLocation } from "react-router";
import { useTour } from "@/lib/tour";
import { cn } from "@/lib/utils";
import { TopNav } from "./TopNav";

/** The frame around every screen: the bar with the screens, and the screen itself. */
export function AppShell() {
  const { pathname } = useLocation();
  const inTour = useTour().active;
  const main = useRef<HTMLElement>(null);
  const previous = useRef(pathname);

  // After a change of screen, start at the top and move the focus there, so a screen reader announces it.
  useEffect(() => {
    if (previous.current === pathname) return;
    previous.current = pathname;
    window.scrollTo(0, 0);
    main.current?.focus({ preventScroll: true });
  }, [pathname]);

  return (
    <div className="min-h-dvh">
      <a href="#main" className="sr-only z-50 rounded-full bg-accent px-4 py-3 text-on-accent focus:not-sr-only focus:fixed focus:top-2 focus:left-2">
        Skip to content
      </a>
      {!inTour && <TopNav />}
      <main id="main" ref={main} tabIndex={-1} className={cn("mx-auto max-w-[90rem] p-4 outline-none lg:p-8 projector:lg:p-5", inTour && "pb-44 lg:pb-44 projector:lg:pb-40")}>
        <Outlet />
      </main>
    </div>
  );
}
