"""Plan in the running service. Apply before the next WebView or indexer starts."""
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict

from .catalogue import Catalogue, identity, linked
from .catalogue_storage import digest, regular_files, snapshot, verify
from .storage import Layout, MIN_FREE, check_volume, free_bytes, recommended_parent, write_json

Scope = Literal["all","data","cache","scratch","profile"]
NAMES = {"data":"Data","cache":"ImageCache","scratch":"Scratch","profile":"WebView2"}
PENDING = "storage-move.json"


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid",strict=True)
    op: Literal["schedule","cancel","cleanup"]
    scope: Scope = "all"
    ticket: str | None = None
    id: str | None = None


def read(path):
    return json.loads(path.read_text("utf-8"))


def settings(cat):
    return read(cat.layout.data/"settings.json")


def info(cat):
    pending=cat.config/PENDING
    plan=read(pending) if pending.exists() else None
    suggested=recommended_parent(cat.install,cat.config)
    parents={Path(p).parent for p in cat.layout.wire().values()}
    conf=settings(cat)
    return {"recommended":str(suggested) if suggested else None,
            "current":str(next(iter(parents))) if len(parents)==1 else None,
            "pending":{k:plan[k] for k in ("scope","path")} if plan else None,
            "notice":conf.get("move_notice",""),
            "retired":[{k:r[k] for k in ("scope","path","size","id")}
                       for r in conf.get("retired_storage",[])]}


def disjoint(a,b):
    return not (a.is_relative_to(b) or b.is_relative_to(a))


def sources(cat):
    with cat.db() as db:
        return [Path(row[0]).resolve() for row in db.execute("SELECT path FROM source_folders")]


def safe_root(root):
    if not root.is_absolute() or root.resolve()!=root or root==Path(root.anchor):
        raise ValueError("Choose a dedicated local folder without links.")
    if root.exists() and (linked(root.lstat()) or not root.is_dir()):
        raise ValueError("Storage folder is unavailable or linked.")


def destination(cat,scope,parent):
    safe_root(parent)
    check_volume(parent)
    registered=sources(cat)
    if any(parent.is_relative_to(p) for p in registered+list(cat.excluded())):
        raise ValueError("Choose a location outside photo sources and application directories.")
    selected={}
    for key,name in NAMES.items():
        old=getattr(cat.layout,key)
        target=parent/name if scope in ("all",key) else old
        if target!=old:
            if any(not disjoint(target,p) for p in registered+list(cat.excluded())):
                raise ValueError("A destination overlaps a source or previous storage location.")
            safe_root(target)
            if target.exists():
                raise ValueError(f"{name} already exists. Choose another parent folder.")
        selected[key]=target
    new=Layout(**selected)
    new.validate(cat.install,cat.config)
    if new==cat.layout:
        raise ValueError("These locations are already active.")
    return new


def schedule(cat,scope,parent):
    if (cat.config/PENDING).exists():
        raise ValueError("Cancel the current move first.")
    if parent is None:
        parent=recommended_parent(cat.install,cat.config)
        if not parent or scope!="all":
            raise ValueError("Choose a writable destination folder.")
    else:
        parent=parent.resolve(strict=True)
    new=destination(cat,scope,parent)
    parent.mkdir(exist_ok=True)
    with tempfile.TemporaryFile(dir=parent):
        pass
    plan=dict(id=cat.catalogue_id,token=uuid4().hex,scope=scope,path=str(parent),
              identity=identity(parent.stat()),old=cat.layout.wire(),new=new.wire())
    write_json(cat.config/PENDING,plan)
    return {"message":"Move scheduled. Quit completely and reopen to apply."}


def cancel(cat):
    (cat.config/PENDING).unlink(missing_ok=True)
    return {"message":"Move cancelled. Current locations are unchanged."}


def inventory(root):
    safe_root(root)
    paths=sorted(regular_files(root))
    if any(p.stat().st_nlink!=1 for p in paths):
        raise ValueError("Storage contains hard links. Move stopped.")
    return paths


def fingerprint(root,paths):
    result=hashlib.sha256()
    for p in paths:
        result.update(str(p.relative_to(root)).encode("utf-8")+b"\0")
        result.update(digest(p))
    return result.hexdigest()


def copy_root(cat,key,old,target,paths):
    target.mkdir()
    for directory,dirs,_ in os.walk(old):
        for name in dirs:
            (target/Path(directory).relative_to(old)/name).mkdir()
    for path in paths:
        relative=path.relative_to(old)
        if key=="data" and str(relative) in ("catalogue.sqlite","catalogue.sqlite-wal",
                                             "catalogue.sqlite-shm","catalogue.sqlite-journal"):
            continue
        dest=target/relative
        with path.open("rb") as src,dest.open("xb") as out:
            shutil.copyfileobj(src,out)
            out.flush()
            os.fsync(out.fileno())
        if digest(path)!=digest(dest):
            raise ValueError("Storage checksum mismatch.")
    if key=="data":
        snapshot(cat,target/"catalogue.sqlite")
        with closing(sqlite3.connect((target/"catalogue.sqlite").as_uri()+"?mode=ro",uri=True)) as db:
            verify(db,cat.catalogue_id)
    check_volume(target)
    with tempfile.TemporaryFile(dir=target):
        pass


