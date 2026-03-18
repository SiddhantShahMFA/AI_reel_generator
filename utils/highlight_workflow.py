import os

from api.assets import create_asset, wait_for_asset_ready
from api.search_events import search_highlights_multiple
from api.upload_video import create_index, create_indexed_asset, wait_for_indexed_asset
from utils.helpers import cleanup_temp_files, ensure_directory
from utils.media_processing import (
    AUDIO_STATUS_DROPPED,
    MediaProcessResult,
)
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
    for path in (
        "data/raw",
        "data/processed",
        "data/clips",
        "data/tags",
        "data/player_entity_sessions",
        "data/player_entity_faces",
    ):
        ensure_directory(path)


def prepare_video_ids(input_path, index_name, logger, video_id=None, index_id=None, allow_audio_drop=False):
    compressed_result = MediaProcessResult(output_path=None, audio_status="ok")

    if video_id and index_id:
        logger.info("Using existing uploaded video and index IDs.")
        return {
            "index_id": index_id,
            "video_id": video_id,
            "asset_id": None,
            "indexed_asset_id": video_id,
            "compressed_result": compressed_result,
        }

    compressed_path = os.path.join("data/processed", f"compressed_{os.path.basename(input_path)}")
    logger.info("Compressing video for upload...")
    compressed_result = compress_video(input_path, compressed_path, allow_audio_drop=allow_audio_drop)
    if compressed_result.requires_audio_confirmation or not compressed_result.succeeded:
        return {
            "index_id": None,
            "video_id": None,
            "compressed_result": compressed_result,
        }

    logger.info("Creating Twelve Labs index...")
    index_id = create_index(index_name)
    logger.info("Uploading video asset...")
    asset = create_asset(compressed_result.output_path, metadata={"source": "ai-highlight-reel"})
    asset_id = asset.get("_id") or asset.get("id")

    logger.info("Waiting for uploaded asset to become ready...")
    wait_for_asset_ready(asset_id)

    logger.info("Indexing uploaded asset...")
    indexed_asset_id = create_indexed_asset(index_id, asset_id)

    logger.info("Waiting for Twelve Labs indexing to complete...")
    wait_for_indexed_asset(index_id, indexed_asset_id)
    video_id = indexed_asset_id

    return {
        "index_id": index_id,
        "video_id": video_id,
        "asset_id": asset_id,
        "indexed_asset_id": indexed_asset_id,
        "compressed_result": compressed_result,
    }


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
        video_ids=[video_id] if video_id else None,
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


def _append_warnings(destination, result):
    if result.warnings:
        destination.extend(result.warnings)


def build_reel_from_tags(
    input_path,
    tags,
    output_path,
    manual_only=False,
    filter_jersey=None,
    selected_ids=None,
    allow_audio_drop=False,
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
    clip_results = []
    merged_output = os.path.join("data/processed", "merged_raw.mp4")
    warnings = []

    try:
        for index, (start_sec, end_sec) in enumerate(intervals):
            clip_name = os.path.join("data/clips", f"clip_{index}_{os.path.basename(input_path)}")
            clip_result = extract_clip(
                input_path,
                start_sec,
                end_sec,
                clip_name,
                allow_audio_drop=allow_audio_drop,
            )
            clip_results.append(clip_result)

            if clip_result.requires_audio_confirmation:
                return {
                    "output_path": None,
                    "selected_tags": selected_tags,
                    "intervals": intervals,
                    "media_result": clip_result,
                    "warnings": warnings,
                }

            if not clip_result.succeeded:
                raise RuntimeError(clip_result.ffmpeg_error_summary or "Failed to extract clips.")

            clip_paths.append(clip_result.output_path)
            _append_warnings(warnings, clip_result)

        if not clip_paths:
            raise RuntimeError("No clips were extracted from the selected tags.")

        merge_result = merge_clips(clip_paths, merged_output, allow_audio_drop=allow_audio_drop)
        if merge_result.requires_audio_confirmation:
            return {
                "output_path": None,
                "selected_tags": selected_tags,
                "intervals": intervals,
                "media_result": merge_result,
                "warnings": warnings,
            }
        if not merge_result.succeeded:
            raise RuntimeError(merge_result.ffmpeg_error_summary or "Failed to merge extracted clips.")
        _append_warnings(warnings, merge_result)

        format_result = resize_to_vertical(
            merged_output,
            output_path,
            allow_audio_drop=allow_audio_drop,
        )
        if format_result.requires_audio_confirmation:
            return {
                "output_path": None,
                "selected_tags": selected_tags,
                "intervals": intervals,
                "media_result": format_result,
                "warnings": warnings,
            }
        if not format_result.succeeded:
            raise RuntimeError(format_result.ffmpeg_error_summary or "Failed to format the merged highlight reel.")
        _append_warnings(warnings, format_result)

        audio_status = AUDIO_STATUS_DROPPED if any(
            result.audio_status == AUDIO_STATUS_DROPPED
            for result in clip_results + [merge_result, format_result]
        ) else format_result.audio_status

        return {
            "output_path": output_path,
            "selected_tags": selected_tags,
            "intervals": intervals,
            "media_result": MediaProcessResult(
                output_path=output_path,
                audio_status=audio_status,
                warnings=warnings,
                ffmpeg_error_summary=format_result.ffmpeg_error_summary,
            ),
            "warnings": warnings,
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
