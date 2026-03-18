import hashlib
import json
import os
from datetime import datetime, timezone

from utils.timestamp_utils import merge_intervals

AI_SOURCE = "ai"
MANUAL_TOUCH_SOURCE = "manual_touch"
MANUAL_JERSEY_SOURCE = "manual_jersey"
MANUAL_SOURCES = {MANUAL_TOUCH_SOURCE, MANUAL_JERSEY_SOURCE}
VALID_SOURCES = {AI_SOURCE, MANUAL_TOUCH_SOURCE, MANUAL_JERSEY_SOURCE}


def _timestamp_now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def normalize_jersey_numbers(values):
    if values is None:
        return []

    if isinstance(values, str):
        values = values.split(",")

    normalized = []
    for value in values:
        text = str(value).strip()
        if not text:
            continue

        digits_only = "".join(character for character in text if character.isdigit())
        jersey_value = digits_only or text

        if jersey_value not in normalized:
            normalized.append(jersey_value)

    return normalized


def default_tag_file_for_video(video_path, tag_dir="data/tags"):
    video_name = os.path.splitext(os.path.basename(video_path))[0]
    safe_name = "".join(character if character.isalnum() else "_" for character in video_name).strip("_")
    safe_name = safe_name or "video"
    return os.path.join(tag_dir, f"{safe_name}.tags.json")


def _build_tag_id(start_sec, end_sec, source, label="", query="", jersey_numbers=None):
    fingerprint = "|".join(
        [
            source,
            f"{float(start_sec):.2f}",
            f"{float(end_sec):.2f}",
            label.strip().lower(),
            query.strip().lower(),
            ",".join(normalize_jersey_numbers(jersey_numbers)),
        ]
    )
    return hashlib.sha1(fingerprint.encode("utf-8")).hexdigest()[:12]


def create_tag(
    start_sec,
    end_sec,
    source,
    label="",
    jersey_numbers=None,
    notes="",
    accepted=True,
    query="",
    score=None,
    tag_id=None,
    search_origin=None,
    entity_id=None,
    entity_name=None,
):
    if source not in VALID_SOURCES:
        raise ValueError(f"Unsupported tag source: {source}")

    start_value = round(float(start_sec), 2)
    end_value = round(float(end_sec), 2)
    if end_value <= start_value:
        raise ValueError("Tag end time must be greater than start time.")

    normalized_jerseys = normalize_jersey_numbers(jersey_numbers)
    created_at = _timestamp_now()

    return {
        "id": tag_id or _build_tag_id(start_value, end_value, source, label=label, query=query, jersey_numbers=normalized_jerseys),
        "start_sec": start_value,
        "end_sec": end_value,
        "source": source,
        "jersey_numbers": normalized_jerseys,
        "label": label.strip(),
        "notes": notes.strip(),
        "accepted": bool(accepted),
        "query": query.strip(),
        "score": score,
        "search_origin": str(search_origin).strip() if search_origin else "",
        "entity_id": str(entity_id).strip() if entity_id else "",
        "entity_name": str(entity_name).strip() if entity_name else "",
        "created_at": created_at,
        "updated_at": created_at,
    }


def load_tag_payload(tag_file, video_path=None):
    if not os.path.exists(tag_file):
        timestamp = _timestamp_now()
        return {
            "video_path": video_path,
            "created_at": timestamp,
            "updated_at": timestamp,
            "tags": [],
        }

    with open(tag_file, "r", encoding="utf-8") as handle:
        payload = json.load(handle)

    payload.setdefault("video_path", video_path)
    payload.setdefault("created_at", _timestamp_now())
    payload.setdefault("updated_at", _timestamp_now())
    payload["tags"] = [normalize_tag(tag) for tag in payload.get("tags", [])]
    return payload


def save_tag_payload(tag_file, payload):
    payload = dict(payload)
    payload["updated_at"] = _timestamp_now()
    os.makedirs(os.path.dirname(tag_file), exist_ok=True)
    with open(tag_file, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)


def normalize_tag(tag):
    normalized = dict(tag)
    normalized["id"] = normalized.get("id") or _build_tag_id(
        normalized.get("start_sec", 0),
        normalized.get("end_sec", 0),
        normalized.get("source", AI_SOURCE),
        label=normalized.get("label", ""),
        query=normalized.get("query", ""),
        jersey_numbers=normalized.get("jersey_numbers", []),
    )
    normalized["start_sec"] = round(float(normalized.get("start_sec", 0)), 2)
    normalized["end_sec"] = round(float(normalized.get("end_sec", 0)), 2)
    normalized["source"] = normalized.get("source", AI_SOURCE)
    normalized["jersey_numbers"] = normalize_jersey_numbers(normalized.get("jersey_numbers", []))
    normalized["label"] = str(normalized.get("label", "")).strip()
    normalized["notes"] = str(normalized.get("notes", "")).strip()
    normalized["accepted"] = bool(normalized.get("accepted", True))
    normalized["query"] = str(normalized.get("query", "")).strip()
    normalized["score"] = normalized.get("score")
    normalized["search_origin"] = str(normalized.get("search_origin", "")).strip()
    normalized["entity_id"] = str(normalized.get("entity_id", "")).strip()
    normalized["entity_name"] = str(normalized.get("entity_name", "")).strip()
    normalized["created_at"] = normalized.get("created_at") or _timestamp_now()
    normalized["updated_at"] = normalized.get("updated_at") or normalized["created_at"]
    return normalized


