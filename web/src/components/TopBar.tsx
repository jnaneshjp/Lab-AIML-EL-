import { Menu, Moon, Presentation, Sun, X } from "lucide-react";
import { Dialog } from "radix-ui";
import { useState } from "react";
import { useAnalytics, useDesigns } from "@/lib/api";
import { useSettings } from "@/lib/settings";
import { SourceBadge } from "./badges";
import { Logo, SidebarNav } from "./Sidebar";
import { Button } from "./ui/button";

/** On narrow windows the sidebar becomes a menu. Radix handles focus, Escape and clicks outside. */
function MobileMenu() {
  const [open, setOpen] = useState(false);
  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Trigger asChild>
        <Button variant="quiet" size="icon" aria-label="Open menu" className="lg:hidden">
          <Menu aria-hidden />
        </Button>
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-black/60" />
        <Dialog.Content
          aria-describedby={undefined}
          className="fixed inset-y-0 left-0 z-50 w-72 max-w-[85vw] dark overflow-y-auto border-r bg-background p-4"
        >
          <Dialog.Title className="sr-only">Menu</Dialog.Title>
          <div className="mb-6 flex items-center justify-between">
            <Logo />
            <Dialog.Close asChild>
              <Button variant="quiet" size="icon" aria-label="Close menu">
                <X aria-hidden />
              </Button>
            </Dialog.Close>
          </div>
          <SidebarNav onNavigate={() => setOpen(false)} />
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

export function TopBar() {
  const { dark, setDark, projector, setProjector, designId, setDesignId } = useSettings();
  const designs = useDesigns();
  const analytics = useAnalytics(); // not /api/health: that one waits for the models to load

  return (
    <header className="sticky top-0 z-20 flex h-16 items-center gap-2 border-b bg-card px-4 lg:px-6">
      <MobileMenu />
      <label className="flex min-w-0 items-center gap-2">
        <span className="text-sm text-muted-foreground max-sm:sr-only">Design</span>
        <select
          value={designId}
          onChange={(e) => setDesignId(e.target.value)}
          className="h-11 min-w-0 rounded-lg border border-control bg-card px-3 font-medium"
        >
          {designs.data?.map((d) => (
            <option key={d.design_id} value={d.design_id}>
              {d.design_id}
            </option>
          )) ?? <option>{designId}</option>}
        </select>
      </label>
      <div className="ml-auto flex items-center gap-2">
        <span className="flex items-center gap-2 text-sm text-muted-foreground max-md:hidden">
          <span className="max-xl:sr-only">Saved data</span>
          <SourceBadge sources={analytics.data?.data_sources ?? []} />
        </span>
        <Button variant="quiet" aria-pressed={projector} onClick={() => setProjector(!projector)}
          className="aria-pressed:bg-muted max-sm:w-11 max-sm:px-0" title="Larger text and higher contrast">
          <Presentation aria-hidden />
          <span className="max-sm:sr-only">Projector</span>
        </Button>
        <Button variant="quiet" size="icon" onClick={() => setDark(!dark)}
          aria-label={dark ? "Use light theme" : "Use dark theme"}>
          {dark ? <Sun aria-hidden /> : <Moon aria-hidden />}
        </Button>
      </div>
    </header>
  );
}
