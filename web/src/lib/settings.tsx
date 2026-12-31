import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

/** Choices that belong to this browser: theme, projector mode and the design being worked on. */
type Settings = {
  dark: boolean;
  setDark: (on: boolean) => void;
  projector: boolean;
  setProjector: (on: boolean) => void;
  designId: string;
  setDesignId: (id: string) => void;
};

const Context = createContext<Settings | null>(null);

export function SettingsProvider({ children }: { children: ReactNode }) {
  // index.html has already set both classes before the first paint, so they are the starting values
  const root = document.documentElement;
  const [dark, setDark] = useState(root.classList.contains("dark"));
  const [projector, setProjector] = useState(root.classList.contains("projector"));
  const [designId, setDesignId] = useState(localStorage.getItem("design") ?? "HALO-01");

  useEffect(() => {
    root.classList.toggle("dark", dark);
    localStorage.setItem("theme", dark ? "dark" : "light");
  }, [root, dark]);
  useEffect(() => {
    root.classList.toggle("projector", projector);
    localStorage.setItem("projector", projector ? "on" : "off");
  }, [root, projector]);
  useEffect(() => localStorage.setItem("design", designId), [designId]);

  return <Context value={{ dark, setDark, projector, setProjector, designId, setDesignId }}>{children}</Context>;
}

export function useSettings() {
  const settings = useContext(Context);
  if (!settings) throw new Error("useSettings must be used inside SettingsProvider");
  return settings;
}
