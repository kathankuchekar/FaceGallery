"""Verify locally by default. Download only when explicitly requested."""
import argparse
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.detector import Detector, MANIFEST, MODEL, verify
from app import embedder


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    for path, manifest in ((MODEL, MANIFEST), (embedder.MODEL, embedder.MANIFEST)):
        try:
            verify(path, manifest)
            continue
        except ValueError:
            if not args.download:
                raise
        url = ("https://media.githubusercontent.com/media/opencv/opencv_zoo/"
               "{revision}/{directory}/{artifact}").format(**manifest)
        with urlopen(url, timeout=60) as response:
            data = response.read(manifest["bytes"] + 1)
        with NamedTemporaryFile(dir=path.parent, delete=False) as file:
            tmp = Path(file.name)
        try:
            tmp.write_bytes(data)
            verify(tmp, manifest)
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)
    detector = Detector()
    import cv2
    import numpy as np
    detector.engine.detect(np.zeros((320, 320, 3), dtype=np.uint8))
    print("Verified", MODEL.name, MANIFEST["sha256"], "OpenCV", cv2.__version__, "CPU")
    recognizer = embedder.Embedder()
    embedder.normalized(recognizer.engine.feature(np.zeros((112,112,3), dtype=np.uint8)))
    print("Verified", embedder.MODEL.name, embedder.MANIFEST["sha256"], "CPU")


if __name__ == "__main__":
    main()
