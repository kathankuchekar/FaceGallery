"""CPU SFace alignment and normalized, little-endian float32 storage."""
import hashlib
import json

from .detector import MODELS, verify

MANIFEST = json.loads((MODELS / "sface-manifest.json").read_text("utf-8"))
MODEL = MODELS / MANIFEST["artifact"]
PIPELINE = hashlib.sha256(json.dumps(
    {k: MANIFEST[k] for k in ("runtime", "preprocessing", "dimensions", "dtype")},
    sort_keys=True).encode()).hexdigest()
VERSION = (MANIFEST["name"], MANIFEST["sha256"], PIPELINE)


def normalized(features):
    import numpy as np
    values = np.asarray(features, dtype=np.float64).reshape(-1)
    if values.size != 128 or not np.isfinite(values).all():
        raise ValueError("Invalid SFace feature vector.")
    length = np.linalg.norm(values)
    if not np.isfinite(length) or length < 1e-12:
        raise ValueError("Invalid SFace feature magnitude.")
    return (values / length).astype("<f4").tobytes()


def detection_row(face, shape):
    import numpy as np
    h, w = shape[:2]
    pts = np.asarray(json.loads(face["landmarks"]), dtype=np.float32)
    if (pts.shape != (5, 2) or not np.isfinite(pts).all() or (pts < 0).any()
            or (pts >= [w,h]).any() or np.linalg.norm(pts[0]-pts[1]) < 1
            or np.unique(pts, axis=0).shape[0] != 5
            or np.linalg.matrix_rank(pts-pts.mean(axis=0)) < 2):
        raise ValueError("Unusable facial landmarks.")
    row = np.array([face["x"],face["y"],face["width"],face["height"],
                    *pts.ravel(),face["confidence"]], dtype=np.float32)
    x,y,bw,bh = row[:4]
    if (not np.isfinite(row).all() or min(bw,bh) <= 0 or min(x,y) < 0
            or x+bw > w+.01 or y+bh > h+.01 or not 0 <= row[-1] <= 1):
        raise ValueError("Invalid face rectangle.")
    return row.reshape(1,15)


class Embedder:
    def __init__(self):
        weights = verify(MODEL, MANIFEST, load=True)
        import cv2
        self.engine = cv2.FaceRecognizerSF.create("onnx", weights, [],
            cv2.dnn.DNN_BACKEND_OPENCV, cv2.dnn.DNN_TARGET_CPU)

    def align(self, image, face):
        aligned = self.engine.alignCrop(image, detection_row(face, image.shape))
        if aligned is None or aligned.shape != (112,112,3):
            raise ValueError("Face alignment failed.")
        return aligned

    def extract(self, image, face):
        return normalized(self.engine.feature(self.align(image, face)))
