import { useState } from "react";
import { Button } from "@/components/ui/button";
import { request } from "./Catalogue";
import { Pages, Portrait, useRecord, type Change } from "./management";

type Props={duplicates:boolean;busy:boolean;edit:(e:Change)=>void;save:(e:Record<string,unknown>)=>void;
  all:boolean;toggle:(v:boolean)=>void;page:number;go:(v:number)=>void};
type Candidate={id:number;face:number;photo:number};
type Card={pid:number;name:string;refs:number[];items:Candidate[];skipped:boolean};
type Pair={id:number;name:string;refs:number[];count:number}[];
type Listing={cards:Card[];pairs:Pair[];total:number;size:number;enabled:boolean};

function Batch({card,busy,edit,save}:{card:Card}&Pick<Props,"busy"|"edit"|"save">){
  const [ids,select]=useState<number[]>([]);
  const [error,report]=useState("");
  const rows=card.items.filter(f=>ids.includes(f.id));
  const every=rows.length===card.items.length;
  const decide=(decision:string)=>save({op:"bulk",decision,target:card.pid,ids:rows.map(f=>f.id)});
  const choose=(id:number)=>select(ids.includes(id)?ids.filter(i=>i!==id):[...ids,id]);
  return <article className="suggestion">
    <div className="flex flex-wrap gap-3 items-center justify-between">
      <div><strong>{card.name} · #{card.pid}</strong><p><small>{card.skipped?"Skipped":"Suggested"} · {rows.length} of {card.items.length} selected</small></p></div>
      <div className="faces" aria-label="Known appearances">{card.refs.map(id=><Portrait key={id} id={id}/>)}</div>
    </div>
    <div className="controls">
      <Button variant="outline" size="sm" onClick={()=>select(every?[]:card.items.map(f=>f.id))}>{every?"Clear selection":"Select this set"}</Button>
      <small>Check each face before confirming.</small>
    </div>
    <div className="flex flex-wrap gap-2">{card.items.map((f,i)=>
      <div key={f.id} className="w-28">
        <label className="block relative rounded-xl border p-1 cursor-pointer has-checked:bg-[#cce2cf] has-checked:border-[#385343]">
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
  if(!data)return <p>{error?String(error):"Comparing saved faces…"}</p>;
  return <>
    <div className="controls recognition-settings">
      <label><input type="checkbox" checked={all} onChange={e=>{go(1);toggle(e.target.checked);}}/> Show infrequent people</label>
      <small>{data.total} {duplicates?"possible pairs":"suggestions"} · Settings → Recognition for matching controls</small>
    </div>
    {!data.enabled?<p>Enable duplicate suggestions in Settings · Recognition.</p>:
      data.total<=(page-1)*data.size && <p>No suggestions on this page.</p>}
    {data.cards.map(card=><Batch key={card.pid+":"+card.items.map(f=>f.id).join()} card={card} busy={busy} edit={edit} save={save}/>)}
    {data.pairs.map(pair=>{
      const people=pair.map(g=>g.id);
      return <article key={people.join()} className="suggestion">
        <strong>Could these groups be the same person?</strong>
        {pair.map(g=><div key={g.id}><p>{g.name} · #{g.id} · {g.count} photos</p>
          <div className="faces">{g.refs.map(id=><Portrait key={id} id={id}/>)}</div></div>)}
        <div className="controls">
          <Button disabled={busy} onClick={()=>edit({op:"merge",people})}>Compare and merge…</Button>
          <Button disabled={busy} variant="outline" onClick={()=>save({op:"separate",ids:people})}>Keep separate</Button>
        </div>
      </article>;
    })}
    <Pages page={page} total={data.total} size={data.size} go={go}/>
  </>;
}
