import { useEffect, useLayoutEffect } from "react";
import { create } from "zustand";
import { request } from "./Catalogue";

export type Grid = "people" | "photos";
type Preferences = Record<Grid, number> & {theme: "light" | "dark" | "system"};
export const defaults: Preferences = {theme:"light", people:100, photos:100};
type State = {
  prefs: Preferences;
  status: "loading" | "loaded" | "saving" | "failedLoad" | "failedSave";
};

export const useAppearance = create<State>(() => ({prefs:defaults, status:"loading"}));
let loading = false;

export async function load() {
  if (loading) return;
  loading = true;
  useAppearance.setState({status:"loading"});
  try {
    const prefs = await request<Preferences>({kind:"appearance"});
    useAppearance.setState({prefs, status:"loaded"});
  } catch {
    useAppearance.setState({status:"failedLoad"});
  } finally {
    loading = false;
  }
}

// While a write is in flight, collapse slider movements into the latest value.
export async function changeAppearance(patch: Partial<Preferences>) {
  const {prefs, status} = useAppearance.getState();
  if (status === "loading" || status === "failedLoad") return;
  useAppearance.setState({prefs:{...prefs,...patch}, status:"saving"});
  if (status === "saving") return;
  try {
    let snapshot;
    do {
      snapshot = useAppearance.getState().prefs;
      await request({kind:"set_appearance", payload:snapshot});
    } while (snapshot !== useAppearance.getState().prefs);
    useAppearance.setState({status:"loaded"});
  } catch {
    useAppearance.setState({status:"failedSave"});
  }
}

export function useTheme() {
  const theme = useAppearance(s => s.prefs.theme);
  useEffect(() => { void load(); }, []);
  useLayoutEffect(() => {
    const system = window.matchMedia("(prefers-color-scheme: dark)");
    const apply = () => document.documentElement.classList.toggle("dark",
      theme === "dark" || (theme === "system" && system.matches));
    apply();
    system.addEventListener("change",apply);
    return () => system.removeEventListener("change",apply);
  },[theme]);
}
