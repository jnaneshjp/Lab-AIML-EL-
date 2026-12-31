import { NavLink } from "react-router";
import { cn } from "@/lib/utils";
import { NAV } from "@/nav";

export function Logo() {
  return (
    <div className="flex items-center gap-3">
      <img src="/favicon.svg" alt="" className="size-9" />
      <span className="font-heading text-2xl font-semibold">JewelInspect</span>
    </div>
  );
}

/** The list of screens. It is used twice: fixed on the left, and inside the menu on narrow windows. */
export function SidebarNav({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <nav aria-label="Screens" className="space-y-5 projector:space-y-2">
      {NAV.map(({ group, items }) => (
        <div key={group}>
          <p className="mb-1 px-3 text-sm text-muted-foreground projector:hidden">{group}</p>
          <ul className="space-y-0.5">
            {items.map(({ path, label, icon: Icon }) => (
              <li key={path}>
                <NavLink
                  to={path}
                  end={path === "/"}
                  onClick={onNavigate}
                  className={({ isActive }) =>
                    cn(
                      "flex h-10 items-center gap-3 rounded-lg border-l-3 border-transparent px-3 transition-colors duration-200 hover:bg-muted",
                      isActive && "border-gold bg-linear-to-r from-gold/20 to-transparent font-semibold text-gold hover:bg-transparent",
                    )
                  }
                >
                  <Icon aria-hidden className="size-5 shrink-0" />
                  {label}
                </NavLink>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </nav>
  );
}
