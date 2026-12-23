import { request } from "./Catalogue";

// Match the two backend render slots. Skip requests for tiles scrolled out of view.
const pending: Array<() => void> = [];
let active = 0;

function drain() {
  while (active < 2 && pending.length) pending.shift()!();
}

export function loadPreview(kind:"thumbnail"|"face_preview",id:number,signal:AbortSignal) {
  return new Promise<string>((resolve,reject) => {
    pending.push(() => {
      if (signal.aborted) {
        reject(new DOMException("Tile no longer visible","AbortError"));
        return;
      }
      active++;
      request<string>({kind,id}).then(resolve,reject).finally(() => {
        active--;
        drain();
      });
    });
    drain();
  });
}
