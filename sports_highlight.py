# ============================================================
#  Sports Highlight Face Pipeline
#  Requirements:
#    pip install insightface onnxruntime opencv-python-headless
#    pip install scikit-learn numpy twelvelabs
# ============================================================

import cv2
import numpy as np
from pathlib import Path
from collections import defaultdict
from sklearn.cluster import DBSCAN
from sklearn.preprocessing import normalize
from insightface.app import FaceAnalysis


# ─────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────
VIDEO_PATH          = "Trial3.mp4"
OUTPUT_DIR          = Path("face_clusters")

SAMPLE_EVERY_N_SEC  = 0.75
BLUR_THRESHOLD      = 15
MIN_FACE_PX         = 60
MIN_DET_SCORE       = 0.
DBSCAN_EPS          = 0.40
DBSCAN_MIN_SAMPLES  = 2
TOP_N_PER_CLUSTER   = 10
TOP_N_NOISE         = 50   # max number of noise faces to save


# ─────────────────────────────────────────────
# STEP 1 — INIT MODELS
# ─────────────────────────────────────────────
def load_face_model():
    """Load InsightFace buffalo_l with GPU if available, else CPU."""
    app = FaceAnalysis(
        name="buffalo_l",
        providers=["CoreMLExecutionProvider", "CPUExecutionProvider"]
    )
    app.prepare(ctx_id=-1, det_size=(640, 640))
    return app


# ─────────────────────────────────────────────
# STEP 2 — BLUR CHECK
# ─────────────────────────────────────────────
def is_sharp(frame: np.ndarray, threshold: int = BLUR_THRESHOLD) -> bool:
    """Return True if frame is sharp enough for face detection."""
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    return cv2.Laplacian(gray, cv2.CV_64F).var() > threshold


# ─────────────────────────────────────────────
# STEP 3 — FRAME SAMPLING
# ─────────────────────────────────────────────
def sample_sharp_frames(video_path: str) -> list[np.ndarray]:
    """Sample frames at fixed interval, keep only sharp ones."""
    cap = cv2.VideoCapture(video_path)
    fps = cap.get(cv2.CAP_PROP_FPS)
    frame_step = max(1, int(fps * SAMPLE_EVERY_N_SEC))

    frames, frame_id = [], 0
    while cap.isOpened():
        ret, frame = cap.read()
        if not ret:
            break
        if frame_id % frame_step == 0 and is_sharp(frame):
            frames.append(frame)
        frame_id += 1

    cap.release()
    print(f"[Sampling] {frame_id} total frames → {len(frames)} sharp frames kept")
    return frames


# ─────────────────────────────────────────────
# STEP 4 — FACE DETECTION & EMBEDDING
# ─────────────────────────────────────────────
def extract_faces(frames: list[np.ndarray], model) -> tuple[list, list, list]:
    """
    Run InsightFace on each frame.
    Returns:
        crops      — list of face image crops (BGR numpy arrays)
        embeddings — list of 512-d ArcFace embedding vectors
        scores     — list of detection scores
    """
    crops, embeddings, scores = [], [], []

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

    print(f"[Detection] {len(crops)} quality faces extracted from {len(frames)} frames")
    return crops, embeddings, scores


# ─────────────────────────────────────────────
# STEP 5 — DBSCAN CLUSTERING
# ─────────────────────────────────────────────
def cluster_faces(embeddings: list) -> np.ndarray:
    """
    Cluster face embeddings using DBSCAN with cosine distance.
    Returns array of cluster labels (-1 = noise/outlier).
    """
    if len(embeddings) < DBSCAN_MIN_SAMPLES:
        print("[Clustering] Not enough faces to cluster.")
        return np.array([-1] * len(embeddings))

    normed = normalize(np.array(embeddings))
    clt = DBSCAN(
        metric="cosine",
        eps=DBSCAN_EPS,
        min_samples=DBSCAN_MIN_SAMPLES,
        n_jobs=-1
    )
    labels = clt.fit_predict(normed)

    n_people = len(set(labels)) - (1 if -1 in labels else 0)
    n_noise = list(labels).count(-1)
    print(f"[Clustering] {n_people} unique people found | {n_noise} noise faces discarded")
    return labels


