import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

/** Choices that belong to this browser: theme and projector mode. */
type Settings = {
  dark: boolean;
  setDark: (on: boolean) => void;
  projector: boolean;
  setProjector: (on: boolean) => void;
};

const Context = createContext<Settings | null>(null);

export function SettingsProvider({ children }: { children: ReactNode }) {
  // index.html has already set both classes before the first paint, so they are the starting values
  const root = document.documentElement;
  const [dark, setDark] = useState(root.classList.contains("dark"));
  const [projector, setProjector] = useState(root.classList.contains("projector"));

  useEffect(() => {
    root.classList.toggle("dark", dark);
    localStorage.setItem("theme", dark ? "dark" : "light");
  }, [root, dark]);
  useEffect(() => {
    root.classList.toggle("projector", projector);
    localStorage.setItem("projector", projector ? "on" : "off");
  }, [root, projector]);

  return <Context value={{ dark, setDark, projector, setProjector }}>{children}</Context>;
}

export function useSettings() {
  const settings = useContext(Context);
  if (!settings) throw new Error("useSettings must be used inside SettingsProvider");
  return settings;
}
