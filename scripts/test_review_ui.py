"""Run the production React bundle in isolated Edge with intentionally delayed review saves."""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT/"apps/desktop/dist/assets"

MOCK = """
const pause = ms => new Promise(resolve=>setTimeout(resolve,ms));
let pending=[],failed=[],writes=[],guard=false,history=[],reads=0,portraits=0;
let groups=Array.from({length:7},(_,i)=>({id:i+1,name:'Name '+(i+1),named:1,cover:100+i,count:4}));
let edits=[],overviews=0;
let cards=Array.from({length:8},(_,i)=>({
  pid:i+1,name:'Group '+(i+1),refs:[i+51],skipped:false,
  items:[{id:i+1,photo:i+1,face:i+1}]
}));
window.__TAURI_INTERNALS__={invoke:async (cmd,{action:a,saving}={})=>{
 if(cmd==='backend_health')return {status:'ready',version:'test'};
 if(cmd==='review_saving'){guard=saving;return;}
 if(!a)return;
 if(a.kind==='appearance')return {photos:100,people:100,theme:'light'};
 if(a.kind==='photos')return {schema:7,total:0,items:[]};
 if(a.kind==='index_status')return {upgrade:true};
 if(a.kind==='people')return {modern:true,ready:20,minimum:3,pending:0,unprocessed:0,running:false};
 if(a.kind==='face_preview'){portraits++;return '';}
 if(a.kind!=='manage')throw Error(a.kind);
 const p=a.payload;
 if(p.op==='browse')return {groups,history:[...history],total:groups.length};
 if(p.op==='overview'){overviews++;return {groups,history:[...history]};}
 if(p.op==='summary'){await pause(350);return {photos:7,shared:1,faces:8,sources:1};}
 if(p.op==='save_status')return {pending:[...pending],failed:[...failed],blocked:false,history:[...history]};
 if(p.op==='queue'){reads++;return {total:cards.length,cards:[...cards],pairs:[],enabled:true,size:24};}
 if(p.op==='submit'){
   if(!guard)throw Error('Missing exit guard');
   if(p.edit){
     const {op,target,name,people}=p.edit;
     edits.push(op+target);
     await pause(300);
     pending.push(p);
     setTimeout(()=>{
       pending=pending.filter(j=>j.token!==p.token);
       if(target===6 && edits.filter(e=>e==='rename6').length===1){
         failed=[{...p,error:'Rename failed'}];return;
       }
       failed=failed.filter(j=>j.token!==p.token);
       groups=groups.filter(g=>g.id===target||!people.includes(g.id))
         .map(g=>g.id===target?{...g,name,count:op==='merge'?7:g.count}:g);
       history.unshift({id:target,label:op,created_at:'2026-12-17 12:00'});
     },300);
     return {accepted:true};
   }
   writes.push(p.target);
   await pause(300);
   pending.push(p);
   setTimeout(()=>{
     pending=pending.filter(j=>j.token!==p.token);
     if(p.target===3 && writes.filter(id=>id===3).length===1){
       failed=[{...p,error:'Test error'}];return;
     }
     failed=failed.filter(j=>j.token!==p.token);
     cards=cards.filter(c=>c.pid!==p.target);
     history.unshift({id:p.target,label:'Confirm',created_at:'2026-12-17 12:00'});
   },300);
   return {accepted:true};
 }
 throw Error(p.op);
}};
"""
TEST = """
const nav=i=>document.querySelectorAll('nav button')[i].click();
const card=id=>[...document.querySelectorAll('article')].find(c=>c.innerText.includes('Group '+id));
const button=(root,label)=>[...root.querySelectorAll('button')].find(b=>b.textContent.includes(label));
const assert=(test,reason)=>{if(!test)throw Error(reason);};
const click=(root,label)=>{const b=button(root,label);assert(b&&!b.disabled,label+' disabled');b.click();};
(async()=>{
 try {
   await pause(200);nav(2);await pause(350);
   const before=portraits;
   click(card(1),'Select this set');await pause(15);
   click(card(2),'Select this set');await pause(15);
   click(card(1),'Confirm selected');await pause(60);
   assert(!card(1)&&guard,'First card did not disappear');
   click(card(2),'Confirm selected');await pause(60);
   assert(!card(2)&&guard,'Second card blocked by first');
   click(card(4),'Select this set');await pause(1300);
   assert(button(card(4),'Confirm selected (1)'),'Selection was reset');
   assert(portraits===before,'Redundant portrait fetch');
   assert(!guard&&writes.join()==='1,2','Order or exit guard');
   click(card(3),'Select this set');await pause(10);
   click(card(3),'Confirm selected');await pause(750);
   assert(card(3)&&document.body.innerText.includes('Test error'),'No recoverable failure');
   click(document,'Retry');await pause(100);
   nav(1);await pause(1050);nav(2);await pause(300);
   assert(!card(3)&&!guard&&writes.join()==='1,2,3,3','Retry or navigation failed');
   nav(1);await pause(300);
   const person=id=>document.querySelector('[data-card="'+id+'"]');
   const dialog=()=>document.querySelector('[role="dialog"]');
   const rename=async(id,name)=>{
     click(person(id),'Rename');await pause(20);
     const input=dialog()?.querySelector('input');
     assert(input,'Editor unavailable for '+id);
     Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(input,name);
     input.dispatchEvent(new Event('input',{bubbles:true}));await pause(10);
     click(dialog(),'Save name');await pause(35);
     assert(!dialog()&&person(id).innerText.includes(name),'Rename did not close immediately');
   };
   person(1).querySelector('input').click();await pause(15);
   person(2).querySelector('input').click();await pause(15);
   click(document,'Merge people');await pause(30);
   assert(!dialog()&&document.body.innerText.includes('Checking shared'),'Preview blocked directory');
   await rename(3,'First');
   await pause(350);
   assert(dialog()?.innerText.includes('1 shared photo.'),'Missing shared photo warning');
   click(dialog(),'Merge people');await pause(40);
   assert(!person(2)&&!dialog()&&guard,'Merge blocked directory');
   await rename(4,'Next');
   await rename(5,'Another');
   assert(button(document,'Undo')?.disabled,'Undo available too early');
   await pause(1600);
   assert(!guard&&edits.join()==='rename3,merge1,rename4,rename5','Incorrect save order');
   assert(!person(2)&&person(1).innerText.includes('7 photos')&&person(5).innerText.includes('Another'),'Stale directory');
   assert(overviews===1,'Repeated directory loads for rename');
   await rename(6,'Retry this');
   await pause(800);
   assert(person(6).innerText.includes('Name 6')&&document.body.innerText.includes('Rename failed'),'Missing rollback');
   click(document,'Retry');await pause(900);
   assert(!guard&&person(6).innerText.includes('Retry this')&&!button(document,'Undo').disabled,'Rename retry');
   document.title='PASS ordered review, merge preview, rapid renames, recovery, selection, navigation and undo guard';
 }catch(e){document.title='FAIL '+String(e);}
})();
"""

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("edge", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=ROOT/".cache/temp") as tmp:
        page = Path(tmp)/"review.html"
        css = next(BUNDLE.glob("*.css")).read_text("utf8")
        js = next(BUNDLE.glob("*.js")).read_text("utf8")
        page.write_text(f'<!doctype html><meta charset="utf-8"><title>Waiting</title><style>{css}</style>'
                        f'<div id="root"></div><script>{MOCK}</script><script type="module">{js}</script>'
                        f'<script type="module">{TEST}</script>',"utf8")
        result = subprocess.run([args.edge, "--headless", "--disable-gpu", "--no-first-run",
            "--disable-background-networking", f"--user-data-dir={tmp}/profile",
            "--virtual-time-budget=15000", "--dump-dom", page.as_uri()],
            capture_output=True, timeout=60, check=True)
        title = re.search(r"<title>(.*?)</title>", result.stdout.decode("utf8","replace"))
        print(title[1] if title else "Missing title")
        if not title or not title[1].startswith("PASS"):
            raise SystemExit(1)