# ─────────────────────────────────────────────
# STEP 6 — PICK REPRESENTATIVE CROPS
# ─────────────────────────────────────────────
def get_representative_crops(
    crops: list, scores: list, labels: np.ndarray
) -> dict[int, list[np.ndarray]]:
    """
    For each cluster, pick the top-N face crops by detection score.
    Returns: { person_id: [crop1, crop2, crop3] }
    """
    cluster_data = defaultdict(list)
    for idx, label in enumerate(labels):
        if label == -1:
            continue
        cluster_data[label].append((scores[idx], crops[idx]))

    representatives = {}
    for person_id, face_list in cluster_data.items():
        top = sorted(face_list, key=lambda x: x[0], reverse=True)[:TOP_N_PER_CLUSTER]
        representatives[person_id] = [crop for _, crop in top]

    return representatives


def get_noise_crops(
    crops: list, scores: list, labels: np.ndarray
) -> list[np.ndarray]:
    """
    Pick top-N noise/outlier face crops by detection score.
    """
    noise_faces = [
        (scores[idx], crops[idx])
        for idx, label in enumerate(labels)
        if label == -1
    ]
    top_noise = sorted(noise_faces, key=lambda x: x[0], reverse=True)[:TOP_N_NOISE]
    return [crop for _, crop in top_noise]


# ─────────────────────────────────────────────
# STEP 7 — SAVE CROPS TO DISK
# ─────────────────────────────────────────────
def _prepare_crop(crop: np.ndarray) -> np.ndarray:
    h, w = crop.shape[:2]
    if h < 128 or w < 128:
        scale = 128 / min(h, w)
        crop = cv2.resize(
            crop,
            (int(w * scale), int(h * scale)),
            interpolation=cv2.INTER_LANCZOS4
        )
    return crop


def save_clustered_crops(
    representatives: dict[int, list[np.ndarray]],
    noise_crops: list[np.ndarray]
) -> tuple[dict[int, list[str]], list[str]]:
    """
    Save clustered faces under:
      face_clusters/person_0/
      face_clusters/person_1/
      ...
      face_clusters/noise/

    Returns:
      saved_paths: { person_id: [filepath1, ...] }
      noise_paths: [filepath1, filepath2, ...]
    """
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    saved_paths = {}
    for person_id, face_crops in representatives.items():
        person_dir = OUTPUT_DIR / f"person_{person_id}"
        person_dir.mkdir(parents=True, exist_ok=True)

        paths = []
        for i, crop in enumerate(face_crops):
            crop = _prepare_crop(crop)
            path = str(person_dir / f"ref_{i}.jpg")
            cv2.imwrite(path, crop)
            paths.append(path)

        saved_paths[person_id] = paths
        print(f"  Person {person_id}: {len(paths)} reference images saved → {person_dir}")

    noise_dir = OUTPUT_DIR / "noise"
    noise_dir.mkdir(parents=True, exist_ok=True)

    noise_paths = []
    for i, crop in enumerate(noise_crops):
        crop = _prepare_crop(crop)
        path = str(noise_dir / f"noise_{i}.jpg")
        cv2.imwrite(path, crop)
        noise_paths.append(path)

    print(f"  Noise: {len(noise_paths)} face images saved → {noise_dir}")
    return saved_paths, noise_paths


def run_pipeline(video_path: str):
    print("=" * 55)
    print(" Face Detection + Clustering Only")
    print("=" * 55)

    model = load_face_model()
    frames = sample_sharp_frames(video_path)
    crops, embeddings, scores = extract_faces(frames, model)
    labels = cluster_faces(embeddings)

    reps = get_representative_crops(crops, scores, labels)
    noise_crops = get_noise_crops(crops, scores, labels)

    paths, noise_paths = save_clustered_crops(reps, noise_crops)

    print("\n[Done] Face clusters ready:")
    for person_id, img_paths in paths.items():
        print(f"  Person {person_id}: {img_paths}")
    print(f"  Noise: {noise_paths}")

    return {
        "people": paths,
        "noise": noise_paths,
    }


# ─────────────────────────────────────────────
# ENTRY POINT
# ─────────────────────────────────────────────
if __name__ == "__main__":
    highlights = run_pipeline(VIDEO_PATH)