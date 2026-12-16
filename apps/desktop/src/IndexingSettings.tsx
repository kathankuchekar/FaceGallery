import { invoke } from "@tauri-apps/api/core";
import { useMutation, useQuery } from "@tanstack/react-query";

const options={
  automatic:"Automatically detect and group faces in registered folders",
  startup:"Check for new photos when the app opens",
  monitor:"Monitor registered folders while running",
  resume:"Resume interrupted jobs when the app opens",
  battery:"Pause face processing on battery power",
  tray:"Keep running in the system tray when the window closes",
};
export type Preferences=Record<keyof typeof options,boolean>&{mode:string};

export function IndexingSettings({prefs,save,busy}:{prefs:Preferences;save:(p:Preferences)=>void;busy:boolean}){
  const login=useQuery({queryKey:["windows-login"],queryFn:()=>invoke<boolean>("login",{enabled:null}),retry:false});
  const change=useMutation({mutationFn:(enabled:boolean)=>invoke("login",{enabled}),onSuccess:()=>login.refetch()});
  return <>
    <h2>Automatic processing</h2>
    {(Object.keys(options) as (keyof typeof options)[]).map(k=>
      <label key={k}><input type="checkbox" disabled={busy} checked={prefs[k]}
        onChange={e=>save({...prefs,[k]:e.target.checked})}/>{options[k]}</label>)}
    <small>Tray mode keeps processing after you close the window. Use the tray icon menu to reopen the app or quit.</small>
    <h2>Windows sign-in</h2>
    <label><input type="checkbox" disabled={login.data===undefined || change.isPending} checked={!!login.data}
      onChange={e=>change.mutate(e.target.checked)}/>Start with Windows after a one-minute delay</label>
    {(change.error||login.error) && <p role="alert">{String(change.error||login.error)}</p>}
    <small>Applies to your Windows account and this executable. Disable before moving it.</small>
    <h2>Performance</h2>
    <label>Processing mode <select value={prefs.mode} disabled={busy} onChange={e=>save({...prefs,mode:e.target.value})}>
      {["Eco","Balanced","Performance"].map(m=><option key={m}>{m}</option>)}</select></label>
    <small>Eco takes longer breaks between photos. Performance minimizes breaks. Adjust the minimum number of photos per person in People.</small>
  </>;
}
