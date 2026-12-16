"""First-run storage contract shared by the native picker and service."""

import json
import os
import shutil
import tempfile
from contextlib import ExitStack
from dataclasses import asdict, dataclass
from pathlib import Path
from uuid import uuid4

from filelock import FileLock


MIB = 1024**2
MIN_FREE = 64 * MIB  # Startup headroom, independent of future library size.


def existing_parent(path: Path) -> Path:
    while not path.exists() and path != path.parent:
        path = path.parent
    return path


def free_bytes(path: Path) -> int:
    return shutil.disk_usage(existing_parent(path)).free


def write_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(json.dumps(value, ensure_ascii=False).encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            stream.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


@dataclass(frozen=True)
class Layout:
    data: Path
    cache: Path
    scratch: Path
    profile: Path

    @classmethod
    def proposed(cls, data_parent: Path, cache_parent: Path):
        return cls(data_parent / "Data", cache_parent / "ImageCache",
                   cache_parent / "Scratch", cache_parent / "WebView2")

    def wire(self):
        return {key: str(path) for key, path in asdict(self).items()}

    def validate(self, install: Path, bootstrap: Path) -> None:
        roots = []
        for path in (*asdict(self).values(), install, bootstrap):
            if not path.is_absolute():
                raise ValueError("Storage locations must be absolute.")
            resolved = path.resolve()
            if resolved == Path(resolved.anchor):
                raise ValueError("Choose dedicated directories below a drive root.")
            if any(resolved.is_relative_to(p) or p.is_relative_to(resolved) for p in roots):
                raise ValueError("Storage locations must be separate directories.")
            roots.append(resolved)


def check_volume(path: Path) -> None:
    if os.name == "nt":
        import ctypes
        if ctypes.windll.kernel32.GetDriveTypeW(str(path.resolve().anchor)) not in (2, 3):
            raise ValueError("Choose a local writable drive.")
    if free_bytes(path) < MIN_FREE:
        raise ValueError("Insufficient free space for startup (64 MiB required).")


def recommended_parent(install: Path, config: Path) -> Path | None:
    """Keep development storage outside target/ and use a sibling for installed builds."""
    project = Path(__file__).resolve().parents[2]
    if os.environ.get("FPM_DEV_HOME"):
        parent = config.parent / "local-data"
    elif install.is_relative_to(project / "apps/desktop/src-tauri/target"):
        parent = project / "local-data"
    else:
        parent = install.parent / "Face Photo Manager Storage"
    try:
        if parent.resolve()!=parent or (parent.exists() and not parent.is_dir()):
            return None
        check_volume(parent)
        Layout.proposed(parent,parent).validate(install,config)
        with tempfile.TemporaryFile(dir=existing_parent(parent)):
            pass
        return parent
    except (OSError,ValueError,RuntimeError):
        return None


def initialize(layout: Layout, install: Path, config: Path) -> Layout:
    layout.validate(install, config)
    config.mkdir(parents=True, exist_ok=True)
    with FileLock(str(config / "setup.lock"), timeout=3):
        if (config / "bootstrap.json").exists():
            return restore(install, config)
        for path in asdict(layout).values():
            check_volume(path)
            if path.exists() and any(path.iterdir()):
                raise ValueError("Choose an empty application directory.")
        for path in asdict(layout).values():
            path.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryFile(dir=path):
                pass
        catalogue = uuid4().hex
        # A failed pointer write must leave the first-run selection usable for retry.
        with ExitStack() as rollback:
            for name in ("logs", "backups"):
                folder = layout.data / name
                folder.mkdir()
                rollback.callback(folder.rmdir)
            settings = layout.data / "settings.json"
            write_json(settings, {"version": 1, "id": catalogue, "cache": str(layout.cache)})
            rollback.callback(settings.unlink)
            write_json(config / "bootstrap.json",
                       {"version": 1, "id": catalogue, "data": str(layout.data)})
            rollback.pop_all()
    return layout


def restore(install: Path, config: Path) -> Layout:
    pointer = json.loads((config / "bootstrap.json").read_text("utf-8"))
    data = Path(pointer["data"])
    settings = json.loads((data / "settings.json").read_text("utf-8"))
    if pointer["version"] != 1 or settings["version"] != 1 or settings["id"] != pointer["id"]:
        raise ValueError("The selected catalogue could not be verified.")
    cache = Path(settings["cache"])
    layout = Layout(data, cache, Path(settings.get("scratch", cache.parent / "Scratch")),
                    Path(settings.get("profile", cache.parent / "WebView2")))
    layout.validate(install, config)
    for path in asdict(layout).values():
        if not path.is_dir():
            raise ValueError("A selected storage directory is unavailable.")
        check_volume(path)
        with tempfile.TemporaryFile(dir=path):
            pass
    return layout