def create_ai_tags_from_highlights(highlights, buffer_seconds=5):
    tags = []
    seen_ids = set()

    for highlight in highlights:
        start_sec = max(0, float(highlight.get("start", 0)) - buffer_seconds)
        end_sec = float(highlight.get("end", 0)) + buffer_seconds
        if end_sec <= start_sec:
            continue

        query = highlight.get("query", "")
        score = highlight.get("score", highlight.get("confidence"))
        label = query or "AI Highlight"
        notes = f"AI candidate from query: {query}" if query else "AI-generated highlight candidate."

        tag = create_tag(
            start_sec=start_sec,
            end_sec=end_sec,
            source=AI_SOURCE,
            label=label,
            notes=notes,
            accepted=True,
            query=query,
            score=score,
            search_origin=highlight.get("search_origin"),
            entity_id=highlight.get("entity_id"),
            entity_name=highlight.get("entity_name"),
        )

        if tag["id"] in seen_ids:
            continue

        seen_ids.add(tag["id"])
        tags.append(tag)

    return tags


def upsert_tags(payload, new_tags):
    existing_by_id = {tag["id"]: normalize_tag(tag) for tag in payload.get("tags", [])}

    for new_tag in new_tags:
        normalized = normalize_tag(new_tag)
        current = existing_by_id.get(normalized["id"])
        if current:
            normalized["accepted"] = current.get("accepted", normalized["accepted"])
            normalized["jersey_numbers"] = current.get("jersey_numbers", normalized["jersey_numbers"])
            normalized["notes"] = current.get("notes", normalized["notes"])
            normalized["created_at"] = current.get("created_at", normalized["created_at"])
            if current.get("source") in MANUAL_SOURCES:
                normalized["source"] = current["source"]
                normalized["label"] = current.get("label", normalized["label"])
        existing_by_id[normalized["id"]] = normalized

    payload["tags"] = sorted(existing_by_id.values(), key=lambda tag: (tag["start_sec"], tag["end_sec"], tag["id"]))
    return payload


def replace_or_add_tag(payload, tag):
    normalized = normalize_tag(tag)
    tags = {existing["id"]: normalize_tag(existing) for existing in payload.get("tags", [])}
    current = tags.get(normalized["id"])
    if current:
        normalized["created_at"] = current.get("created_at", normalized["created_at"])
    tags[normalized["id"]] = normalized
    payload["tags"] = sorted(tags.values(), key=lambda item: (item["start_sec"], item["end_sec"], item["id"]))
    return payload


def update_tag(payload, tag_id, **changes):
    updated_tags = []
    found = False

    for tag in payload.get("tags", []):
        normalized = normalize_tag(tag)
        if normalized["id"] == tag_id:
            normalized.update(changes)
            normalized["jersey_numbers"] = normalize_jersey_numbers(normalized.get("jersey_numbers", []))
            normalized["updated_at"] = _timestamp_now()
            found = True
        updated_tags.append(normalized)

    if not found:
        raise KeyError(f"Unknown tag id: {tag_id}")

    payload["tags"] = sorted(updated_tags, key=lambda item: (item["start_sec"], item["end_sec"], item["id"]))
    return payload


def filter_tags(tags, accepted_only=True, manual_only=False, filter_jersey=None, selected_ids=None):
    selected_id_set = set(selected_ids or [])
    jersey_filter = normalize_jersey_numbers(filter_jersey)

    filtered = []
    for tag in tags:
        normalized = normalize_tag(tag)

        if accepted_only and not normalized["accepted"]:
            continue
        if manual_only and normalized["source"] not in MANUAL_SOURCES:
            continue
        if selected_id_set and normalized["id"] not in selected_id_set:
            continue
        if jersey_filter and not set(jersey_filter).intersection(normalized["jersey_numbers"]):
            continue

        filtered.append(normalized)

    return filtered


def _overlaps(left_tag, right_tag):
    return left_tag["start_sec"] < right_tag["end_sec"] and right_tag["start_sec"] < left_tag["end_sec"]


def select_export_tags(tags, manual_only=False, filter_jersey=None, selected_ids=None):
    filtered = filter_tags(
        tags,
        accepted_only=True,
        manual_only=manual_only,
        filter_jersey=filter_jersey,
        selected_ids=selected_ids,
    )

    manual_tags = [tag for tag in filtered if tag["source"] in MANUAL_SOURCES]
    ai_tags = [tag for tag in filtered if tag["source"] == AI_SOURCE]

    selected_tags = list(manual_tags)
    for ai_tag in ai_tags:
        if any(_overlaps(ai_tag, manual_tag) for manual_tag in manual_tags):
            continue
        selected_tags.append(ai_tag)

    return sorted(selected_tags, key=lambda tag: (tag["start_sec"], tag["end_sec"], tag["id"]))


def merged_intervals_from_tags(tags):
    intervals = [(tag["start_sec"], tag["end_sec"]) for tag in tags]
    return merge_intervals(intervals)


def format_tag_label(tag):
    jerseys = ", ".join(tag.get("jersey_numbers", []))
    label = tag.get("label") or "Highlight"
    time_range = f"{tag.get('start_sec', 0):.2f}s - {tag.get('end_sec', 0):.2f}s"
    if jerseys:
        return f"{label} [{jerseys}] ({time_range})"
    return f"{label} ({time_range})"
