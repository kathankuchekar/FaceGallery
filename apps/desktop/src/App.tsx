import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { recoverReviews, retryReview, useSaves } from "./reviewSaves";
import { Aperture, Palette, FolderClock, FolderOpen, HardDrive, Images, ScanFace, UsersRound } from "lucide-react";
import { SourceFolders, Storage } from "./Catalogue";
import { Indexing, IndexIndicator } from "./Indexing";
import { Recognition } from "./Recognition";
import { People } from "./People";
import { Library } from "./Library";
import { Button } from "@/components/ui/button";
import { Appearance, AppearanceWarning } from "./Appearance";
import { useTheme } from "./appearanceStore";
import "./App.css";
import "./shell.css";
import "./theme.css";
import ServiceStatus from "./ServiceStatus";

const views = [
  { name: "Library", icon: Images, title: "Your library is empty", detail: "Indexed photos will appear here." },
  { name: "People", icon: UsersRound, title: "No people yet", detail: "Groups of similar faces will appear here for you to name." },
  { name: "Review", icon: ScanFace, title: "Nothing to review", detail: "Faces that need your input will appear here." },
  { name: "Indexing", icon: FolderClock, title: "No indexing jobs", detail: "Folder scans and their progress will appear here." },
  { name: "Source Folders", icon: FolderOpen },
  { name: "Settings · Appearance", icon: Palette },
  { name: "Settings · Storage", icon: HardDrive },
  { name: "Settings · Indexing", icon: FolderClock },
  { name: "Settings · Recognition", icon: ScanFace },
] as const;

export default function App() {
  useTheme();
  const client=useQueryClient();
  const saves=useSaves();
  useEffect(()=>recoverReviews(client),[client]);
  const [view, setView] = useState<(typeof views)[number]>(views[0]);


  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand"><Aperture aria-hidden="true" />FaceGallery</div>
        <nav aria-label="Main navigation">
          {views.map((item) => (
            <Button key={item.name} variant="ghost" className="nav-item"
              aria-current={item === view ? "page" : undefined} onClick={() => {setView(item);}}>
              <item.icon aria-hidden="true" />{item.name}
            </Button>
          ))}
        </nav>
        <IndexIndicator open={()=>setView(views[3])}/>
        {saves.issue ? <div role="alert">{saves.issue}
          <Button variant="outline" size="sm" onClick={()=>void retryReview(client)}>Retry saving</Button>
        </div> : saves.failed.length ? <Button variant="outline" size="sm"
          onClick={()=>setView(views[saves.failed.some(j=>"edit" in j)?1:2])}>
          {saves.failed.length} unsaved changes</Button> :
          !!saves.pending.length && <small role="status">Saving changes · {saves.pending.length} pending</small>}
        <AppearanceWarning />
        <ServiceStatus />
      </aside>
      <main className="workspace" aria-labelledby="page-heading">
        <h1 id="page-heading">{view.name}</h1>
        {view.name === "Library" ? <Library openFolders={() => setView(views[4])} find={() => setView(views[1])} />
          : view.name === "People" || view.name === "Review" ? <People key={view.name} review={view.name === "Review"} />
          : view.name === "Source Folders" ? <SourceFolders />
          : view.name === "Indexing" ? <Indexing />
          : view.name === "Settings · Appearance" ? <Appearance />
          : view.name === "Settings · Indexing" ? <Indexing settings />
          : view.name === "Settings · Recognition" ? <Recognition />
          : view.name === "Settings · Storage" ? <Storage />
          : null}
      </main>
    </div>
  );
}
