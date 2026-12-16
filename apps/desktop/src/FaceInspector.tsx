import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Dialog } from "radix-ui";
import { X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { request, type Photo } from "./Catalogue";
import "./inspector.css";

type Face = { id: number; state: string; x: number; y: number; width: number; height: number;
  confidence: number; landmarks: [number, number][] };
type Result = { revision: string; pending: boolean; error: string | null; faces: Face[];
  embedding_enabled: boolean; stage: "detect" | "embed" | null;
  run: { id: number; width: number; height: number; duration_ms: number } | null };

export function FaceInspector({ photo, close }: {photo: Photo; close: () => void}) {
  const [boxes, showBoxes] = useState(true);
  const [points, showPoints] = useState(true);
  const [scores, showScores] = useState(false);
  const [selected, select] = useState<number>();
  const [alignment, setAlignment] = useState<number>();
  const client = useQueryClient();
  const id = photo.id;
  const key = ["detection", id, photo.revision, photo.size];
  const preview = useQuery({
    queryKey: ["inspection",id,photo.revision,photo.size],
    queryFn: () => request<{image:string; revision:string}>({kind:"inspect",id}),
    retry:false, gcTime:0, staleTime:Infinity,
  });
  const status = useQuery({
    queryKey:key, queryFn:() => request<Result>({kind:"faces",id}),
    retry:false, gcTime:0, refetchInterval:q => q.state.data?.pending ? 400 : false,
  });
  const detect = useMutation({
    mutationFn: (force:boolean) => request<Result>({kind:"detect",id,force}),
    onSuccess: () => client.invalidateQueries({queryKey:key}),
  });
  const started = useRef(false);
  const start = detect.mutate;
  useEffect(() => {
    if (photo.face_count === null && !started.current) {
      started.current = true;
      start(false);
    }
  }, [photo.face_count,start]);
  const result = status.data;
  const run = result?.run;
  const embed = useMutation({
    mutationFn: (runId:number) => request<Result>({kind:"embed",id,run:runId}),
    onSuccess: () => client.invalidateQueries({queryKey:key}),
  });
  const crop = useQuery({
    queryKey:["alignment",id,run?.id,alignment],
    queryFn:() => request<string>({kind:"alignment",id,face:alignment!}),
    enabled: !!alignment && !!run && selected === alignment,
    gcTime:0, retry:false, staleTime:Infinity,
  });
  useEffect(() => {
    if (run) void client.invalidateQueries({queryKey:["catalogue","photos"]});
  }, [client,run?.id]);
  const busy = detect.isPending || embed.isPending || status.isPending || result?.pending;
  const mismatch = preview.data && result && preview.data.revision !== result.revision;
  const error = preview.error || status.error || detect.error || embed.error || result?.error ||
    (mismatch && "Photo changed. Close and reopen this view.");
  const faces = result?.faces ?? [];
  const ready = faces.filter(f => f.state === "ready").length;
  const failed = faces.filter(f => f.state === "failed").length;
  const chosen = faces.findIndex(f => f.id === selected);
  function choose(face:number) {
    select(selected === face ? undefined : face);
    setAlignment(undefined);
  }
  const width = run?.width ?? 1, height = run?.height ?? 1;
  return <Dialog.Root open onOpenChange={open => { if (!open) close(); }}>
    <Dialog.Portal>
      <Dialog.Overlay className="inspector-shade"/>
      <Dialog.Content className="inspector">
        <header>
          <Dialog.Title>{photo.name}</Dialog.Title>
          <Dialog.Close asChild><Button variant="ghost" size="icon" aria-label="Close"><X/></Button></Dialog.Close>
        </header>
        <div className="inspector-stage">
          {preview.data && !mismatch ? <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={photo.name}>
            <image href={preview.data.image} width={width} height={height} preserveAspectRatio={run ? "none" : "xMidYMid meet"}/>
            {faces.map(f => <g key={f.id} onClick={() => choose(f.id)}
                color={selected === f.id ? "#ffd36b" : "#57ffd1"}>
              {(boxes || selected === f.id) && <rect x={f.x} y={f.y} width={f.width} height={f.height}
                fill={selected === f.id ? "#ffc04a30" : "transparent"} stroke="currentColor"
                vectorEffect="non-scaling-stroke" strokeWidth={selected === f.id ? 3 : 2}/>}
              {points && f.landmarks.map(([x,y],i) => <circle key={i} cx={x} cy={y}
                r={Math.max(width/420, f.width/45)} fill="currentColor" stroke="#142c25" vectorEffect="non-scaling-stroke"/>)}
              {scores && <text x={f.x} y={Math.max(height/22,f.y-height/100)} fill="white"
                stroke="#132922" strokeWidth={width/260} paintOrder="stroke"
                fontSize={Math.max(width,height)/36}>{(100*f.confidence).toFixed(1)}%</text>}
            </g>)}
          </svg> : preview.isPending ? "Preparing preview…" : "Preview unavailable"}
        </div>
        <aside>
          <Dialog.Description aria-live="polite">
            {busy && result?.stage !== "embed" && !embed.isPending ? "Detecting faces…" : run ? `${faces.length} ${faces.length === 1 ? "face" : "faces"} detected` : "No saved result"}
          </Dialog.Description>
          <small>YuNet · CPU {run && `· ${run.duration_ms} ms · Saved`}</small>
          {error && <p role="alert">{String(error)}</p>}
          {result?.embedding_enabled && faces.length > 0 && run && <section className="recognition" aria-live="polite">
            <strong>Face embeddings</strong>
            <small>SFace · {ready} of {faces.length} ready{failed > 0 && ` · ${failed} failed`}</small>
            <progress max={faces.length} value={ready} aria-label="Embeddings saved" />
            {result.stage === "embed" && <small>Preparing faces…</small>}
            {!busy && ready < faces.length && <Button disabled={!!mismatch}
              onClick={() => embed.mutate(run.id)}>{failed ? "Retry missing faces" : "Generate missing"}</Button>}
          </section>}
          <fieldset>
            <legend>Overlay</legend>
            <label><input type="checkbox" checked={boxes} onChange={e=>showBoxes(e.target.checked)}/> Face boxes</label>
            <label><input type="checkbox" checked={points} onChange={e=>showPoints(e.target.checked)}/> Landmarks</label>
            <label><input type="checkbox" checked={scores} onChange={e=>showScores(e.target.checked)}/> Confidence</label>
          </fieldset>
          <Button variant="outline" disabled={busy || !!mismatch || !!preview.error}
            onClick={() => {select(undefined); setAlignment(undefined); start(Boolean(run));}}>
            {run ? "Detect Faces Again" : "Detect Faces"}
          </Button>
          {result?.embedding_enabled && chosen >= 0 && <div className="aligned">
            <Button variant="outline" disabled={busy || !!mismatch} onClick={() => setAlignment(alignment ? undefined : selected)}>
              {alignment ? "Hide alignment" : `Align preview · Face ${chosen+1}`}
            </Button>
            {alignment && (crop.error ? <p role="alert">{String(crop.error)}</p> : crop.data ?
              <img src={crop.data} width="112" height="112" alt={`Aligned face ${chosen+1}`}/> : "Aligning…")}
          </div>}
          {faces.map((f,i) => <button className="face-choice" key={f.id} aria-pressed={selected === f.id}
            onClick={() => choose(f.id)}>
            <span>Face {i+1}{result?.embedding_enabled && <span className="embedding-state">{f.state}</span>}</span>
            <span>{(f.confidence*100).toFixed(1)}%</span>
          </button>)}
        </aside>
      </Dialog.Content>
    </Dialog.Portal>
  </Dialog.Root>;
}
