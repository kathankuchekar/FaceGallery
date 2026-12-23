"""Allow only the desktop's three private entry points and a package self-test."""
import multiprocessing
import runpy
import sys


def main():
    multiprocessing.freeze_support()
    if len(sys.argv) < 2:
        raise SystemExit(2)
    entry = sys.argv.pop(1)
    if entry == "verify":
        import cv2
        import numpy as np
        import tkinter
        from sklearn.cluster import AgglomerativeClustering
        from app.detector import Detector
        from app.embedder import Embedder, normalized
        Detector().engine.detect(np.zeros((320, 320, 3), dtype=np.uint8))
        normalized(Embedder().engine.feature(np.zeros((112, 112, 3), dtype=np.uint8)))
        AgglomerativeClustering(n_clusters=2).fit([[0], [1], [5]])
        print("Backend verified", cv2.__version__, tkinter.TclVersion)
        return
    if entry not in ("app.setup", "app.picker", "app.service"):
        raise SystemExit(2)
    if entry == "app.setup":
        try:
            from app import detector, embedder
            detector.verify(detector.MODEL)
            detector.verify(embedder.MODEL, embedder.MANIFEST)
        except (OSError, KeyError, ValueError, ImportError):
            from tkinter import messagebox
            messagebox.showerror("FaceGallery", "Recognition files are missing or damaged. Repair the installation before continuing.")
            raise SystemExit(3)
    runpy.run_module(entry, run_name="__main__")


if __name__ == "__main__":
    main()
