"""Offline YuNet inference. Model weights are loaded only on demand."""
import hashlib
import json
from pathlib import Path

from PIL import Image

MODELS = Path(__file__).resolve().parents[1] / "models"
MANIFEST = json.loads((MODELS / "manifest.json").read_text("utf-8"))
MODEL = MODELS / MANIFEST["artifact"]
VERSION = hashlib.sha256(json.dumps(MANIFEST, sort_keys=True).encode()).hexdigest()
# Retry policy is additive. Existing boxes, landmarks and cached results stay compatible.
RETRY = {"version": 1, "edges": [640, 320], "quarter_turns_ccw": [0, 2, 1, 3],
         "upright_margin": 0.03}


def verify(path, manifest=MANIFEST, *, load=False):
    if path.is_file() and path.stat().st_size == manifest["bytes"]:
        with path.open("rb") as stream:
            if load:
                # Windows OpenCV can fail to open Unicode paths. Pass the exact
                # verified bytes to its in-memory ONNX loader instead.
                import numpy as np
                data = stream.read(manifest["bytes"] + 1)
                if hashlib.sha256(data).hexdigest() == manifest["sha256"]:
                    return np.frombuffer(data, dtype=np.uint8)
            elif hashlib.file_digest(stream, "sha256").hexdigest() == manifest["sha256"]:
                return
    raise ValueError(f"{manifest['name']} model missing or damaged. Run scripts/verify_models.py --download.")


def prepare(path, edge):
    import cv2
    import numpy as np

    with Image.open(path, formats=("JPEG", "PNG", "WEBP")) as header:
        width, height = header.size
        if width * height > 60_000_000:
            raise ValueError("Image exceeds the 60 MP detection limit.")
        orientation = header.getexif().get(274, 1)
    # Explicitly handle all eight EXIF orientations, including mirrored PNGs.
    bgr = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION)
    if bgr is None or bgr.shape[:2] != (height, width):
        raise ValueError("Unable to decode the source image.")
    if orientation in (5, 6, 7, 8):
        bgr = bgr.transpose(1, 0, 2)
        width, height = height, width
    if orientation in (2, 3, 6, 7):
        bgr = bgr[:, ::-1]
    if orientation in (3, 4, 7, 8):
        bgr = bgr[::-1]
    return resize(bgr, edge), width, height


def resize(bgr, edge):
    import cv2
    import numpy as np
    height, width = bgr.shape[:2]
    if edge is not None and max(width, height) > edge:
        scale = edge / max(width, height)
        size = (max(1, round(width * scale)), max(1, round(height * scale)))
        bgr = cv2.resize(bgr, size, interpolation=cv2.INTER_AREA)
    return np.ascontiguousarray(bgr)


def coordinates(rows, size, original):
    import numpy as np

    if rows is None:
        return []
    width, height = original
    sx, sy = width / size[0], height / size[1]
    faces = []
    for row in rows:
        if len(row) != 15 or not np.isfinite(row).all():
            continue
        x, y, w, h, *points, score = map(float, row)
        left, top = max(0, x*sx), max(0, y*sy)
        right, bottom = min(width, (x+w)*sx), min(height, (y+h)*sy)
        landmarks = [[a*sx, b*sy] for a, b in zip(points[::2], points[1::2])]
        if (right <= left or bottom <= top or not 0 <= score <= 1 or
                any(not (0 <= a < width and 0 <= b < height) for a, b in landmarks)):
            continue
        faces.append((left, top, right-left, bottom-top, score, landmarks))
    return faces


def unrotate(faces, turns, width, height):
    """Map half-open box edges and pixel-center landmarks back to the displayed photo."""
    result = []
    for x, y, w, h, score, points in faces:
        if turns == 1:
            box = (width-y-h, x, h, w)
            points = [[width-1-b, a] for a,b in points]
        elif turns == 2:
            box = (width-x-w, height-y-h, w, h)
            points = [[width-1-a, height-1-b] for a,b in points]
        else:
            box = (y, height-x-w, h, w)
            points = [[b, height-1-a] for a,b in points]
        left, top, bw, bh = box
        if all(0 <= a < width and 0 <= b < height for a,b in points):
            result.append((max(0,left), max(0,top), bw, bh, score, points))
    return result


class Detector:
    def __init__(self):
        weights = verify(MODEL, load=True)
        import cv2
        p = MANIFEST["parameters"]
        self.engine = cv2.FaceDetectorYN.create(
            "onnx", weights, [], (320, 320), p["score"], p["nms"], p["top_k"],
            cv2.dnn.DNN_BACKEND_OPENCV, cv2.dnn.DNN_TARGET_CPU)

    def _pass(self, image, original):
        size = image.shape[1], image.shape[0]
        self.engine.setInputSize(size)
        _, rows = self.engine.detect(image)
        return coordinates(rows, size, original)

    def detect(self, source):
        import numpy as np

        if isinstance(source, (str, Path)):
            source = prepare(source, None)[0]
        height, width = source.shape[:2]
        image = resize(source, MANIFEST["parameters"]["max_edge"])
        faces = self._pass(image, (width, height))
        if faces:
            return width, height, faces

        # Large close-ups can exceed YuNet's useful scale. Prefer an upright
        # match before trying rotations on photos with missing orientation tags.
        sizes = {min(edge, max(width,height)) for edge in RETRY["edges"]}
        reduced = [resize(source, edge) for edge in sorted(sizes, reverse=True)]
        best, best_score = [], 0
        for turns in RETRY["quarter_turns_ccw"]:
            for small in reduced:
                if not turns and small.shape == image.shape:
                    continue
                rotated = np.ascontiguousarray(np.rot90(small, turns))
                original = (height, width) if turns % 2 else (width, height)
                faces = self._pass(rotated, original)
                if faces and turns:
                    faces = unrotate(faces, turns, width, height)
                # A rotated face can trigger a weak upright hit with swapped
                # landmarks. Choose one coherent pass, never combine duplicates.
                score = max((f[4] for f in faces), default=0)
                if not turns:
                    score += RETRY["upright_margin"]
                if faces and score > best_score:
                    best, best_score = faces, score
        return width, height, best
