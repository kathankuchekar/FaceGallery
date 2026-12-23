import { invoke } from "@tauri-apps/api/core";
import type { QueryClient } from "@tanstack/react-query";
import { create } from "zustand";
import { request } from "./Catalogue";
import type { Edit, Group, Overview } from "./management";

export type Decision = "same" | "different" | "skip";
type PersonEdit = {op:"rename"|"merge";target:number;name:string;people:number[]};
type ReviewJob = {token:string;ids:number[];target:number;decision:Decision;skipped:boolean};
type Job = ReviewJob | {token:string;edit:PersonEdit};
type Failure = Job & {error:string};
type Status = {pending:Job[];failed:Failure[];blocked:boolean;history:Edit[]};
type State = {pending:Job[];failed:Failure[];issue:string;saved:boolean};
type Page = {cards:{items:{id:number}[]}[];total:number};

export const useSaves = create<State>(()=>({pending:[],failed:[],issue:"",saved:false}));
const get = useSaves.getState;
const set = useSaves.setState;
const waiting: Job[] = [];
const rejected = new Map<string,Failure>();
let sending = false;
let refresh: ReturnType<typeof setTimeout> | undefined;
let started = false;

function manage<T>(payload:Record<string,unknown>) {
  return request<T>({kind:"manage",payload});
}

export function affectedPeople(job:Job) {
  if(!("edit" in job)) return [];
  return job.edit.op==="merge" ? job.edit.people : [job.edit.target];
}

// Use the same projection for pending edits and confirmed cache updates.
// The backend supplies distinct photo counts after a merge.
export function projectPeople(groups:Group[], jobs:Job[]) {
  let result=groups;
  for(const job of jobs) {
    if(!("edit" in job)) continue;
    const {target,people,op,name}=job.edit;
    if(op==="merge") result=result.filter(g=>g.id===target || !people.includes(g.id));
    if(name || op==="rename") result=result.map(g=>g.id===target
      ? {...g,name:name || "Person "+target,named:Number(!!name)} : g);
  }
  return result;
}

function updateLists(client:QueryClient, jobs:Job[], history:Edit[]) {
  const reviews=jobs.filter((job):job is ReviewJob=>"ids" in job);
  const ids = new Set(reviews.flatMap(j=>j.ids));
  const remaining = reviews.filter(j=>j.decision!=="skip").reduce((n,j)=>n+j.ids.length,0);
  // Discard in-flight pages before merging receipts. A stale result must not
  // bring an already confirmed suggestion back while the next page loads.
  const key = ["catalogue","manage",{op:"queue"}];
  void client.cancelQueries({queryKey:key,predicate:q=>q.state.data!==undefined});
  client.setQueriesData<Page>({queryKey:key}, page=>page && ({
    ...page,total:Math.max(0,page.total-remaining),
    cards:page.cards.map(card=>({...card,items:card.items.filter(i=>!ids.has(i.id))}))
      .filter(card=>card.items.length)
  }));
  for(const op of ["browse","overview"]) {
    const queryKey=["catalogue","manage",{op}];
    void client.cancelQueries({queryKey, predicate:q=>q.state.data!==undefined});
    client.setQueriesData<Overview>({queryKey}, data=>data && {
      ...data,history,groups:projectPeople(data.groups,jobs)
    });
  }
  const retired=new Set(jobs.flatMap(j=>"edit" in j ? j.edit.people.filter(id=>id!==j.edit.target) : []));
  if(retired.size) {
    const queryKey=["catalogue","manage",{op:"duplicates"}];
    void client.cancelQueries({queryKey, predicate:q=>q.state.data!==undefined});
    client.setQueriesData<{pairs:{id:number}[][]}>({queryKey},data=>data && {
      ...data,pairs:data.pairs.filter(pair=>!pair.some(g=>retired.has(g.id)))
    });
  }
  clearTimeout(refresh);
  // Coalesce rapid clicks. Portraits and Library thumbnails remain valid.
  refresh=setTimeout(()=>{
    void client.invalidateQueries({queryKey:["catalogue","indexing"]});
    void client.invalidateQueries({
      predicate:q=>{
        const [root,kind,arg]=q.queryKey;
        if(root!=="catalogue") return false;
        if(kind==="photos") return !!arg;
        return kind==="manage" || kind==="groups";
      }
    });
  },250);
}

