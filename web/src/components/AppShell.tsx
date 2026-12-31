import { useEffect, useRef } from "react";
import { Outlet, useLocation } from "react-router";
import { Logo, SidebarNav } from "./Sidebar";
import { TopBar } from "./TopBar";

/** The frame around every screen: sidebar, top bar and the screen itself. */
export function AppShell() {
  const { pathname } = useLocation();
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
    <div className="min-h-dvh lg:grid lg:grid-cols-[15rem_minmax(0,1fr)] projector:lg:grid-cols-[13rem_minmax(0,1fr)]">
      <a href="#main" className="sr-only z-50 rounded-lg bg-gold px-4 py-3 text-on-gold focus:not-sr-only focus:fixed focus:top-2 focus:left-2">
        Skip to content
      </a>
      <aside className="dark sticky top-0 h-dvh overflow-y-auto border-r bg-background px-3 py-4 max-lg:hidden projector:py-2">
        <div className="mb-6 px-2 projector:mb-2">
          <Logo />
        </div>
        <SidebarNav />
      </aside>
      <div className="min-w-0">
        <TopBar />
        <main id="main" ref={main} tabIndex={-1} className="mx-auto max-w-7xl p-4 outline-none lg:p-8 projector:lg:p-5">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
