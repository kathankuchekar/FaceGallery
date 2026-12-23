import { useState, useEffect, useDeferredValue, useLayoutEffect, useRef } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { create } from "zustand";
import { History, Pencil } from "lucide-react";
import { Button } from "@/components/ui/button";
import { request } from "./Catalogue";
import { Library, type AlbumFilter } from "./Library";
import { Editor, ManageFaces, Pages, Portrait, useRecord, type Overview, type Change, type Summary } from "./management";
import { Review } from "./Review";
import { affectedPeople, dismissFailure, projectPeople, retryReview, submitPerson, useSaves } from "./reviewSaves";
import { useCardAnchor, useGridZoom, ZoomControls } from "./ZoomControls";
import "./people.css";

const peoplePageSize = 48;

type Page = { items:{id:number;name:string;face:number;skipped:boolean;samples:number[]}[];
  total:number;hidden:number;minimum:number;ready:number;pending:number;unprocessed:number;
  running:boolean;message:string;modern:boolean;upgrade:boolean };
type Action = Parameters<typeof request>[0];

export function People({review}:{review:boolean}) {
  const [page,setPage] = useState(1);
  const [all,setAll] = useState(false);
  const [tab,setTab] = useState<"suggestions"|"unassigned"|"ignored"|"duplicates">("suggestions");
  const [search,searchFor]=useState("");
  const [sort,sortBy]=useState("count");
  const [filter,filterBy]=useState("all");
  const [album,open]=useState<AlbumFilter>();
  const [faces,showFaces]=useState(false);
  const [edit,editWith]=useState<Change>();
  const [merge,previewMerge]=useState<Change>();
  const [epoch,refresh]=useState(0);
  const [notice,announce]=useState("");
  const [changes,showChanges]=useState(false);
  const [useSelection]=useState(()=>create<{ids:number[];set:(ids:number[])=>void}>(
    set=>({ids:[],set:ids=>set({ids})})));
  const {ids,set}=useSelection();
  const client=useQueryClient();
  const saves=useSaves();
  const query=useQuery({queryKey:["catalogue","groups",review,review?page:1,all],
    queryFn:()=>request<Page>({kind:"people",page:review?page:1,all,review}),retry:false,
    refetchInterval:q=>q.state.data?.running?700:30000});
  const data=query.data;
  const term=useDeferredValue(search);
  const browse={op:"browse",page:review?1:page,all,filter,sort,search:term};
  const directory=useQuery({
    queryKey:["catalogue","manage",browse],
    queryFn:()=>request<Overview & {total:number;visible:number;hidden:number}>({kind:"manage",payload:browse}),
    placeholderData:keepPreviousData, enabled:!!data&&!data.upgrade
  });
  const needDetails=!!album || (!!edit && edit.op!=="rename");
  const details=useRecord<Overview>({op:"overview"},needDetails);
  // Keep this confirmation snapshot independent of background directory refreshes.
  const preview=useQuery({
    queryKey:["mergePreview",merge?.people], enabled:!!merge, gcTime:0,
    retry:false, refetchOnWindowFocus:false, refetchOnReconnect:false,
    queryFn:()=>Promise.all([
      request<Summary>({kind:"manage",payload:{op:"summary",people:merge?.people}}),
      request<Overview>({kind:"manage",payload:{op:"overview"}})
    ])
  });
  const summary=useRecord<Summary>({op:"summary",people:album?.people},!!album);
  const action=useMutation({
    mutationFn:(a:Action)=>request<{message?:string;person?:number}>(a),
    onSuccess:async(result,a)=>{
      await client.invalidateQueries({queryKey:["catalogue"]});
      if(a.kind==="manage" || a.kind==="decide"){
        announce(result.message || "Review decision saved.");
        editWith(undefined);
        refresh(n=>n+1);
        set([]);
        if(a.kind==="manage" && a.payload.op==="merge") previewMerge(undefined);
      } else announce("");
    },
  });
  const running=data?.running;
  const showingPeople = !album && !review && !!directory.data;
  const zoom = useGridZoom("people",showingPeople);
  const grid = useCardAnchor(zoom,showingPeople);
  const returnY = useRef<number | null>(null);
  function enterAlbum(filter:AlbumFilter) {
    returnY.current = window.scrollY;
    open(filter);
    window.scrollTo(0,0);
  }
  useLayoutEffect(() => {
    if (showingPeople && returnY.current !== null) {
      window.scrollTo(0,returnY.current);
      returnY.current = null;
    }
  },[showingPeople]);
  useEffect(()=>{
    if(running===false) void client.invalidateQueries({queryKey:["catalogue","manage"]});
  },[running,client]);
  if(!data) return <p role="status">{query.error?String(query.error):"Loading…"}</p>;
  if(data.upgrade) return <p className="py-6">Choose Update library in Library to enable People.</p>;
  if(!directory.data) return <p>{directory.error?String(directory.error):"Loading groups…"}</p>;
  if (needDetails && !details.data) return <p>{details.error?String(details.error):"Loading details…"}</p>;
  const {history,visible,hidden,total}=directory.data;
  const results=projectPeople(directory.data.groups,saves.pending);
  const groups=projectPeople(details.data?.groups ?? directory.data.groups,saves.pending);
  const failedIds=new Set(saves.failed.flatMap(affectedPeople));
  const locked=new Set([...saves.pending.flatMap(affectedPeople),...failedIds]);
  const busy=action.isPending || data.running;
  const start=(value:Change)=>{
    action.reset();
    if(value.op==="merge") previewMerge(value);
    else editWith(value);
  };
  const save=(value:Change)=>{
    const {op,target,name="",people=[]}=value;
    if(data.modern && target && (op==="rename"||op==="merge")){
      if(!submitPerson(client,{op,target,name,people})) return;
      announce("");
      editWith(undefined);
      if(op==="merge"){
        previewMerge(undefined);
        set(ids.filter(id=>!people.includes(id)));
      }
      return;
    }
    action.mutate({kind:"manage",payload:value});
  };
  const mergeReady=merge && !edit && !album && preview.data && !preview.isFetching && !preview.error;
  const mergeGroups=preview.data?.[1].groups ?? [];
  const conflict=merge?.people?.some(id=>locked.has(id)||!mergeGroups.some(g=>g.id===id));
  const single=album?.people.length===1?groups.find(g=>g.id===album.people[0]):undefined;
  const back=()=>{open(undefined);showFaces(false);};

  const feedback=<>
    <div className="controls correction-bar">
      <span role="status">{action.isPending?"Saving…":saves.pending.length ?
          "Saving changes · "+saves.pending.length+" pending":saves.saved && !notice ? "All changes saved":notice}</span>
      {!!history.length && <>
        <Button variant="outline" size="sm" disabled={busy||!!saves.pending.length} onClick={()=>save({op:"undo",target:history[0].id})}>
          Undo · {history[0].label}</Button>
        <Button variant="ghost" size="sm" onClick={()=>showChanges(!changes)}><History/> History</Button>
      </>}
    </div>
    {changes && <div className="edit-history">{history.map(h=><p key={h.id}>{h.label}
      <small>{new Date(h.created_at.replace(" ","T")+"Z").toLocaleString()}</small></p>)}</div>}
    {saves.failed.map(job=><div key={job.token} role="alert" className="controls suggestion">
      <span>{"edit" in job ? (job.edit.op==="merge"?"Merge into #":"Rename #")+job.edit.target+
        (job.edit.name?" · "+job.edit.name:"") : "#"+job.target+" · "+job.ids.length+" suggestions"} unsaved. {job.error}</span>
      <Button size="sm" onClick={()=>void retryReview(client,job)}>Retry</Button>
      <Button variant="outline" size="sm" onClick={()=>void dismissFailure(job.token)}>Dismiss</Button>
    </div>)}
    {action.error && !edit && !merge && <p role="alert">{String(action.error)}</p>}
    {merge && (!mergeReady || conflict) && <div className="controls" role="status">
      {preview.error ? String(preview.error) :
        mergeReady && conflict ? "The selection changed. Select the people again." : "Checking shared photos…"}
      <Button variant="outline" size="sm" onClick={()=>previewMerge(undefined)}>Cancel merge</Button>
    </div>}
    {merge && mergeReady && !conflict && <Editor edit={merge} groups={mergeGroups} summary={preview.data?.[0]}
      busy={action.isPending} save={save} error={action.error?String(action.error):""}
      close={()=>{action.reset();previewMerge(undefined);}}/>}
    {edit && <Editor edit={edit} groups={edit.op==="rename" && !album ? results : groups}
      busy={edit.op==="rename" ? action.isPending : busy} save={save}
      error={action.error?String(action.error):""} close={()=>{action.reset();editWith(undefined);}}/>}
  </>;
  if(album) return <>
    <header className="album-header">
      {single && <Portrait id={single.cover}/>}
      <div><h2>{single?.name ?? (album.people.length===1?"Empty album":album.mode==="all"?"Together":"Any selected person")}</h2>
        {single && <small>#{single.id} · {single.count} photos · {summary.data?.sources ?? "…"} source folders</small>}
        {album.people.length>1 && <small>{groups.filter(g=>album.people.includes(g.id)).map(g=>g.name).join(" · ")}</small>}
      </div>
      {single && <>
        <Button variant="ghost" size="sm" disabled={locked.has(single.id)||merge?.people?.includes(single.id)||action.isPending}
          onClick={()=>start({op:"rename",target:single.id})}><Pencil/> Rename</Button>
        <Button variant="outline" onClick={()=>showFaces(!faces)}>{faces?"Photos":"Manage Faces"}</Button>
      </>}
      {faces && <Button variant="outline" onClick={back}>Back to People</Button>}
    </header>
    {feedback}
    {faces && single ? <ManageFaces key={epoch} mode="group" person={single.id} edit={start} busy={busy}/> :
      <Library person={album} openFolders={back}/>}
  </>;
  return <section className="people">
    {feedback}
    {!review && <>
      <div className="controls">
        <Button disabled={busy || !data.pending} onClick={()=>action.mutate({kind:"find_people"})}>
          {data.running?"Matching…":"Find People"}</Button>
        <span>{data.ready} faces ready · {data.pending} awaiting matching · {data.unprocessed} photos without a detection run</span>
      </div>
      {!!data.unprocessed && <small>Check Indexing for background progress. Find People processes saved embeddings.</small>}
      <p role="status">{data.message}</p>
    </>}
    {review && !data.modern && <p>Choose Update library in Library to group suggestions.</p>}
    {review && <div className="controls">{(["suggestions","unassigned","ignored","duplicates"] as const).filter(n=>n!=="duplicates"||data.modern).map(name=>
      <Button key={name} variant={name===tab?"default":"outline"} onClick={()=>{setTab(name);setPage(1);}}>
        {name[0].toUpperCase()+name.slice(1)}</Button>)}</div>}
    {review && data.modern && (tab==="suggestions"||tab==="duplicates") ?
      <Review key={tab+epoch} duplicates={tab==="duplicates"} busy={action.isPending} edit={start}
        save={payload=>action.mutate({kind:"manage",payload})} all={all} toggle={setAll} page={page} go={setPage}/>
      : review && (tab==="unassigned"||tab==="ignored") ? <ManageFaces key={tab+epoch} mode={tab} edit={start} busy={busy}/> : <>
      <div className="controls recognition-settings">
        {!review && <label>Minimum photos per person
          <input type="number" min={1} max={1000000} key={data.minimum} defaultValue={data.minimum}
            disabled={busy} onKeyDown={e=>{if(e.key==="Enter")e.currentTarget.blur();}}
            onBlur={e=>{
              const value=e.target.valueAsNumber;
              if(!Number.isInteger(value)||value<1||value>1000000)e.target.value=String(data.minimum);
              else if(value!==data.minimum){setPage(1);action.mutate({kind:"minimum",value});}
            }}/>
        </label>}
        <label><input type="checkbox" checked={all} onChange={e=>{setPage(1);setAll(e.target.checked);}}/> Show infrequent people</label>
        <small>{review?`${data.total} suggestions`:`${visible} groups · ${hidden} hidden`}</small>
      </div>
      {review ? <>
        {!data.items.length && <p>No suggestions on this page.</p>}
        {data.items.map(item=><article key={item.id} className="suggestion">
          <strong>Is this {item.name}?</strong>{!!item.skipped && <small> · Skipped</small>}
          <div className="faces"><Portrait id={item.face}/><span>and</span>
            {item.samples.map(id=><Portrait key={id} id={id}/>)}</div>
          <div className="controls">{(["same","different","skip"] as const).map((decision,i)=>
            <Button key={decision} variant={i===0?"default":"outline"} disabled={busy}
              onClick={()=>action.mutate({kind:"decide",id:item.id,decision})}>
              {["Same person","Different person","Skip"][i]}</Button>)}
            <Button disabled={busy} variant="outline" onClick={()=>start({op:"move",faces:[item.face]})}>Move elsewhere</Button>
          </div>
        </article>)}
      </> : <>
        <div className="controls filters">
          <input maxLength={256} placeholder="Search people or #ID" aria-label="Search people" value={search}
            onChange={e=>{searchFor(e.target.value);setPage(1);}}/>
          <select aria-label="Filter people" value={filter} onChange={e=>{filterBy(e.target.value);setPage(1);}}>
            <option value="all">All people</option><option value="named">Named</option><option value="unnamed">Unnamed</option>
          </select>
          <select aria-label="Sort people" value={sort} onChange={e=>{sortBy(e.target.value);setPage(1);}}>
            <option value="count">Most photos</option><option value="az">Name A–Z</option>
            <option value="za">Name Z–A</option><option value="new">Recently added</option>
          </select>
          <ZoomControls grid="people"/>
        </div>
        {ids.length>0 && <div className="controls selection-tools">
          <strong>{ids.length} selected</strong>
          <Button variant="outline" onClick={()=>set([])}>Clear</Button>
          {ids.length>1 && <>
            <Button onClick={()=>enterAlbum({people:ids,mode:"all"})}>All together</Button>
            <Button onClick={()=>enterAlbum({people:ids,mode:"any"})}>Any selected</Button>
            <Button variant="outline" disabled={action.isPending||!!merge||ids.some(id=>locked.has(id))} onClick={()=>start({op:"merge",people:ids})}>Merge people</Button>
          </>}
        </div>}
        {!results.length && <p>No groups to show. Check the filters or use Find People after detecting faces.</p>}
        <div ref={grid} className="group-grid" style={{"--card-width":(zoom*1.7+20)+"px"} as React.CSSProperties}>
          {results.map(g=>
          <article key={g.id} data-card={g.id} data-chosen={ids.includes(g.id)}>
            <input type="checkbox" aria-label={`Select ${g.name} #${g.id}`} checked={ids.includes(g.id)}
              disabled={(locked.has(g.id)||ids.length>=500) && !ids.includes(g.id)}
              onChange={()=>set(ids.includes(g.id)?ids.filter(id=>id!==g.id):[...ids,g.id])}/>
            <button className="group-open" onClick={()=>enterAlbum({people:[g.id],mode:"all"})}>
              <Portrait id={g.cover}/><strong title={g.name}>{g.name}</strong>
              <small>{!!g.named && "#"+g.id+" · "}{g.count} {g.count===1?"photo":"photos"}</small>
            </button>
            <button className="photo-link" disabled={locked.has(g.id)||action.isPending||merge?.people?.includes(g.id)}
              onClick={()=>start({op:"rename",target:g.id})}>
              <Pencil size={13}/>{failedIds.has(g.id)?"Unsaved":locked.has(g.id)?"Saving…":g.named?"Rename":"Add name"}</button>
          </article>)}</div>
      </>}
      <Pages page={page} total={review?data.total:total} size={review?12:peoplePageSize} go={n=>{setPage(n);window.scrollTo(0,0);}}/>
    </>}
  </section>;
}
