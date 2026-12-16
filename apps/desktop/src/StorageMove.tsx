import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { FolderOpen, HardDrive } from "lucide-react";
import { Button } from "@/components/ui/button";
import { request, bytes } from "./Catalogue";

const categories = {all:"All application storage",data:"Persistent data",cache:"Image cache",scratch:"Scratch",profile:"WebView2"};
type Scope = keyof typeof categories;
type Pick = {ticket?:string;path:string;scope:Scope};
export type MoveInfo = {
  recommended:string|null;current:string|null;pending:Pick|null;notice:string;
  retired:{id:string;path:string;size:number;scope:Scope}[];
};

export function StorageMove({info,disabled}:{info:MoveInfo;disabled:boolean}){
  const client=useQueryClient();
  const [choice,choose]=useState<Pick>();
  const [remove,setRemove]=useState("");
  const change=useMutation({
    mutationFn:(payload:Record<string,unknown>)=>request<{message:string}>({kind:"storage_change",payload}),
    onSuccess:async()=>{choose(undefined);setRemove("");await client.invalidateQueries({queryKey:["catalogue","storage"]});}
  });
  const pick=useMutation({
    mutationFn:async(scope:Scope)=>{
      const result=await request<{ticket:string;path:string}|null>({kind:"storage_pick"});
      if(result)choose({...result,scope});
    }
  });
  const busy=disabled||pick.isPending||change.isPending;
  const browse=(scope:Scope)=>{change.reset();pick.mutate(scope);};
  return <>
    <section className="rounded-2xl border border-[#d4ddd1] bg-[#eef1ea] p-5">
      <h2 className="flex gap-2 items-center"><HardDrive size={21}/> Application storage</h2>
      <p className="path mt-2">{info.current??"Storage is split across multiple folders."}</p>
      {info.pending ? <>
        <p className="mt-4 font-medium">Move scheduled for next launch</p>
        <p className="path">{categories[info.pending.scope]} → {info.pending.path}</p>
        <p className="my-2">Quit the app completely, then reopen it. If tray mode is enabled, use Quit from the tray menu. Keep both drives connected.</p>
        <Button disabled={busy} variant="outline" onClick={()=>change.mutate({op:"cancel"})}>Cancel move</Button>
      </>:choice?<>
        <p className="mt-4 font-medium">{categories[choice.scope]} →</p>
        <p className="path">{choice.path}</p>
        <p className="my-3">On the next launch, the app will create separate folders, verify the copy and keep the previous files for recovery. Originals stay in place.</p>
        <div className="controls">
          <Button disabled={busy} onClick={()=>change.mutate({op:"schedule",scope:choice.scope,ticket:choice.ticket})}>Confirm move on next launch</Button>
          <Button variant="outline" disabled={busy} onClick={()=>{choose(undefined);change.reset();}}>Cancel</Button>
        </div>
      </>:<>
        <p className="my-3">Keep your catalogue, image cache, scratch files and WebView2 profile together.</p>
        {info.recommended && info.recommended!==info.current && <>
          <small>Recommended folder</small><p className="path">{info.recommended}</p>
        </>}
        <div className="controls">
          {info.recommended && info.recommended!==info.current && <Button disabled={busy}
            onClick={()=>{change.reset();choose({scope:"all",path:info.recommended!});}}>Move all application storage</Button>}
          <Button variant="outline" disabled={busy} onClick={()=>browse("all")}><FolderOpen/> Choose another folder</Button>
        </div>
        <details><summary className="cursor-pointer">Advanced storage settings</summary>
          <div className="controls">{(["data","cache","scratch","profile"] as const).map(s=>
            <Button key={s} disabled={busy} variant="outline" onClick={()=>browse(s)}>Change {categories[s]}</Button>)}</div>
        </details>
      </>}
      <p role="status">{busy?"Checking storage…":change.data?.message||info.notice}</p>
      {(change.error||pick.error)&&<p role="alert">{String(change.error||pick.error)}</p>}
    </section>
    {!!info.retired.length && !info.pending && <section>
      <h2>Previous locations</h2>
      <p>Keep these recovery copies until you have checked your albums and settings.</p>
      {info.retired.map(item=><article key={item.id}>
        <strong>{categories[item.scope]} · {bytes(item.size)}</strong><p className="path">{item.path}</p>
        {remove===item.id ? <>
          <p role="alert">Permanently remove this old copy, including any backups in it? This cannot be undone.</p>
          <div className="controls"><Button variant="destructive" disabled={busy} onClick={()=>change.mutate({op:"cleanup",id:item.id})}>Delete verified old files</Button>
          <Button disabled={busy} variant="outline" onClick={()=>setRemove("")}>Cancel</Button></div>
        </>:<Button disabled={busy} variant="outline" onClick={()=>setRemove(item.id)}>Reclaim space</Button>}
      </article>)}
    </section>}
  </>;
}
