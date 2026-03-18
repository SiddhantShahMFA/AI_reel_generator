import hashlib
import json
import os
from datetime import datetime, timezone

from utils.helpers import ensure_directory

SESSION_DIR = os.path.join("data", "player_entity_sessions")
FACE_DIR = os.path.join("data", "player_entity_faces")
JOB_NAMES = (
    "indexing",
    "extracting_faces",
    "entity_creation",
    "entity_search",
    "highlight_assembly",
)


def _timestamp_now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _safe_name(value):
    text = str(value or "").strip()
    cleaned = "".join(character if character.isalnum() else "_" for character in text).strip("_")
    return cleaned or "session"


def _hash_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def default_player_entity_session_file(video_path, session_dir=None):
    session_dir = session_dir or SESSION_DIR
    base_name = _safe_name(os.path.splitext(os.path.basename(video_path))[0])
    return os.path.join(session_dir, f"{base_name}.player_entity.json")


def default_player_entity_face_dir(video_path, face_dir=None):
    face_dir = face_dir or FACE_DIR
    base_name = _safe_name(os.path.splitext(os.path.basename(video_path))[0])
    return os.path.join(face_dir, base_name)


def _empty_job(name):
    timestamp = _timestamp_now()
    return {
        "name": name,
        "status": "pending",
        "attempt_count": 0,
        "can_retry": True,
        "last_error": "",
        "updated_at": timestamp,
    }


def build_player_entity_session(video_path, sport="football"):
    timestamp = _timestamp_now()
    session_id = os.path.splitext(os.path.basename(video_path))[0]
    file_hash = _hash_file(video_path) if os.path.exists(video_path) else ""
    return {
        "session_id": session_id,
        "created_at": timestamp,
        "updated_at": timestamp,
        "video": {
            "video_path": video_path,
            "file_hash": file_hash,
            "asset_id": None,
            "indexed_asset_id": None,
            "index_id": None,
            "video_id": None,
            "status": "uploaded",
            "sport": sport,
            "retry": {
                "indexing": {"attempt_count": 0, "can_retry": True, "last_error": ""},
                "entity_creation": {"attempt_count": 0, "can_retry": True, "last_error": ""},
                "search": {"attempt_count": 0, "can_retry": True, "last_error": ""},
            },
            "last_error": "",
        },
        "entity_collection": {
            "collection_id": None,
            "name": "ai-highlight-player-entities",
            "remote_created": False,
        },
        "selected_person_group_id": None,
        "person_entities": [],
        "reference_images": [],
        "face_candidates": [],
        "search_matches": [],
        "highlight_clips": [],
        "jobs": {name: _empty_job(name) for name in JOB_NAMES},
    }


def normalize_player_entity_session(session, video_path=None):
    normalized = dict(session or {})
    base_session = build_player_entity_session(video_path or normalized.get("video", {}).get("video_path") or "")

    for key, value in base_session.items():
        normalized.setdefault(key, value)

    normalized["video"] = {**base_session["video"], **normalized.get("video", {})}
    normalized["entity_collection"] = {
        **base_session["entity_collection"],
        **normalized.get("entity_collection", {}),
    }
    normalized["jobs"] = {
        name: {**_empty_job(name), **normalized.get("jobs", {}).get(name, {})}
        for name in JOB_NAMES
    }
    normalized["person_entities"] = list(normalized.get("person_entities", []))
    normalized["reference_images"] = list(normalized.get("reference_images", []))
    normalized["face_candidates"] = list(normalized.get("face_candidates", []))
    normalized["search_matches"] = list(normalized.get("search_matches", []))
    normalized["highlight_clips"] = list(normalized.get("highlight_clips", []))
    normalized["updated_at"] = normalized.get("updated_at") or _timestamp_now()
    normalized["created_at"] = normalized.get("created_at") or normalized["updated_at"]
    return normalized


def load_player_entity_session(video_path, session_dir=None):
    session_dir = session_dir or SESSION_DIR
    session_file = default_player_entity_session_file(video_path, session_dir=session_dir)
    if not os.path.exists(session_file):
        return normalize_player_entity_session(build_player_entity_session(video_path), video_path=video_path)

    with open(session_file, "r", encoding="utf-8") as handle:
        session = json.load(handle)
    return normalize_player_entity_session(session, video_path=video_path)


def save_player_entity_session(session, session_file=None):
    normalized = normalize_player_entity_session(session)
    normalized["updated_at"] = _timestamp_now()
    target_file = session_file or default_player_entity_session_file(normalized["video"]["video_path"])
    ensure_directory(os.path.dirname(target_file))
    with open(target_file, "w", encoding="utf-8") as handle:
        json.dump(normalized, handle, indent=2)
    return normalized


def update_job_status(session, job_name, status, last_error="", can_retry=True, increment_attempt=False):
    normalized = normalize_player_entity_session(session)
    job = dict(normalized["jobs"][job_name])
    job["status"] = status
    job["last_error"] = str(last_error or "")
    job["can_retry"] = bool(can_retry)
    job["updated_at"] = _timestamp_now()
    if increment_attempt:
        job["attempt_count"] = int(job.get("attempt_count", 0)) + 1
    normalized["jobs"][job_name] = job
    return normalized


def update_video_state(session, **changes):
    normalized = normalize_player_entity_session(session)
    normalized["video"].update(changes)
    return normalized


def set_face_candidates(session, face_candidates):
    normalized = normalize_player_entity_session(session)
    normalized["face_candidates"] = list(face_candidates or [])
    return normalized


def set_selected_person_group(session, group_id):
    normalized = normalize_player_entity_session(session)
    normalized["selected_person_group_id"] = group_id

    updated_candidates = []
    for candidate in normalized["face_candidates"]:
        updated = dict(candidate)
        updated["selected"] = updated.get("group_id") == group_id
        updated_candidates.append(updated)
    normalized["face_candidates"] = updated_candidates
    return normalized


def set_reference_images(session, reference_images):
    normalized = normalize_player_entity_session(session)
    normalized["reference_images"] = list(reference_images or [])
    return normalized


def set_entity_collection(session, collection_id, name, remote_created=True):
    normalized = normalize_player_entity_session(session)
    normalized["entity_collection"] = {
        "collection_id": collection_id,
        "name": name,
        "remote_created": bool(remote_created),
    }
    return normalized


def add_or_replace_person_entity(session, entity_record):
    normalized = normalize_player_entity_session(session)
    entity_id = entity_record.get("entity_id")
    updated_entities = []
    replaced = False
    for record in normalized["person_entities"]:
        if record.get("entity_id") == entity_id or (
            entity_record.get("session_id") and record.get("session_id") == entity_record.get("session_id")
        ):
            updated_entities.append(entity_record)
            replaced = True
        else:
            updated_entities.append(record)
    if not replaced:
        updated_entities.append(entity_record)
    normalized["person_entities"] = updated_entities
    return normalized


def set_search_matches(session, matches):
    normalized = normalize_player_entity_session(session)
    normalized["search_matches"] = list(matches or [])
    return normalized


def selected_face_candidate(session):
    normalized = normalize_player_entity_session(session)
    group_id = normalized.get("selected_person_group_id")
    for candidate in normalized.get("face_candidates", []):
        if candidate.get("group_id") == group_id:
            return candidate
    return None


def selected_reference_images(session):
    normalized = normalize_player_entity_session(session)
    group_id = normalized.get("selected_person_group_id")
    return [
        image
        for image in normalized.get("reference_images", [])
        if image.get("group_id") == group_id and image.get("selected_by_user")
    ]
