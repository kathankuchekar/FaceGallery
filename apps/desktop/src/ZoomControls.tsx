import { useEffect, useLayoutEffect, useRef } from "react";
import { Minus, Plus } from "lucide-react";
import { changeAppearance, useAppearance, type Grid } from "./appearanceStore";

function update(grid:Grid, delta:number) {
  const current = useAppearance.getState().prefs[grid];
  const next = delta === 0 ? 100 : Math.max(50, Math.min(200, current + delta));
  if (next !== current) void changeAppearance({[grid]:next});
}

// Only one grid is active at a time. Keep browser zoom out of the gallery.
export function useGridZoom(grid:Grid, active=true) {
  const value = useAppearance(s => s.prefs[grid]);
  useEffect(() => {
    if (!active) return;
    const modal = () => document.querySelector('[role="dialog"],[role="menu"]');
    const key = (e: KeyboardEvent) => {
      if (!e.ctrlKey || e.altKey || e.metaKey || modal()) return;
      if (e.target instanceof HTMLElement && e.target.closest('input:not([type="range"],[type="checkbox"]),textarea,[contenteditable=true]')) return;
      if (["+", "=", "-", "0"].includes(e.key)) {
        e.preventDefault();
        update(grid, e.key === "0" ? 0 : e.key === "-" ? -10 : 10);
      }
    };
    let accumulated = 0, last = 0;
    const wheel = (e: WheelEvent) => {
      if (!e.ctrlKey || modal()) return;
      e.preventDefault();
      if (e.timeStamp-last > 200 || accumulated*e.deltaY < 0) accumulated = 0;
      last = e.timeStamp;
      accumulated += e.deltaY * (e.deltaMode ? 40 : 1);
      if (Math.abs(accumulated) >= 30) {
        update(grid, accumulated < 0 ? 10 : -10);
        accumulated = 0;
      }
    };
    window.addEventListener("keydown",key,true);
    window.addEventListener("wheel",wheel,{passive:false,capture:true});
    return () => {
      window.removeEventListener("keydown",key,true);
      window.removeEventListener("wheel",wheel,true);
    };
  },[grid,active]);
  return value;
}

// Keep a visible card in view when the CSS grid reflows.
export function useCardAnchor(zoom:number, visible=true) {
  const ref = useRef<HTMLDivElement>(null);
  const anchor = useRef<{id:string; top:number} | null>(null);
  useLayoutEffect(() => {
    const root = ref.current;
    if (!root) return;
    const old = anchor.current;
    const card = old && root.querySelector<HTMLElement>('[data-card="'+old.id+'"]');
    if (old && card && window.scrollY > 0) window.scrollBy(0,card.getBoundingClientRect().top-old.top);
    const track = () => {
      const current = Array.from(root.children).find(el => el.getBoundingClientRect().bottom > 0) as HTMLElement | undefined;
      anchor.current = current?.dataset.card ? {id:current.dataset.card,top:current.getBoundingClientRect().top} : null;
    };
    track();
    window.addEventListener("scroll",track,{passive:true});
    return () => window.removeEventListener("scroll",track);
  },[zoom,visible]);
  return ref;
}

export function ZoomControls({grid}:{grid:Grid}) {
  const value = useAppearance(s => s.prefs[grid]);
  const disabled = useAppearance(s => s.status === "loading" || s.status === "failedLoad");
  const label = grid === "photos" ? "Photo size" : "Portrait size";
  return <div className="zoom" role="group" aria-label={label}>
    <button type="button" title="Zoom out (Ctrl −)" aria-label="Zoom out" disabled={disabled || value===50}
      onClick={() => update(grid,-10)}><Minus size={16}/></button>
    <input type="range" aria-label={label} aria-valuetext={value+"%"} min={50} max={200} step={10}
      value={value} disabled={disabled} onChange={e=>changeAppearance({[grid]:e.currentTarget.valueAsNumber})}/>
    <button type="button" title="Zoom in (Ctrl +)" aria-label="Zoom in" disabled={disabled || value===200}
      onClick={() => update(grid,10)}><Plus size={16}/></button>
    <button type="button" className="percentage" title="Reset zoom (Ctrl 0)" aria-label={"Reset "+label.toLowerCase()+", currently "+value+"%"}
      disabled={disabled} onClick={() => update(grid,0)}>{value}%</button>
  </div>;
}
