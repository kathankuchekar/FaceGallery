import { Monitor, Moon, Sun } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useAppearance, load, changeAppearance, defaults } from "./appearanceStore";
import { ZoomControls } from "./ZoomControls";

export function AppearanceWarning() {
  const status = useAppearance(s => s.status);
  if (status !== "failedLoad" && status !== "failedSave") return null;
  return <div role="alert" className="appearance-warning">
    {status === "failedLoad" ? "Appearance settings unavailable." : "Appearance changes unsaved."}
    <Button size="sm" variant="outline" onClick={() => status === "failedLoad" ? load() : changeAppearance({})}>Retry</Button>
  </div>;
}

const themes = [
  ["light","Light",Sun], ["dark","Dark",Moon], ["system","System",Monitor],
] as const;

export function Appearance() {
  const {prefs,status} = useAppearance();
  const disabled = status === "loading" || status === "failedLoad";
  return <section className="catalogue appearance">
    <h2>Theme</h2>
    <div className="themes" role="group" aria-label="Theme">
      {themes.map(([value,label,Icon]) =>
        <button key={value} disabled={disabled} aria-pressed={prefs.theme === value}
          onClick={() => changeAppearance({theme:value})}>
          <Icon size={22}/>{label}
        </button>)}
    </div>
    <small>System follows your Windows appearance as it changes.</small>
    <h2>Thumbnail size</h2>
    <div className="size-options">
      <div>Photos and albums <ZoomControls grid="photos"/></div>
      <div>People and face management <ZoomControls grid="people"/></div>
    </div>
    <small>In a grid, hold Ctrl and scroll or press Ctrl + or Ctrl −. Press Ctrl 0 to reset that grid.</small>
    <div className="controls">
      <Button variant="outline" disabled={disabled} onClick={() => changeAppearance(defaults)}>Reset defaults</Button>
      <small role="status">{status==="saving" ? "Saving…" : status==="loaded" ? "Changes saved automatically" : ""}</small>
    </div>
    <h2>About FaceGallery</h2>
    <small>Version 0.2.3 · CPU recognition with YuNet 2023mar and SFace 2021dec. Photos and face data stay on this computer.</small>
  </section>;
}
