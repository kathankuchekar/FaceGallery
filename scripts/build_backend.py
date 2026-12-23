"""Create a Windows one-folder build in a new, ignored staging directory."""
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT/"backend"
TOOLS = ROOT/".cache"/"m10"/"tools"


def main():
    if os.name != "nt" or sys.version_info[:2] != (3,11):
        raise SystemExit("Build with the Windows Python 3.11 project environment")
    stage = TOOLS.parent
    stage.mkdir(parents=True, exist_ok=True)
    for spec in (BACKEND/"build-requirements.lock").read_text().splitlines():
        name, version = spec.split("==")
        dist = next(importlib.metadata.distributions(name=name,path=[str(TOOLS)]),None)
        if not dist or dist.version != version:
            raise SystemExit(f"Install pinned build tool {spec} in {TOOLS}")
    subprocess.run([sys.executable, str(ROOT/"scripts/verify_models.py")], check=True)
    work = Path(tempfile.mkdtemp(prefix="bundle-",dir=stage))
    env = dict(os.environ,PYTHONPATH=str(TOOLS),PYINSTALLER_CONFIG_DIR=str(stage/"pyinstaller"))
    command = [sys.executable,"-m","PyInstaller","--onedir","--noupx","--name","FaceGallery-Backend",
               "--specpath",str(work),"--workpath",str(work/"work"),"--distpath",str(work/"dist"),
               "--paths",str(BACKEND),"--exclude-module","pytest","--exclude-module","IPython",
               "--hidden-import","app.setup","--hidden-import","app.picker","--hidden-import","app.service",
               "--collect-submodules","uvicorn","--log-level","WARN"]
    for sql in sorted((BACKEND/"app").glob("schema*.sql")):
        command.extend(["--add-data", f"{sql};app"])
    models = BACKEND/"models"
    for name in ("manifest.json","sface-manifest.json"):
        doc = models/name
        for path in (doc, models/json.loads(doc.read_text())["artifact"]):
            command.extend(["--add-data", f"{path};models"])
    for name in ("SFace-LICENSE.txt","YuNet-LICENSE.txt"):
        command.extend(["--add-data",f"{models/name};models"])
    subprocess.run([*command,str(BACKEND/"desktop_backend.py")],env=env,cwd=ROOT,check=True)
    bundle = work/"dist"/"FaceGallery-Backend"
    subprocess.run([str(bundle/"FaceGallery-Backend.exe"),"verify"],cwd=work,check=True)
    (stage/"bundle.txt").write_text(str(bundle),encoding="utf8")
    print("Verified bundle:",bundle)


if __name__=="__main__":
    main()
