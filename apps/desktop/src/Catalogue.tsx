import { useState } from "react";
import { StorageMove, type MoveInfo } from "./StorageMove";
import { invoke } from "@tauri-apps/api/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";

type Action =
  | { kind: "appearance" }
  | { kind: "set_appearance"; payload: Record<string, unknown> }
  | { kind: "cache_limit"; mib: number }
  | { kind: "thumbnail" | "faces" | "inspect"; id: number }
  | { kind: "detect"; id: number; force: boolean }
  | { kind: "embed"; id: number; run: number }
  | { kind: "alignment"; id: number; face: number }
  | { kind: "enable_detection" }
  | { kind: "original"; id: number; operation: "copy" | "open" | "reveal" }
  | { kind: "sources" | "add_source" | "storage" | "backup" | "relocate" | "clear_cache" | "cache_location" }
  | { kind: "rescan" | "remove"; id: number }
  | { kind: "people"; page: number; all: boolean; review: boolean }
  | { kind: "face_preview"; id: number }
  | { kind: "manage"; payload: Record<string, unknown> }
  | { kind: "find_people" }
  | { kind: "storage_pick" }
  | { kind: "storage_change"; payload: Record<string,unknown> }
  | { kind: "index_status" }
  | { kind: "index_control"; payload: Record<string,unknown> }
  | { kind: "minimum"; value: number }
  | { kind: "decide"; id: number; decision: "same" | "different" | "skip" }
  | { kind: "photos"; page: number; person?: number };
type Source = { id: number; display_name: string; path: string; scan_status: string;
  last_scanned_at: string | null; processed: number; changed: number };
export type Photo = { face_count: number | null; revision: string; id: number; name: string; width: number | null; height: number | null;
  format: string | null; available: number; size: number; status: string };
type Location = { name: string; path: string; bytes: number | null; free: number | null };

export function request<T>(action: Action): Promise<T> {
  return invoke<T>("catalogue_action", { action });
}

export function bytes(value: number | null) {
  if (value === null) return "Unavailable";
  if (value < 1024) return value + " B";
  if (value < 1048576) return (value / 1024).toFixed(1) + " KiB";
  if (value < 1073741824) return (value / 1048576).toFixed(1) + " MiB";
  return (value / 1073741824).toFixed(1) + " GiB";
}

function useAction() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (action: Action) => request<{ name?: string; data?: string; message?: string } | null>(action),
    onSuccess: () => client.invalidateQueries({queryKey: ["catalogue"]}),
  });
}

export function SourceFolders({ indexing = false }: { indexing?: boolean }) {
  const query = useQuery({queryKey: ["catalogue", "sources"], queryFn: () => request<Source[]>({kind: "sources"}),
    refetchInterval: data => data.state.data?.some(s => ["queued","scanning"].includes(s.scan_status)) ? 1000 : false});
  const action = useAction();
  const [confirmId, setConfirmId] = useState<number | null>(null);
  return <section className="catalogue">
    {!indexing && <Button disabled={action.isPending} onClick={() => action.mutate({kind:"add_source"})}>Add Folder</Button>}
    {(action.error || query.error) && <p role="alert">{String(action.error || query.error)}</p>}
    {query.isPending && <p role="status">Loading folders…</p>}
    {query.data?.length === 0 && <p>{indexing ? "No indexing jobs." : "Choose a source folder to index its photos."}</p>}
    {query.data?.map(s => <article key={s.id}>
      <h2>{s.display_name}</h2><p className="path">{s.path}</p>
      <p>{s.scan_status} · {s.processed ?? 0} checked · {s.changed ?? 0} new or changed</p>
      {s.last_scanned_at && <small>Last completed {s.last_scanned_at} UTC</small>}
      {!indexing && <div className="controls">
        <Button variant="outline" disabled={action.isPending} onClick={() => action.mutate({kind:"rescan",id:s.id})}>Rescan Folder</Button>
        {confirmId === s.id ? <>
          <span>Remove this registration? Original files stay in place.</span>
          <Button disabled={action.isPending} onClick={() => {setConfirmId(null); action.mutate({kind:"remove",id:s.id});}}>Confirm removal</Button>
          <Button variant="ghost" onClick={() => setConfirmId(null)}>Cancel</Button>
        </> : <Button variant="ghost" onClick={() => setConfirmId(s.id)}>Remove from Catalogue</Button>}
      </div>}
    </article>)}
  </section>;
}

export function Storage() {
  const [confirmClear, setConfirmClear] = useState(false);
  const query = useQuery({queryKey:["catalogue","storage"], queryFn: () => request<{locations: Location[]; limit: number; move: MoveInfo}>({kind:"storage"})});
  const action = useAction();
  return <section className="catalogue">
    {query.data && <StorageMove info={query.data.move} disabled={action.isPending}/>}
    <div className="controls">
    <Button disabled={action.isPending} onClick={() => action.mutate({kind:"backup"})}>Back up catalogue</Button>
    <Button variant="ghost" disabled={query.isFetching || action.isPending} onClick={() => query.refetch()}>Refresh usage</Button>
  </div>
    {(action.error || query.error) && <p role="alert">{String(action.error || query.error)}</p>}
    {query.isPending && <p role="status">Checking storage…</p>}
    {action.isPending && <p role="status">Waiting for storage operation…</p>}
    {action.data?.name && <p role="status">Backup saved: {action.data.name}</p>}
    {action.data?.data && <p role="status">Active data directory: {action.data.data}</p>}
    {action.data?.message && <p role="status">{action.data.message}</p>}
    {query.data && <article>
      <h2>Preview cache</h2>
      <form className="controls" key={query.data.limit} onSubmit={event => {
        event.preventDefault();
        action.mutate({kind:"cache_limit", mib:Number(new FormData(event.currentTarget).get("limit"))});
      }}>
        <label>Maximum preview size (MiB) <input className="rounded border bg-card p-1 w-24" type="number"
          name="limit" min={1} max={1048576} required defaultValue={query.data.limit}/></label>
        <Button variant="outline" disabled={action.isPending}>Save limit</Button>
      </form>
      <div className="controls">
        {confirmClear ? <>
          <span>Remove all generated previews?</span>
          <Button disabled={action.isPending} onClick={() => {setConfirmClear(false); action.mutate({kind:"clear_cache"});}}>Confirm clear</Button>
          <Button variant="ghost" onClick={() => setConfirmClear(false)}>Cancel</Button>
        </> : <Button variant="outline" disabled={action.isPending} onClick={() => setConfirmClear(true)}>Clear cache</Button>}
      </div>
    </article>}
    {query.data?.locations.map(row => <article key={row.name+row.path}><h2>{row.name}</h2><p className="path">{row.path}</p>
      <small>{bytes(row.bytes)} used · {bytes(row.free)} free on volume</small></article>)}
  </section>;
}
