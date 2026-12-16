import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Dialog } from "radix-ui";
import { UserRound, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useCardAnchor, useGridZoom, ZoomControls } from "./ZoomControls";
import { request } from "./Catalogue";

export type Group = { id:number; name:string; named:number; count:number; confirmed:number; cover:number; custom:number };
export type Edit = { id:number; label:string; created_at:string };
export type Overview = { groups:Group[]; minimum:number; history:Edit[] };
export type Operation = "rename"|"merge"|"move"|"split"|"remove"|"ignore"|"restore"|"cover"|"undo";
export type Change = {op:Operation; candidates?:number[]; fromPerson?:number; faces?:number[]; people?:number[]; target?:number; name?:string};
export type Summary = {photos:number; shared:number; sources:number; faces:number};

export function useRecord<T>(payload:Record<string,unknown>,enabled=true) {
  return useQuery({queryKey:["catalogue","manage",payload],
    queryFn:()=>request<T>({kind:"manage",payload}),enabled,retry:false});
}

export function Portrait({id}:{id:number}) {
  const preview=useQuery({queryKey:["catalogue","face",id],
    queryFn:()=>request<string>({kind:"face_preview",id}),retry:false,gcTime:15000,staleTime:30000});
  return preview.data ? <img src={preview.data} alt="Face preview"/> :
    <span className="fallback" title={preview.error ? "Preview unavailable" : "Loading"}><UserRound/></span>;
}

export function Pages({page,total,size,go}:{page:number;total:number;size:number;go:(n:number)=>void}) {
  if (page===1 && total<=size) return null;
  return <div className="controls">
    <Button variant="outline" disabled={page===1} onClick={()=>go(page-1)}>Previous</Button>
    Page {page} of {Math.max(1,Math.ceil(total/size))}
    <Button variant="outline" disabled={page*size>=total} onClick={()=>go(page+1)}>Next</Button>
  </div>;
}

const titles = {rename:"Rename person",merge:"Merge people",split:"Create new person",move:"Move to person",
  remove:"Remove from person",ignore:"Ignore faces",restore:"Restore to unassigned",cover:"Set cover face",undo:"Undo last change"};

export function Editor({edit,groups,save,close,busy,error}:{edit:Change;groups:Group[];
  save:(edit:Change)=>void;close:()=>void;busy:boolean;error:string}) {
  const {op,people=[],faces=[]}=edit;
  const [target,setTarget]=useState(edit.target ?? (op==="merge"?people[0]:undefined));
  const [name,setName]=useState(edit.name ?? groups.find(g=>g.id===target && g.named)?.name ?? "");
  const [search,setSearch]=useState("");
  const summary=useRecord<Summary>({op:"summary",people},op==="merge");
  const naming=op==="rename" || op==="split" || op==="merge";
  const others=groups.filter(g=>op==="merge" ? people.includes(g.id) :
    !people.includes(g.id) && (g.name+" #"+g.id).toLocaleLowerCase().includes(search.toLocaleLowerCase()));
  const allowed=!busy && (op!=="move" || others.some(g=>g.id===target)) && (op!=="merge" || !!summary.data);
  const duplicate=name.trim() && groups.some(g=>g.named && g.id!==target &&
    g.name.toLocaleLowerCase()===name.trim().toLocaleLowerCase());
  return <Dialog.Root open onOpenChange={open=>{if(!open && !busy)close();}}>
    <Dialog.Portal>
      <Dialog.Overlay className="edit-shade"/>
      <Dialog.Content className="person-editor">
        <Dialog.Title>{titles[op]}</Dialog.Title>
        <Dialog.Close asChild><Button className="dismiss" variant="ghost" size="icon" disabled={busy} aria-label="Cancel"><X/></Button></Dialog.Close>
        <Dialog.Description>{op==="merge" ? "Choose the identity to keep. All assignments will move to this ID." :
          op==="rename" ? "Names need not be unique. Clear the name to return to the default label." :
          op==="undo" ? "Reverse the latest saved correction?" :
          `${faces.length} selected · Original photos stay unchanged.`}</Dialog.Description>
        {op==="merge" && (summary.data ? <div className="merge-summary">
          {summary.data.photos} distinct photos · {summary.data.faces} faces
          {summary.data.shared>0 && <p role="alert">{summary.data.shared} shared photos. Check that these are the same person.</p>}
        </div> : summary.error ? <p role="alert">{String(summary.error)}</p> : "Checking shared photos…")}
        {op==="move" && <input aria-label="Search destination" placeholder="Search people by name or #ID" value={search}
          onChange={e=>setSearch(e.target.value)}/>}
        {(op==="merge" || op==="move") && <div className="destinations">
          {op==="move" && others.length>30 && <small>Showing 30 results. Search to narrow the list.</small>}
          {others.slice(0,op==="move"?30:others.length).map(g=><button key={g.id} type="button" aria-pressed={target===g.id}
            onClick={()=>{setTarget(g.id);if(op==="merge")setName(g.named?g.name:"");}}>
            <Portrait id={g.cover}/><span>{g.name} · #{g.id}<small>{g.count} photos</small></span>
          </button>)}
          {!others.length && <p>No other people found.</p>}
        </div>}
        {op==="ignore" && <p>Hide these detections from matching and albums. Restore them from Review → Ignored.</p>}
        {op==="remove" && <p>These faces will remain unassigned until you choose their identity.</p>}
        {op==="cover" && faces[0] && <div className="faces"><Portrait id={faces[0]}/></div>}
        <form onSubmit={e=>{e.preventDefault();if(allowed)save({...edit,target,name:naming?name.trim():""});}}>
          {naming && <label>Display name
            <input maxLength={120} value={name} placeholder="Optional name" onChange={e=>setName(e.target.value)}/>
          </label>}
          {duplicate && <small>Another person has this name. Matching names alone never merge people.</small>}
          {error && <p role="alert">{error}</p>}
          <div className="controls">
            <Button type="button" variant="outline" disabled={busy} onClick={close}>Cancel</Button>
            <Button type="submit" disabled={!allowed}>
              {busy?"Saving…":op==="rename"?"Save name":titles[op]}</Button>
          </div>
        </form>
      </Dialog.Content>
    </Dialog.Portal>
  </Dialog.Root>;
}

