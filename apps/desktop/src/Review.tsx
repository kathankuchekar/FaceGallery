import { useState, useEffect } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { affectedPeople, submitReview, useSaves, type Decision } from "./reviewSaves";
import { Button } from "@/components/ui/button";
import { request } from "./Catalogue";
import { Pages, Portrait, useRecord, type Change } from "./management";

type Props={duplicates:boolean;busy:boolean;edit:(e:Change)=>void;save:(e:Record<string,unknown>)=>void;
  all:boolean;toggle:(v:boolean)=>void;page:number;go:(v:number)=>void};
type Candidate={id:number;face:number;photo:number};
type Card={pid:number;name:string;refs:number[];items:Candidate[];skipped:boolean};
type Pair={id:number;name:string;refs:number[];count:number}[];
type Listing={cards:Card[];pairs:Pair[];total:number;size:number;enabled:boolean};

function Batch({card,busy,edit,ids,select}:{card:Card;ids:number[];select:(ids:number[])=>void}
    &Pick<Props,"busy"|"edit">){
  const client=useQueryClient();
  const [error,report]=useState("");
  const rows=card.items.filter(f=>ids.includes(f.id));
  const every=rows.length===card.items.length;
  const decide=(decision:Decision)=>{
    const picked=rows.map(f=>f.id);
    submitReview(client,decision,picked,card.pid,card.skipped);
    select(ids.filter(id=>!picked.includes(id)));
  };
  const choose=(id:number)=>select(ids.includes(id)?ids.filter(i=>i!==id):[...ids,id]);
  return <article className="suggestion">
    <div className="flex flex-wrap gap-3 items-center justify-between">
      <div><strong>{card.name} · #{card.pid}</strong><p><small>{card.skipped?"Skipped":"Suggested"} · {rows.length} of {card.items.length} selected</small></p></div>
      <div className="faces" aria-label="Known appearances">{card.refs.map(id=><Portrait key={id} id={id}/>)}</div>
    </div>
    <div className="controls">
      <Button variant="outline" size="sm" onClick={()=>select(every?ids.filter(id=>!card.items.some(f=>f.id===id)):[...new Set([...ids,...card.items.map(f=>f.id)])])}>{every?"Clear selection":"Select this set"}</Button>
      <small>Check each face before confirming.</small>
    </div>
    <div className="flex flex-wrap gap-2">{card.items.map((f,i)=>
      <div key={f.id} className="w-28">
        <label className="block relative rounded-xl border p-1 cursor-pointer has-checked:bg-accent has-checked:border-primary">
          <input type="checkbox" aria-label={"Select face "+(i+1)} className="absolute top-2 left-2 size-5" checked={ids.includes(f.id)} onChange={()=>choose(f.id)}/>
          <Portrait id={f.face}/>
        </label>
        <button className="photo-link" onClick={()=>request({kind:"original",id:f.photo,operation:"open"}).catch(e=>report(String(e)))}>Open photo</button>
      </div>)}</div>
    {error && <p role="alert">{error}</p>}
    <div className="controls">
      <Button disabled={busy||!rows.length} onClick={()=>decide("same")}>Confirm selected ({rows.length})</Button>
      <Button disabled={busy||!rows.length} variant="outline" onClick={()=>decide("different")}>Different person</Button>
      {!card.skipped && <Button disabled={busy||!rows.length} variant="outline" onClick={()=>decide("skip")}>Skip</Button>}
      <Button disabled={busy||!rows.length} variant="outline" onClick={()=>edit({op:"move",faces:rows.map(f=>f.face),
        candidates:rows.map(f=>f.id),fromPerson:card.pid,people:[card.pid]})}>Move elsewhere</Button>
    </div>
  </article>;
}

export function Review({duplicates,busy,edit,save,all,toggle,page,go}:Props){
  const {data,error}=useRecord<Listing>({op:duplicates?"duplicates":"queue",page,all});
  const {pending,failed}=useSaves();
  const [selected,select]=useState<number[]>([]);
  useEffect(()=>select([]),[page,all]);
  useEffect(()=>{
    if(data && page>1 && !pending.length && data.total<=(page-1)*data.size)
      go(Math.max(1,Math.ceil(data.total/data.size)));
  },[data,page,go,pending.length]);
  const hidden=new Set(pending.flatMap(job=>"ids" in job ? job.ids : []));
  const saving=new Set([...pending,...failed].flatMap(affectedPeople));
  if(!data)return <p>{error?String(error):"Comparing saved faces…"}</p>;
  return <>
    <div className="controls recognition-settings">
      <label><input type="checkbox" checked={all} onChange={e=>{go(1);toggle(e.target.checked);}}/> Show infrequent people</label>
      <small>{data.total} {duplicates?"possible pairs":"suggestions"} · Settings → Recognition for matching controls</small>
    </div>
    {!data.enabled?<p>Enable duplicate suggestions in Settings · Recognition.</p>:
      data.total<=(page-1)*data.size && <p>No suggestions on this page.</p>}
    <div style={{overflowAnchor:"none"}}>
    {data.cards.map(card=>{
      const items=card.items.filter(f=>!hidden.has(f.id));
      return items.length ? <Batch key={card.pid+":"+items[0].id} card={{...card,items}}
        busy={busy} edit={edit} ids={selected} select={select}/> : null;
    })}
    </div>
    {data.pairs.map(pair=>{
      const people=pair.map(g=>g.id);
      const locked=people.some(id=>saving.has(id));
      return <article key={people.join()} className="suggestion">
        <strong>Could these groups be the same person?</strong>
        {pair.map(g=><div key={g.id}><p>{g.name} · #{g.id} · {g.count} photos</p>
          <div className="faces">{g.refs.map(id=><Portrait key={id} id={id}/>)}</div></div>)}
        <div className="controls">
          <Button disabled={busy||locked} onClick={()=>edit({op:"merge",people})}>Compare and merge…</Button>
          <Button disabled={busy||locked} variant="outline" onClick={()=>save({op:"separate",ids:people})}>Keep separate</Button>
        </div>
      </article>;
    })}
    <Pages page={page} total={data.total} size={data.size} go={go}/>
  </>;
}
