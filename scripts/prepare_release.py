"""Validate a new backend build and generate a Tauri resource map and notice inventory."""
from pathlib import Path
from importlib import metadata
import json
import os
import sys
import shutil
import tempfile
import subprocess
import tomllib

ROOT = Path(__file__).resolve().parents[1]
DESKTOP = ROOT/"apps"/"desktop"
STAGE = ROOT/".cache"/"m10"
CARGO = Path(os.environ.get("CARGO_HOME", Path.home()/".cargo"))
texts = {}
packages = []


def collect(name, version, license_id, paths):
    included=[]
    for path in paths:
        if path.is_file() and path.name.lower().startswith(("license","notice","copying","licence","ofl")):
            text=path.read_text("utf8",errors="replace")
            if text not in texts:
                texts[text]=len(texts)+1
            included.append(str(texts[text]))
    packages.append(f"{name} {version} | {license_id or 'check upstream'} | texts {','.join(included) or 'review'}")


def notices(destination):
    for spec in (ROOT/"backend"/"requirements.lock").read_text().splitlines():
        name, version=spec.split("==")
        dist=metadata.distribution(name)
        if dist.version!=version:
            raise ValueError("Unexpected version of "+name)
        collect(name,version,dist.metadata.get("License-Expression") or dist.metadata.get("License"),
                (Path(dist.locate_file(p)) for p in dist.files or []))
    collect("Python",sys.version.split()[0],"PSF",[Path(sys.base_prefix)/"LICENSE.txt"])
    for key,pkg in json.loads((DESKTOP/"package-lock.json").read_text())["packages"].items():
        if not key or pkg.get("dev"):
            continue
        collect(key.split("node_modules/")[-1],pkg.get("version",""),pkg.get("license"),(DESKTOP/key).glob("*"))
    registries=list((CARGO/"registry"/"src").glob("*"))
    for pkg in tomllib.loads((DESKTOP/"src-tauri"/"Cargo.lock").read_text())["package"]:
        if not pkg.get("source"):
            continue
        name, version=pkg["name"],pkg["version"]
        crate=next((p/(name+"-"+version) for p in registries if (p/(name+"-"+version)/"Cargo.toml").exists()),None)
        license_id=tomllib.loads((crate/"Cargo.toml").read_text("utf8"))["package"].get("license") if crate else None
        collect(name,version,license_id,crate.glob("*") if crate else [])
    with destination.open("w",encoding="utf8") as out:
        print("Lockfile inventory, including development and platform-specific entries. Review transitive notices.",file=out)
        for row in sorted(packages):
            print(row,file=out)
        for text, index in texts.items():
            print("\nLicense text",index,"\n",text,file=out)
    print(len(packages),"inventory entries,",len(texts),"license texts")


if __name__=="__main__":
    bundle=Path((STAGE/"bundle.txt").read_text("utf8")).resolve(strict=True)
    if bundle.parent.parent.parent!=STAGE or bundle.name!="FaceGallery-Backend":
        raise ValueError("Unexpected staging directory")
    if not (bundle/"FaceGallery-Backend.exe").is_file():
        raise ValueError("Missing frozen backend")
    # Omit unused video codecs and scikit-learn example datasets from the release.
    stage = Path(tempfile.mkdtemp(prefix="resources-",dir=STAGE))
    clean = stage/"Backend"
    def skip(directory,names):
        if Path(directory).name=="sklearn":
            return {"datasets"}
        return {name for name in names if name.lower().startswith("opencv_videoio_ffmpeg")}
    if any(p.is_symlink() for p in bundle.rglob("*")):
        raise ValueError("Linked build resource")
    shutil.copytree(bundle,clean,ignore=skip)
    bundle=clean
    subprocess.run([bundle/"FaceGallery-Backend.exe","verify"],check=True,cwd=stage)
    for path in bundle.rglob("*"):
        if path.is_symlink() or path.suffix.lower() in (".db",".sqlite",".jpg",".jpeg",".webp",".log",".env"):
            raise ValueError("Unexpected private or linked resource")
    inventory=STAGE/"licenses.txt"
    notices(inventory)
    resources={bundle.as_posix()+"/":"Backend/",inventory.as_posix():"Notices/licenses.txt",
               (ROOT/"LICENSE").as_posix():"Notices/FaceGallery-LICENSE.txt",
               (ROOT/"THIRD_PARTY_NOTICES.md").as_posix():"Notices/THIRD_PARTY_NOTICES.md"}
    config=dict(mainBinaryName="FaceGallery",bundle=dict(active=True,resources=resources))
    (STAGE/"release.json").write_text(json.dumps(config),encoding="utf8")