def migrate(cat,plan):
    conf=settings(cat)
    if plan["id"]!=cat.catalogue_id:
        raise ValueError("Catalogue identity changed.")
    if conf.get("last_move")==plan["token"]:
        return  # Already committed before an interruption.
    parent=Path(plan["path"])
    new=destination(cat,plan["scope"],parent)
    if (identity(parent.stat())!=plan["identity"] or plan["old"]!=cat.layout.wire()
            or plan["new"]!=new.wire()):
        raise ValueError("Storage selection changed. Choose the destination again.")
    if os.environ.get("WEBVIEW2_USER_DATA_FOLDER") and cat.layout.profile!=new.profile:
        raise ValueError("Unset the WebView2 profile override before moving storage.")
    pointer=cat.config/"bootstrap.json"
    current=read(pointer)
    if current["id"]!=cat.catalogue_id or Path(current["data"])!=cat.layout.data:
        raise ValueError("Active catalogue changed.")
    with cat.db() as db:
        verify(db,cat.catalogue_id)
    changed={k:inventory(getattr(cat.layout,k)) for k in NAMES if getattr(cat.layout,k)!=getattr(new,k)}
    required=sum(p.stat().st_size for paths in changed.values() for p in paths)
    if free_bytes(parent)<required+MIN_FREE:
        raise ValueError("Insufficient destination space for a verified copy.")
    retired=list(conf.get("retired_storage",[]))
    for key,paths in changed.items():
        old=getattr(cat.layout,key)
        proof=fingerprint(old,paths)
        copy_root(cat,key,old,getattr(new,key),paths)
        if fingerprint(old,inventory(old))!=proof:
            raise ValueError("Files changed during copying. Quit other instances before moving.")
        retired.append(dict(id=uuid4().hex,path=str(old),scope=key,proof=proof,
                            identity=identity(old.stat()),size=sum(p.stat().st_size for p in paths)))
    updated=dict(conf,cache=str(new.cache),scratch=str(new.scratch),profile=str(new.profile),
                 last_move=plan["token"],retired_storage=retired,
                 move_notice="Storage move verified. Check your albums before reclaiming space.")
    # One atomic switch. With unchanged Data the settings file itself is the switch.
    write_json(new.data/"settings.json",updated)
    if new.data!=cat.layout.data:
        if read(new.data/"settings.json")!=updated:
            raise ValueError("Could not verify migrated settings.")
        write_json(pointer,dict(current,data=str(new.data)))


def apply_pending(install,config):
    # Catalogue owns the exclusive instance lock. No background tasks start here.
    cat=Catalogue(install,config)
    try:
        path=config/PENDING
        try:
            migrate(cat,read(path))
        except (OSError,ValueError,sqlite3.Error,KeyError,RuntimeError) as exc:
            detail=str(exc) if isinstance(exc,ValueError) else "Check permissions, available space and drive connections."
            write_json(cat.layout.data/"settings.json",dict(settings(cat),
                move_notice=f"Move stopped. Previous locations remain active. {detail}"))
        path.unlink(missing_ok=True)
    finally:
        cat.close()


def cleanup(cat,receipt):
    if (cat.config/PENDING).exists():
        raise ValueError("Finish or cancel the scheduled move first.")
    conf=settings(cat)
    retired=conf.get("retired_storage",[])
    record=next((r for r in retired if r["id"]==receipt),None)
    if not record:
        raise ValueError("Unknown recovery copy.")
    root=Path(record["path"])
    protected=[cat.config,cat.install,*map(Path,cat.layout.wire().values()),*sources(cat)]
    if root not in cat.retired or any(not disjoint(root,p.resolve()) for p in protected):
        raise ValueError("This folder is still in use.")
    paths=inventory(root)
    if identity(root.stat())!=record["identity"] or fingerprint(root,paths)!=record["proof"]:
        raise ValueError("This copy has changed. No files removed.")
    with cat.db() as db:
        verify(db,cat.catalogue_id)
    key=record["scope"]
    if key=="data" and read(root/"settings.json")["id"]!=cat.catalogue_id:
        raise ValueError("Recovery catalogue identity mismatch.")
    for p in paths:
        rel=p.relative_to(root)
        allowed=(key=="data" and (str(rel) in ("catalogue.sqlite","settings.json")
                 or rel.parts[0]=="backups" and p.suffix==".sqlite"
                 or rel.parts[0]=="logs" and p.suffix==".log")
                 or key=="cache" and str(rel)==f"previews-{cat.catalogue_id}.sqlite"
                 or key=="profile" and rel.parts[0] in ("EBWebView","Default","Crashpad","BrowserMetrics","Local State"))
        if not allowed or p.suffix.lower() in (".jpg",".jpeg",".webp",".png"):
            raise ValueError("Unrecognized files in this copy. Nothing removed.")
    # Never recursively delete a tree. Only remove the enumerated, verified files.
    for p in paths:
        p.unlink()
    for directory,_,_ in os.walk(root,topdown=False):
        Path(directory).rmdir()
    retired.remove(record)
    write_json(cat.layout.data/"settings.json",dict(conf,retired_storage=retired))
    return {"message":"Previous copy removed."}