// One process-wide sender survives switching tabs and navigating away from Review.
// The backend commits an intent before acknowledging it, then drains intents in order.
async function pump(client:QueryClient) {
  if(sending) return;
  sending=true;
  let guarded=false;
  let changed=false;
  try {
    do {
      if(waiting.length && !guarded) {
        await invoke("review_saving",{saving:true,failed:false});
        guarded=true;
      }
      while(waiting.length && guarded) {
        const job=waiting[0];
        try {
          await manage({op:"submit",...job});
        } catch(error) {
          rejected.set(job.token,{...job,error:String(error)});
        }
        waiting.shift();
      }
      const status=await manage<Status>({op:"save_status"});
      const outstanding=[...status.pending,...waiting];
      for(const job of [...outstanding,...status.failed]) rejected.delete(job.token);
      const failed=[...status.failed,...rejected.values()].filter(j=>!outstanding.some(k=>k.token===j.token));
      const completed=get().pending.filter(j=>![...outstanding,...failed].some(k=>k.token===j.token));
      changed ||= !!completed.length;
      if(completed.length || failed.some(f=>get().pending.some(j=>j.token===f.token)))
        updateLists(client,completed,status.history);
      set({pending:outstanding,failed,issue:status.blocked?"Check disk space and retry saving.":"",
           saved:changed && !outstanding.length && !failed.length});
      if(status.blocked) break;
      if(status.pending.length && !waiting.length) await new Promise(r=>setTimeout(r,100));
    } while(waiting.length || get().pending.length);
  } catch(error) {
    set({issue:"Could not verify saves. "+String(error)});
  } finally {
    if(guarded) {
      try {
        await invoke("review_saving",{saving:false,failed:!!get().issue||!!get().failed.length});
      } catch { set({issue:"Could not finish saving. Check the local service."}); }
    }
    sending=false;
    if(waiting.length && !get().issue) void pump(client);
  }
}

export function recoverReviews(client:QueryClient) {
  if(started) return;
  started=true;
  void pump(client);
}

export function submitReview(client:QueryClient, decision:Decision, ids:number[], target:number,
                             skipped:boolean, token:string=crypto.randomUUID()) {
  if(!ids.length || get().pending.some(j=>"ids" in j && j.ids.some(i=>ids.includes(i)))) return;
  enqueue(client,{token,decision,ids,target,skipped});
}

export function submitPerson(client:QueryClient, edit:PersonEdit, token:string=crypto.randomUUID()) {
  const job={token,edit};
  const ids=affectedPeople(job);
  const {pending,failed}=get();
  if([...pending,...failed].some(j=>j.token!==token && affectedPeople(j).some(id=>ids.includes(id)))) {
    return false;
  }
  enqueue(client,job);
  return true;
}

function enqueue(client:QueryClient, job:Job) {
  const {token}=job;
  if(get().pending.some(j=>j.token===token)) return;
  rejected.delete(token);
  waiting.push(job);
  set({pending:[...get().pending,job],failed:get().failed.filter(f=>f.token!==token),saved:false});
  void pump(client);
}

export async function retryReview(client:QueryClient, failure?:Failure) {
  if(failure) {
    if("edit" in failure) submitPerson(client,failure.edit,failure.token);
    else submitReview(client,failure.decision,failure.ids,failure.target,failure.skipped,failure.token);
    return;
  }
  try {
    await manage({op:"resume_saves"});
    set({issue:""});
    void pump(client);
  } catch(error) { set({issue:String(error)}); }
}

export async function dismissFailure(token:string) {
  try {
    await manage({op:"dismiss_save",token});
    rejected.delete(token);
    set({failed:get().failed.filter(j=>j.token!==token)});
  } catch(error) { set({issue:String(error)}); }
}