type Face = {id:number;photo_id:number;name:string;state:string|null;confirmed:number};
export function ManageFaces({mode,person,edit,busy}:{mode:"group"|"ignored"|"unassigned";
  person?:number;edit:(edit:Change)=>void;busy:boolean}) {
  const [page,setPage]=useState(1);
  const [selected,select]=useState<number[]>([]);
  const [error,setError]=useState("");
  const list=useRecord<{items:Face[];total:number}>({op:"faces",target:person,mode,page});
  const zoom=useGridZoom("people");
  const grid=useCardAnchor(zoom,!!list.data);
  if(!list.data) return <p>{list.error?String(list.error):"Loading faces…"}</p>;
  const {items,total}=list.data;
  const ids=items.map(f=>f.id);
  const start=(op:Operation)=>edit({op,people:person?[person]:[],faces:selected,target:op==="cover"?person:undefined});
  return <section className="people">
    <div className="controls">
      <span>{total} faces · {selected.length} selected</span>
      <ZoomControls grid="people"/>
      <Button variant="outline" onClick={()=>select(selected.length===ids.length?[]:ids)}>
        {selected.length===ids.length?"Clear selection":"Select page"}</Button>
      {selected.length>0 && (mode==="ignored" ? <Button disabled={busy} onClick={()=>start("restore")}>Restore</Button> :
        <>
          <Button disabled={busy} onClick={()=>start("move")}>Move to person</Button>
          <Button disabled={busy} variant="outline" onClick={()=>start("split")}>New person</Button>
          {person && <Button disabled={busy} variant="outline" onClick={()=>start("remove")}>Remove</Button>}
          <Button disabled={busy} variant="outline" onClick={()=>start("ignore")}>Not a face</Button>
          {person && selected.length===1 && <Button disabled={busy} variant="outline" onClick={()=>start("cover")}>Set cover</Button>}
        </>)}
    </div>
    {error && <p role="alert">{error}</p>}
    {!total && <p>No faces here.</p>}
    <div className="manage-grid" ref={grid} style={{"--card-width":(zoom*1.35+40)+"px"} as React.CSSProperties}>
      {items.map(f=><article key={f.id} data-card={f.id}>
      <button title={f.name} aria-pressed={selected.includes(f.id)}
        onClick={()=>select(selected.includes(f.id)?selected.filter(id=>id!==f.id):[...selected,f.id])}>
        <Portrait id={f.id}/><span>{f.name}</span>
        {f.confirmed===1 && <small>Confirmed</small>}
        {f.state==="uncertain" && <small>Check redetection</small>}
      </button>
      <button className="photo-link" onClick={()=>request({kind:"original",id:f.photo_id,operation:"open"}).catch(e=>setError(String(e)))}>Open original</button>
    </article>)}</div>
    <Pages page={page} total={total} size={48} go={n=>{select([]);setPage(n);}}/>
  </section>;
}
