"""Cross-check the unsigned solid-zlib NSIS payload without installing or extracting it."""
from hashlib import file_digest, sha256
from pathlib import Path
import json
import re
import struct
import zlib

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "apps/desktop/src-tauri/target/release"


def payload_digests(installer):
    # One raw deflate stream of length-prefixed NSIS blocks. Stream large
    # resources (including the offline WebView2 installer) in bounded chunks.
    with installer.open("rb") as stream:
        header = stream.read(1024 * 1024)
        start = header.find(b"\xef\xbe\xad\xdeNullsoftInst") - 4
        if start < 0:
            raise ValueError("Missing NSIS header")
        stream.seek(start + 28)
        decoder = zlib.decompressobj(-15)
        remaining = 0
        prefix = b""
        seen = set()
        while not decoder.eof:
            data = decoder.unconsumed_tail or stream.read(256 * 1024)
            if not data:
                raise ValueError("Incomplete installer")
            buf = memoryview(decoder.decompress(data, 1024 * 1024))
            while buf:
                if not remaining:
                    take = min(4 - len(prefix), len(buf))
                    prefix += bytes(buf[:take])
                    buf = buf[take:]
                    if len(prefix) < 4:
                        continue
                    remaining, = struct.unpack("<I", prefix)
                    prefix = b""
                    digest = sha256()
                part = buf[:remaining]
                digest.update(part)
                remaining -= len(part)
                buf = buf[len(part):]
                if not remaining:
                    seen.add(digest.digest())
        if remaining or prefix:
            raise ValueError("Malformed installer block")
        return seen


def verify(installer=None):
    config = json.loads((ROOT / ".cache/m10/release.json").read_text("utf8"))
    script = (RELEASE / "nsis/x64/installer.nsi").read_text("utf8")
    runtime = re.search(r'!define WEBVIEW2INSTALLERPATH "([^"]+)"', script)
    if not runtime or '!define INSTALLWEBVIEW2MODE "offlineInstaller"' not in script:
        raise ValueError("Expected offline WebView2 installer")
    installer = installer or RELEASE / "bundle/nsis/FaceGallery_0.2.3_x64-setup.exe"
    seen = payload_digests(installer)
    paths = [RELEASE / "FaceGallery.exe", Path(runtime[1])]
    for source in config["bundle"]["resources"]:
        path = Path(source)
        if path.is_dir():
            paths.extend(p for p in path.rglob("*") if p.is_file())
        else:
            paths.append(path)
    for path in paths:
        with path.open("rb") as stream:
            if file_digest(stream, "sha256").digest() not in seen:
                raise ValueError(f"Missing or changed installer content: {path.name}")
    print(f"Verified content hashes of {len(paths)} installer inputs including offline WebView2.")


if __name__ == "__main__":
    verify()
