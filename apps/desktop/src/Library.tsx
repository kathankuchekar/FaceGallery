import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueries, useQueryClient } from "@tanstack/react-query";
import { FaceInspector } from "./FaceInspector";
import { useVirtualizer } from "@tanstack/react-virtual";
import { Ellipsis, ImageOff } from "lucide-react";
import { DropdownMenu } from "radix-ui";
import { Button } from "@/components/ui/button";
import { bytes, request, type Photo } from "./Catalogue";

const commands = { open: "Open Original Photo", copy: "Copy Image File", reveal: "Show in File Explorer" };
const pageSize = 50;

export type AlbumFilter = {people:number[]; mode:"all"|"any"};
function photoPage(page: number, person?: AlbumFilter) {
  return {
    queryKey: ["catalogue", "photos", person, page],
    queryFn: () => request<{items: Photo[]; total: number; needs_upgrade: boolean; schema: number}>(person ? {kind:"manage",payload:{op:"album",...person,page}} : {kind:"photos",page}),
    refetchInterval: 5000,
  };
}

function Tile({photo, announce, inspect}: {photo: Photo; announce: (text: string) => void;
  inspect?: (photo: Photo) => void}) {
  const enabled = Boolean(photo.available) && photo.status === "indexed";
  const preview = useQuery({
    queryKey: ["catalogue","preview",photo.id,photo.revision,photo.size],
    queryFn: () => request<string>({kind:"thumbnail",id:photo.id}),
    enabled, retry: false, staleTime: 30000, gcTime: 30000,
  });
  async function perform(operation: keyof typeof commands) {
    try {
      await request({kind:"original",id:photo.id,operation});
      announce(operation === "copy" ? `Copied ${photo.name}. Paste in File Explorer.` : "");
    } catch (error) { announce(String(error)); }
  }
  const problem = !enabled ? (photo.available ? "Unreadable image" : "Original unavailable") : preview.error;
  return <article className="photo">
    <button className="preview" disabled={!enabled} aria-label={`Open ${photo.name}`}
      onDoubleClick={() => perform("open")} onKeyDown={e => {
        if (e.key === "Enter" || e.key === " ") { e.preventDefault(); void perform("open"); }
      }}>
      {problem ? <span><ImageOff aria-hidden="true"/>{String(problem)}</span>
        : preview.data ? <img src={preview.data} alt={photo.name} /> : "Loading…"}
    </button>
    <div className="photo-info">
      <div><strong title={photo.name}>{photo.name}</strong>
        <small>{photo.width && photo.height ? `${photo.width} × ${photo.height} · ` : ""}{bytes(photo.size)}</small>
      </div>
      <DropdownMenu.Root>
        <DropdownMenu.Trigger asChild>
          <Button size="icon" variant="ghost" aria-label={`Actions for ${photo.name}`}><Ellipsis /></Button>
        </DropdownMenu.Trigger>
        <DropdownMenu.Portal><DropdownMenu.Content className="photo-menu" align="end" sideOffset={4}>
          {(Object.keys(commands) as (keyof typeof commands)[]).map(op =>
            <DropdownMenu.Item key={op} disabled={!enabled} onSelect={() => perform(op)}>{commands[op]}</DropdownMenu.Item>)}
          {inspect && <DropdownMenu.Item disabled={!enabled} onSelect={() => inspect(photo)}>
            {photo.face_count === null ? "Detect Faces" : `View Faces (${photo.face_count})`}
          </DropdownMenu.Item>}
          {preview.error && <DropdownMenu.Item onSelect={() => preview.refetch()}>Retry preview</DropdownMenu.Item>}
        </DropdownMenu.Content></DropdownMenu.Portal>
      </DropdownMenu.Root>
    </div>
  </article>;
}

export function Library({openFolders,person,find}: {openFolders: () => void; person?: AlbumFilter; find?: () => void}) {
  const [notice,setNotice] = useState("");
  const [selected,select] = useState<Photo | null>(null);
  const [confirm,setConfirm] = useState(false);
  const client = useQueryClient();
  const upgrade = useMutation({
    mutationFn: () => request<{message: string}>({kind:"enable_detection"}),
    onSuccess: result => {
      setNotice(result.message);
      setConfirm(false);
      void client.invalidateQueries({queryKey:["catalogue"]});
    },
  });
  const [columns,setColumns] = useState(1);
  const scroll = useRef<HTMLDivElement>(null);
  const first = useQuery(photoPage(1,person));
  const count = first.data?.total ?? 0;
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setColumns(Math.max(1, Math.floor(entry.contentRect.width / 190))));
    observer.observe(scroll.current!);
    return () => observer.disconnect();
  }, []);
  const virtual = useVirtualizer({
    count: Math.ceil(count / columns), getScrollElement: () => scroll.current,
    estimateSize: () => 238, overscan: 2,
  });
  const rows = virtual.getVirtualItems();
  const pageNumbers = new Set<number>();
  for (const row of rows) {
    for (let i = row.index * columns; i < Math.min(count,(row.index+1)*columns); i++) {
      if (i >= pageSize) pageNumbers.add(Math.floor(i / pageSize)+1);
    }
  }
  const pages = [...pageNumbers];
  const extra = useQueries({queries: pages.map(p => photoPage(p,person))});
  return <>
    <div className="controls">
      <span>{first.isPending ? "Loading catalogue…" : `${count.toLocaleString()} ${count === 1 ? "photo" : "photos"}`}</span>
      <Button variant="outline" onClick={openFolders}>{person ? "Back to People" : "Manage Source Folders"}</Button>
      {find && (first.data?.schema ?? 0) >= 5 && <Button onClick={find}>Find People</Button>}
      {first.data?.needs_upgrade && !confirm &&
        <Button onClick={() => setConfirm(true)}>{first.data.schema===6?"Enable smarter review":"Enable automatic indexing"}</Button>}
      <span role="status">{notice}</span>
    </div>
    {confirm && <div className="controls">
      <p>Back up and upgrade for automatic indexing, adaptive matching and grouped review. Pending suggestions stay available for inspection.
        Saved results will be reused. Originals stay untouched. Older app versions will need the backup.</p>
      <Button disabled={upgrade.isPending} onClick={() => upgrade.mutate()}>Back up and upgrade</Button>
      <Button disabled={upgrade.isPending} variant="outline" onClick={() => setConfirm(false)}>Cancel</Button>
      {upgrade.error && <p role="alert">{String(upgrade.error)}</p>}
    </div>}
    {selected && <FaceInspector photo={selected} close={() => select(null)} />}
    {first.error && <p role="alert">{String(first.error)}</p>}
    <div className="gallery" ref={scroll}>
      {first.data && !count && <p>{person ? "No current photos in this group." : "Your library is empty. Add a source folder to see photos here."}</p>}
      <div style={{height: virtual.getTotalSize(), position:"relative"}}>
        {rows.map(row => <div key={row.key} className="gallery-row" style={{
          transform:`translateY(${row.start}px)`,gridTemplateColumns:`repeat(${columns},minmax(0,1fr))`,
        }}>
          {Array.from({length:Math.min(columns,count-row.index*columns)},(_,col) => {
            const index = row.index*columns+col;
            const page = Math.floor(index/pageSize)+1;
            const query = page === 1 ? first : extra[pages.indexOf(page)];
            const photo = query.data?.items[index%pageSize];
            return photo ? <Tile key={photo.id} photo={photo} announce={setNotice}
              inspect={first.data?.schema === 1 ? undefined : select}/> :
              <span key={index}>{query.error ? String(query.error) : "Loading…"}</span>;
          })}
        </div>)}
      </div>
    </div>
  </>;
}
