import os
from collections import defaultdict

from utils.helpers import ensure_directory

# Suppress Albumentations' optional network version check during InsightFace import.
os.environ.setdefault("NO_ALBUMENTATIONS_UPDATE", "1")

SAMPLE_EVERY_N_SEC = 0.75
BLUR_THRESHOLD = 15
MIN_FACE_PX = 60
MIN_DET_SCORE = 0.30
DBSCAN_EPS = 0.40
DBSCAN_MIN_SAMPLES = 2
TOP_N_PER_CLUSTER = 10
DEFAULT_AUTO_SELECT_COUNT = 5

_IMPORT_ERROR = None

try:
    import cv2
    import numpy as np
    from insightface.app import FaceAnalysis
    from sklearn.cluster import DBSCAN
    from sklearn.preprocessing import normalize
except ImportError as error:  # pragma: no cover - exercised only when deps are missing
    cv2 = None
    np = None
    FaceAnalysis = None
    DBSCAN = None
    normalize = None
    _IMPORT_ERROR = error


def ensure_face_dependencies():
    if _IMPORT_ERROR is not None:
        raise RuntimeError(
            "Face clustering dependencies are not installed. "
            "Install the packages from requirements.txt to use player entity search."
        ) from _IMPORT_ERROR


def load_face_model():
    ensure_face_dependencies()
    providers = ["CPUExecutionProvider"]
    try:
        import onnxruntime as ort

        available = set(ort.get_available_providers())
        if "CoreMLExecutionProvider" in available:
            providers = ["CoreMLExecutionProvider", "CPUExecutionProvider"]
    except Exception:
        providers = ["CPUExecutionProvider"]

    app = FaceAnalysis(name="buffalo_l", providers=providers)
    app.prepare(ctx_id=-1, det_size=(640, 640))
    return app


def is_sharp(frame, threshold=BLUR_THRESHOLD):
    ensure_face_dependencies()
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    return cv2.Laplacian(gray, cv2.CV_64F).var() > threshold


def sample_sharp_frames(video_path):
    ensure_face_dependencies()
    cap = cv2.VideoCapture(video_path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 1
    frame_step = max(1, int(fps * SAMPLE_EVERY_N_SEC))

    frames = []
    frame_id = 0
    while cap.isOpened():
        ret, frame = cap.read()
        if not ret:
            break
        if frame_id % frame_step == 0 and is_sharp(frame):
            frames.append(frame)
        frame_id += 1

    cap.release()
    return frames


def extract_faces(frames, model):
    ensure_face_dependencies()
    crops = []
    embeddings = []
    scores = []

    for frame in frames:
        faces = model.get(frame)
        for face in faces:
            x1, y1, x2, y2 = face.bbox.astype(int)
            x1, y1 = max(0, x1), max(0, y1)
            x2, y2 = min(frame.shape[1], x2), min(frame.shape[0], y2)
            w, h = x2 - x1, y2 - y1

            if w < MIN_FACE_PX or h < MIN_FACE_PX:
                continue
            if face.det_score < MIN_DET_SCORE:
                continue

            crop = frame[y1:y2, x1:x2].copy()
            if crop.size == 0:
                continue

            crops.append(crop)
            embeddings.append(face.embedding)
            scores.append(float(face.det_score))

    return crops, embeddings, scores


def cluster_faces(embeddings):
    ensure_face_dependencies()
    if len(embeddings) < DBSCAN_MIN_SAMPLES:
        return np.array([-1] * len(embeddings))

    normed = normalize(np.array(embeddings))
    clt = DBSCAN(metric="cosine", eps=DBSCAN_EPS, min_samples=DBSCAN_MIN_SAMPLES, n_jobs=-1)
    return clt.fit_predict(normed)


def get_representative_crops(crops, scores, labels):
    cluster_data = defaultdict(list)
    for idx, label in enumerate(labels):
        if label == -1:
            continue
        cluster_data[int(label)].append((scores[idx], crops[idx]))

    representatives = {}
    for person_id, face_list in cluster_data.items():
        top = sorted(face_list, key=lambda item: item[0], reverse=True)[:TOP_N_PER_CLUSTER]
        representatives[person_id] = {
            "crops": [crop for _, crop in top],
            "scores": [float(score) for score, _ in top],
            "sample_count": len(face_list),
            "quality_score": round(sum(score for score, _ in top) / max(len(top), 1), 4),
        }
    return representatives


def _save_crop(path, crop):
    ensure_face_dependencies()
    h, w = crop.shape[:2]
    output = crop
    if h < 128 or w < 128:
        scale = 128 / min(h, w)
        output = cv2.resize(
            crop,
            (int(w * scale), int(h * scale)),
            interpolation=cv2.INTER_LANCZOS4,
        )
    cv2.imwrite(path, output)
    return {"path": path, "width": int(output.shape[1]), "height": int(output.shape[0])}


def save_face_candidates(representatives, output_dir, auto_select_count=DEFAULT_AUTO_SELECT_COUNT):
    ensure_directory(output_dir)
    face_candidates = []
    for group_id, group_data in sorted(representatives.items()):
        group_dir = os.path.join(output_dir, f"group_{group_id}")
        ensure_directory(group_dir)

        image_records = []
        for index, crop in enumerate(group_data["crops"]):
            crop_path = os.path.join(group_dir, f"ref_{index}.jpg")
            crop_info = _save_crop(crop_path, crop)
            crop_info["selected_by_default"] = index < auto_select_count
            crop_info["score"] = group_data["scores"][index]
            image_records.append(crop_info)

        face_candidates.append(
            {
                "group_id": f"group_{group_id}",
                "thumbnail_paths": [record["path"] for record in image_records],
                "image_paths": [record["path"] for record in image_records],
                "images": image_records,
                "sample_count": group_data["sample_count"],
                "quality_score": group_data["quality_score"],
                "selected": False,
            }
        )
    return face_candidates


def detect_face_candidates(video_path, output_dir):
    model = load_face_model()
    frames = sample_sharp_frames(video_path)
    crops, embeddings, scores = extract_faces(frames, model)
    labels = cluster_faces(embeddings)
    representatives = get_representative_crops(crops, scores, labels)
    return save_face_candidates(representatives, output_dir)
