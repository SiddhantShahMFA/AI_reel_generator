import os

from api.search_events import search_highlights_multiple
from api.upload_video import create_index, upload_video, wait_for_task
from utils.helpers import cleanup_temp_files, ensure_directory
from utils.query_builder import build_search_queries
from utils.tagging import (
    create_ai_tags_from_highlights,
    filter_tags,
    load_tag_payload,
    merged_intervals_from_tags,
    save_tag_payload,
    select_export_tags,
    upsert_tags,
)
from video_processing.clip_generator import extract_clip
from video_processing.compress import compress_video
from video_processing.formatting import resize_to_vertical
from video_processing.merge_clips import merge_clips

DEFAULT_QUERIES = ["goal scored", "crowd cheering", "exciting play"]


def ensure_data_directories():
    for path in ("data/raw", "data/processed", "data/clips", "data/tags"):
        ensure_directory(path)


def prepare_video_ids(input_path, index_name, logger, video_id=None, index_id=None):
    compressed_path = None

    if video_id and index_id:
        logger.info("Using existing uploaded video and index IDs.")
        return index_id, video_id, compressed_path

    compressed_path = os.path.join("data/processed", f"compressed_{os.path.basename(input_path)}")
    logger.info("Compressing video for upload...")
    if not compress_video(input_path, compressed_path):
        raise RuntimeError("Compression failed.")

    logger.info("Creating Twelve Labs index...")
    index_id = create_index(index_name)
    if not index_id:
        raise RuntimeError("Failed to create or reuse index.")

    logger.info("Uploading video for indexing...")
    task_id = upload_video(compressed_path, index_id)
    if not task_id:
        raise RuntimeError("Video upload failed.")

    logger.info("Waiting for Twelve Labs indexing to complete...")
    video_id = wait_for_task(task_id)
    if not video_id:
        raise RuntimeError("Video indexing failed.")

    return index_id, video_id, compressed_path


def search_and_update_tags(
    tag_file,
    video_path,
    index_id,
    video_id,
    queries,
    buffer_seconds,
    search_options=None,
    transcription_options=None,
    threshold="low",
    page_limit=12,
    player=None,
    jersey_numbers=None,
):
    expanded_queries = build_search_queries(queries, player=player, jersey_numbers=jersey_numbers)
    raw_highlights = search_highlights_multiple(
        index_id,
        expanded_queries,
        search_options=search_options,
        transcription_options=transcription_options,
        threshold=threshold,
        page_limit=page_limit,
    )

    payload = load_tag_payload(tag_file, video_path=video_path)
    payload["video_path"] = video_path

    video_highlights = [highlight for highlight in raw_highlights if highlight.get("video_id") == video_id]
    ai_tags = create_ai_tags_from_highlights(video_highlights, buffer_seconds=buffer_seconds)
    payload = upsert_tags(payload, ai_tags)
    save_tag_payload(tag_file, payload)

    return {
        "payload": payload,
        "raw_highlights": raw_highlights,
        "video_highlights": video_highlights,
        "ai_tags": ai_tags,
        "expanded_queries": expanded_queries,
    }


def load_existing_tags(tag_file, video_path=None):
    payload = load_tag_payload(tag_file, video_path=video_path)
    if video_path and not payload.get("video_path"):
        payload["video_path"] = video_path
        save_tag_payload(tag_file, payload)
    return payload


def build_reel_from_tags(
    input_path,
    tags,
    output_path,
    manual_only=False,
    filter_jersey=None,
    selected_ids=None,
):
    if not input_path or not os.path.exists(input_path):
        raise FileNotFoundError("Input video file is required to extract highlight clips.")

    selected_tags = select_export_tags(
        tags,
        manual_only=manual_only,
        filter_jersey=filter_jersey,
        selected_ids=selected_ids,
    )
    if not selected_tags:
        raise ValueError("No accepted highlight tags match the selected filters.")

    intervals = merged_intervals_from_tags(selected_tags)
    if not intervals:
        raise ValueError("No highlight intervals were available for export.")

    ensure_data_directories()
    clip_paths = []
    merged_output = os.path.join("data/processed", "merged_raw.mp4")

    try:
        for index, (start_sec, end_sec) in enumerate(intervals):
            clip_name = os.path.join("data/clips", f"clip_{index}_{os.path.basename(input_path)}")
            clip_path = extract_clip(input_path, start_sec, end_sec, clip_name)
            if clip_path:
                clip_paths.append(clip_path)

        if not clip_paths:
            raise RuntimeError("No clips were extracted from the selected tags.")

        if not merge_clips(clip_paths, merged_output):
            raise RuntimeError("Failed to merge extracted clips.")

        if not resize_to_vertical(merged_output, output_path):
            raise RuntimeError("Failed to format the merged highlight reel.")

        return {
            "output_path": output_path,
            "selected_tags": selected_tags,
            "intervals": intervals,
        }
    finally:
        cleanup_temp_files(clip_paths)
        cleanup_temp_files([merged_output])


def summarize_tags(payload):
    return {
        "accepted_count": len(filter_tags(payload.get("tags", []), accepted_only=True)),
        "manual_count": len(filter_tags(payload.get("tags", []), accepted_only=False, manual_only=True)),
        "ai_count": len([tag for tag in payload.get("tags", []) if tag.get("source") == "ai"]),
    }
