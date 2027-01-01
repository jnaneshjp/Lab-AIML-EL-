import { ChevronDown, Menu, Moon, Presentation, Sun, X } from "lucide-react";
import { Dialog, DropdownMenu } from "radix-ui";
import { useState } from "react";
import { Link, NavLink, useLocation } from "react-router";
import { useSettings } from "@/lib/settings";
import { cn } from "@/lib/utils";
import { NAV } from "@/nav";
import { Button } from "./ui/button";

const SCREENS = NAV.flatMap((g) => g.items);
const MAIN = SCREENS.filter((s) => s.main);
const MORE = SCREENS.filter((s) => !s.main);

export function Logo() {
  return (
    <Link to="/" className="flex shrink-0 items-center gap-2.5" aria-label="JewelInspect, opening page">
      <img src="/favicon.svg" alt="" className="size-9" />
      <span className="font-heading text-lg font-bold tracking-tight" style={{ fontStretch: "112%" }}>JewelInspect</span>
    </Link>
  );
}

const pill = "flex h-10 items-center gap-1.5 rounded-full px-4 projector:px-2.5 font-medium whitespace-nowrap transition-colors duration-200";

/** One bar for the whole app: the screens of the talk are always visible, the rest is under "More". */
export function TopNav() {
  const { dark, setDark, projector, setProjector } = useSettings();
  const { pathname } = useLocation();
  const inMore = MORE.find((s) => s.path === pathname);
  return (
    <header className="sticky top-0 z-20 border-b bg-background">
      <div className="mx-auto flex h-16 max-w-[90rem] items-center gap-4 projector:gap-2 px-4 lg:px-8">
        <MobileMenu />
        <Logo />
        <nav aria-label="Screens" className="mx-auto hidden items-center gap-1 projector:gap-0 lg:flex projector:lg:hidden projector:xl:flex">
          {MAIN.map(({ path, label }) => (
            <NavLink key={path} to={path} className={({ isActive }) => cn(pill, isActive ? "bg-foreground text-background" : "hover:bg-muted")}>
              {label}
            </NavLink>
          ))}
          <DropdownMenu.Root>
            <DropdownMenu.Trigger className={cn(pill, inMore ? "bg-foreground text-background" : "hover:bg-muted")}>
              {inMore?.label ?? "More"} <ChevronDown aria-hidden className="size-4" />
            </DropdownMenu.Trigger>
            <DropdownMenu.Portal>
              <DropdownMenu.Content align="end" sideOffset={8} className="z-30 min-w-52 rounded-2xl border bg-background p-2 shadow-xl">
                {MORE.map(({ path, label, icon: Icon }) => (
                  <DropdownMenu.Item key={path} asChild>
                    <Link to={path} className="flex h-11 items-center gap-3 rounded-xl px-3 outline-none data-highlighted:bg-muted">
                      <Icon aria-hidden className="size-5 text-accent" /> {label}
                    </Link>
                  </DropdownMenu.Item>
                ))}
              </DropdownMenu.Content>
            </DropdownMenu.Portal>
          </DropdownMenu.Root>
        </nav>
        <div className="flex items-center gap-1 max-lg:ml-auto projector:ml-auto projector:xl:ml-0">
          <Button variant="quiet" size="icon" aria-label="Projector mode" title="Projector mode: larger text and higher contrast"
            aria-pressed={projector} className="aria-pressed:bg-accent aria-pressed:text-on-accent" onClick={() => setProjector(!projector)}>
            <Presentation aria-hidden />
          </Button>
          <Button variant="quiet" size="icon" onClick={() => setDark(!dark)} aria-label={dark ? "Use light theme" : "Use dark theme"}>
            {dark ? <Sun aria-hidden /> : <Moon aria-hidden />}
          </Button>
        </div>
      </div>
    </header>
  );
}

/** On narrow windows every screen is in one menu. Radix handles focus, Escape and clicks outside. */
function MobileMenu() {
  const [open, setOpen] = useState(false);
  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Trigger asChild>
        <Button variant="quiet" size="icon" aria-label="Open menu" className="lg:hidden projector:lg:inline-flex projector:xl:hidden"><Menu aria-hidden /></Button>
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-black/60" />
        <Dialog.Content aria-describedby={undefined} className="fixed inset-y-0 left-0 z-50 w-72 max-w-[85vw] overflow-y-auto bg-background p-4">
          <Dialog.Title className="sr-only">Menu</Dialog.Title>
          <div className="mb-4 flex items-center justify-between">
            <Logo />
            <Dialog.Close asChild><Button variant="quiet" size="icon" aria-label="Close menu"><X aria-hidden /></Button></Dialog.Close>
          </div>
          <nav aria-label="Screens" className="space-y-1">
            {SCREENS.map(({ path, label, icon: Icon }) => (
              <NavLink key={path} to={path} onClick={() => setOpen(false)}
                className={({ isActive }) => cn("flex h-11 items-center gap-3 rounded-xl px-3 font-medium", isActive ? "bg-foreground text-background" : "hover:bg-muted")}>
                <Icon aria-hidden className="size-5" /> {label}
              </NavLink>
            ))}
          </nav>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
