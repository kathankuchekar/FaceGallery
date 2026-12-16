import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { request } from "./Catalogue";
import { useRecord, Portrait } from "./management";

const switches={
  learn:"Prioritize confirmed examples",
  quality:"Favor clear, informative reference faces",
  grouped:"Group similar suggestions",
  strongest:"Show strongest suggestions first",
  duplicates:"Suggest possible duplicate groups",
  auto:"Automatically resolve strong pending matches after new evidence"
};
type Settings=Record<keyof typeof switches,boolean>&{mode:string};
type Report={total:number;eligible:number;token:string;reasons:Record<string,number>;
  examples:{id:number;name:string;face:number;reference:number}[]};

export function Recognition(){
  const client=useQueryClient();
  const {data,error}=useRecord<{upgrade:boolean;settings:Settings}>({op:"preferences"});
  const analyze=useMutation({mutationFn:()=>request<Report>({kind:"manage",payload:{op:"analyze"}})});
  const action=useMutation({mutationFn:(payload:Record<string,unknown>)=>request<{message:string}>({kind:"manage",payload}),
    onSuccess:async()=>{analyze.reset();await client.invalidateQueries({queryKey:["catalogue"]});}});
  if(!data)return <p>{error?String(error):"Loading…"}</p>;
  if(data.upgrade)return <p>Choose Update library in Library to enable recognition settings.</p>;
  const prefs=data.settings;
  const busy=action.isPending||analyze.isPending;
  const save=(patch:Partial<Settings>)=>action.mutate({op:"configure",settings:{...prefs,...patch}});
  const report=analyze.data;
  return <section className="catalogue">
    <h2>Matching new faces</h2>
    <label>Matching rule <select className="p-2 border rounded" value={prefs.mode} disabled={busy} onChange={e=>save({mode:e.target.value})}>
      <option value="balanced">Balanced · multiple supporting examples</option>
      <option value="conservative">Conservative · require agreement across examples</option>
    </select></label>
    {(Object.keys(switches) as (keyof typeof switches)[]).map(k=><label key={k}>
      <input type="checkbox" disabled={busy} checked={prefs[k]} onChange={e=>save({[k]:e.target.checked})}/> {switches[k]}
    </label>)}
    <small>Automatic resolution is optional. It uses saved facial information after matching or edits. Check History in People for undo. Skipped and rejected suggestions are preserved.</small>
    <h2>Improve existing matches</h2>
    <p>Check pending suggestions for visible people using saved face data. Analysis leaves your albums unchanged.</p>
    <Button variant="outline" disabled={busy} onClick={()=>{action.reset();analyze.mutate();}}>Analyze existing matches</Button>
    {busy && <p role="status">Working…</p>}
    {(action.error||analyze.error)&&<p role="alert">{String(action.error||analyze.error)}</p>}
    {action.data && <p role="status">{action.data.message}</p>}
    {report && <article>
      <h2>{report.eligible} of {report.total} suggestions eligible</h2>
      {Object.entries(report.reasons).map(([name,n])=><p key={name}>{name} · {n}</p>)}
      {!!report.eligible && <>
        <p className="my-3">Proposed assignments · showing {report.examples.length} of {report.eligible}</p>
        {report.examples.map(e=><div className="faces" key={e.id}><Portrait id={e.face}/> → <Portrait id={e.reference}/> {e.name}</div>)}
        <p>Applying saves a catalogue backup and a single undo entry. You can also review each suggestion individually in Review.</p>
        <Button className="mt-3" disabled={busy} onClick={()=>action.mutate({op:"apply",token:report.token})}>Back up and apply {report.eligible} matches</Button>
      </>}
    </article>}
  </section>;
}
