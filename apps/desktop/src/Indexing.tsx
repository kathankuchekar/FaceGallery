import { useEffect, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { request } from "./Catalogue";
import { IndexingSettings, type Preferences } from "./IndexingSettings";
import "./indexing.css";

type Job = {job:number;display_name:string;status:string;phase:string;reason:string;
  processed:number;changed:number;total:number;done:number;eta:number|null;manual:number};
type Status = {upgrade:true} | {upgrade:false;settings:Preferences;jobs:Job[];
  failed:number;errors:{name:string;reason:string}[];warning:string;sequence:number;current:number|null;
  stats:{photos:number;faces:number;people:number;review:number}};
const key=["catalogue","indexing"];
function useStatus(poll=false){
  return useQuery({queryKey:key,queryFn:()=>request<Status>({kind:"index_status"}),
    refetchInterval:poll?q=>{
      const data=q.state.data;
      return data && !data.upgrade && data.jobs.some(j=>["queued","scanning"].includes(j.status)||
        (j.status==="complete" && j.phase!=="finished")) ? 1500 : 6000;
    }:false,retry:1});
}

function label(j:Job,automatic:boolean){
  if(j.status!=="complete")return j.status;
  if(j.phase==="finished")return "Finished";
  if(!automatic && !j.manual)return "Automatic processing off";
  if(j.phase==="group")return "Grouping faces";
  if(j.phase==="discover")return "Preparing";
  return j.total ? "Processing · "+Math.floor(j.done*100/j.total)+"%" : "Checking matches";
}

export function IndexIndicator({open}:{open:()=>void}){
  const {data}=useStatus(true);
  const client=useQueryClient();
  const [error,show]=useState("");
  const tray=data && !data.upgrade && data.settings.tray;
  const sequence=data && !data.upgrade ? data.sequence : undefined;
  useEffect(()=>{
    if(tray!==undefined) invoke("tray_mode",{enabled:tray}).then(()=>show("")).catch(e=>show(String(e)));
  },[tray]);
  useEffect(()=>{
    if(sequence!==undefined)for(const name of ["groups","manage","sources","photos"])
      void client.invalidateQueries({queryKey:["catalogue",name]});
  },[sequence,client]);
  if(!data || data.upgrade)return null;
  const active=data.jobs.find(j=>j.job===data.current)||data.jobs.find(j=>["scanning","queued","paused","offline"].includes(j.status));
  const notice=error || data.warning || (active?label(active,data.settings.automatic):data.failed?data.failed+" failed":"");
  return notice?<button className="index-indicator" onClick={open}>{notice}</button>:null;
}

export function Indexing({settings=false}:{settings?:boolean}){
  const {data,error}=useStatus();
  const client=useQueryClient();
  const action=useMutation({mutationFn:(payload:Record<string,unknown>)=>request({kind:"index_control",payload}),
    onSuccess:()=>client.invalidateQueries({queryKey:key})});
  if(!data)return <p>{error?String(error):"Loading indexing status…"}</p>;
  if(data.upgrade)return <p>Choose Update library in Library to enable automatic indexing.</p>;
  const {jobs,stats}=data;
  const save=(settings:Preferences)=>action.mutate({action:"settings",settings});
  const busy=action.isPending;
  return <section className="catalogue indexing">
    {data.warning && <p role="alert">{data.warning}</p>}
    {(action.error||error) && <p role="alert">{String(action.error||error)}</p>}
    {settings?<IndexingSettings prefs={data.settings} save={save} busy={busy}/>:<>
      <div className="index-stats">{Object.entries({Photos:stats.photos,Faces:stats.faces,People:stats.people,Review:stats.review}).map(([name,n])=>
        <div key={name}><strong>{n.toLocaleString()}</strong><small>{name}</small></div>)}</div>
      <div className="controls">
        <Button disabled={busy || !jobs.length} onClick={()=>action.mutate({action:"check"})}>Check for new photos</Button>
        <label>Processing <select value={data.settings.mode} disabled={busy}
          onChange={e=>save({...data.settings,mode:e.target.value})}>
          {["Eco","Balanced","Performance"].map(m=><option key={m}>{m}</option>)}</select></label>
      </div>
      {!jobs.length && <p>Add a folder in Source Folders to start organizing photos.</p>}
      {jobs.map(j=>{
        const running=["queued","scanning"].includes(j.status)||(j.status==="complete"&&j.phase!=="finished");
        const paused=["paused","offline","incomplete","cancelled","interrupted"].includes(j.status);
        const control=(name:string)=>action.mutate({action:name,job:j.job});
        return <article key={j.job}>
          <div className="index-line"><h2>{j.display_name}</h2><span>{label(j,data.settings.automatic)}</span></div>
          {running && <progress aria-label={j.display_name} max={j.total||1} value={j.total?j.done:undefined}/>}
          <small>{j.processed} checked · {j.changed} new or changed
            {j.total>0 && <> · {j.done} of {j.total} queued photos handled</>}
            {j.eta!==null && <> · About {Math.max(1,Math.ceil(j.eta/60))} min before final grouping</>}</small>
          {j.reason && <p role="alert">{j.reason}</p>}
          {(running || paused) && <div className="controls">
            {running && <Button variant="outline" disabled={busy} onClick={()=>control("pause")}>Pause</Button>}
            {paused && <Button disabled={busy} onClick={()=>control("resume")}>{j.status==="paused"?"Resume":"Check again"}</Button>}
            {(running||j.status==="paused") && <Button variant="ghost" disabled={busy} onClick={()=>control("cancel")}>Cancel job</Button>}
          </div>}
        </article>;
      })}
      {!!data.failed && <section><h2>{data.failed} failed photos</h2>
        <Button disabled={busy} variant="outline" onClick={()=>action.mutate({action:"retry"})}>Retry failed photos</Button>
        <p>Showing the latest {data.errors.length} errors.</p>
        {data.errors.map((e,i)=><p key={i}>{e.name} · {e.reason}</p>)}
      </section>}
      <small>Completed steps are saved locally. Pause keeps your place. Cancel stops automatic work on that folder until you check again.</small>
    </>}
  </section>;
}
