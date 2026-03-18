from concurrent.futures import ThreadPoolExecutor, as_completed

from api.assets import create_asset, delete_asset, wait_for_asset_ready
from api.entities import (
    APP_ENTITY_COLLECTION_NAME,
    APP_MANAGED_METADATA_KEY,
    APP_MANAGED_METADATA_VALUE,
    ensure_entity_collection,
    find_entity_for_session,
    prune_app_managed_entities,
    create_entity,
    delete_entity,
    wait_for_entity_ready,
)
from api.search_events import search_entity_highlights_multiple
from utils.face_clustering import DEFAULT_AUTO_SELECT_COUNT, detect_face_candidates
from utils.helpers import ensure_directory
from utils.player_entity_session import (
    add_or_replace_person_entity,
    default_player_entity_face_dir,
    load_player_entity_session,
    save_player_entity_session,
    selected_reference_images,
    set_entity_collection,
    set_face_candidates,
    set_reference_images,
    set_search_matches,
    set_selected_person_group,
    update_job_status,
    update_video_state,
)
from utils.query_builder import DEFAULT_ENTITY_EVENT_PROMPTS, build_entity_search_queries
from utils.tagging import create_ai_tags_from_highlights, load_tag_payload, save_tag_payload, upsert_tags


def _session_entity_asset_ids(session):
    asset_ids = []
    for entity in session.get("person_entities", []):
        asset_ids.extend(entity.get("asset_ids", []))
    return [asset_id for asset_id in asset_ids if asset_id]


def _current_entity_for_session(session):
    session_id = session.get("session_id")
    for entity in reversed(session.get("person_entities", [])):
        if entity.get("session_id") == session_id:
            return entity
    return None


def _prepare_face_candidates(video_path):
    output_dir = default_player_entity_face_dir(video_path)
    return detect_face_candidates(video_path, output_dir)


def _prepare_video_ids(*args, **kwargs):
    from utils.highlight_workflow import prepare_video_ids

    return prepare_video_ids(*args, **kwargs)


def _build_reference_images(candidate):
    images = []
    for index, image in enumerate(candidate.get("images", [])):
        images.append(
            {
                "group_id": candidate["group_id"],
                "path": image["path"],
                "width": image.get("width"),
                "height": image.get("height"),
                "selected_by_user": index < DEFAULT_AUTO_SELECT_COUNT,
                "upload_status": "pending",
                "remote_asset_id": None,
                "score": image.get("score"),
            }
        )
    return images


def prepare_player_entity_session(video_path, index_name, logger, allow_audio_drop=False):
    for path in (
        "data/raw",
        "data/processed",
        "data/clips",
        "data/tags",
        "data/player_entity_sessions",
        "data/player_entity_faces",
    ):
        ensure_directory(path)
    session = load_player_entity_session(video_path)
    compression_result = None
    tasks = {}

    with ThreadPoolExecutor(max_workers=2) as executor:
        if not (session["video"].get("index_id") and session["video"].get("video_id")):
            tasks[executor.submit(_prepare_video_ids, video_path, index_name, logger, None, None, allow_audio_drop)] = "indexing"
        if not session.get("face_candidates"):
            tasks[executor.submit(_prepare_face_candidates, video_path)] = "faces"

        for future in as_completed(tasks):
            task_name = tasks[future]
            if task_name == "indexing":
                result = future.result()
                compression_result = result["compressed_result"]
                if compression_result.requires_audio_confirmation:
                    session = update_job_status(
                        session,
                        "indexing",
                        "failed",
                        last_error=compression_result.ffmpeg_error_summary,
                        can_retry=True,
                        increment_attempt=True,
                    )
                elif result.get("index_id") and result.get("video_id"):
                    session = update_video_state(
                        session,
                        index_id=result["index_id"],
                        video_id=result["video_id"],
                        asset_id=result.get("asset_id"),
                        indexed_asset_id=result.get("indexed_asset_id"),
                        status="indexed",
                        last_error="",
                    )
                    session = update_job_status(session, "indexing", "ready", can_retry=False)
                else:
                    session = update_job_status(
                        session,
                        "indexing",
                        "failed",
                        last_error=compression_result.ffmpeg_error_summary or "Video indexing failed.",
                        can_retry=True,
                        increment_attempt=True,
                    )
                session = save_player_entity_session(session)
            else:
                face_candidates = future.result()
                session = set_face_candidates(session, face_candidates)
                if face_candidates:
                    session = update_job_status(session, "extracting_faces", "ready", can_retry=False)
                else:
                    session = update_job_status(
                        session,
                        "extracting_faces",
                        "failed",
                        last_error="No usable face clusters were found.",
                        can_retry=True,
                        increment_attempt=True,
                    )
                session = save_player_entity_session(session)

    if compression_result is None:
        class _CompressionResult:
            output_path = None
            audio_status = "ok"
            warnings = []
            ffmpeg_error_summary = ""
            requires_audio_confirmation = False

        compression_result = _CompressionResult()

    return {"session": session, "compression_result": compression_result}


def select_player_group(video_path, group_id):
    session = load_player_entity_session(video_path)
    session = set_selected_person_group(session, group_id)
    candidate = None
    for face_candidate in session.get("face_candidates", []):
        if face_candidate.get("group_id") == group_id:
            candidate = face_candidate
            break

    session = set_reference_images(session, _build_reference_images(candidate) if candidate else [])
    session = save_player_entity_session(session)
    return session


def update_reference_image_selection(video_path, selected_paths):
    selected = set(selected_paths or [])
    session = load_player_entity_session(video_path)
    updated_images = []
    for image in session.get("reference_images", []):
        updated = dict(image)
        updated["selected_by_user"] = updated.get("path") in selected
        updated_images.append(updated)
    session = set_reference_images(session, updated_images)
    session = save_player_entity_session(session)
    return session


def _delete_entity_assets(asset_ids):
    for asset_id in asset_ids:
        try:
            delete_asset(asset_id)
        except RuntimeError:
            continue


def create_or_replace_player_entity(video_path, player_name, logger):
    session = load_player_entity_session(video_path)
    selected_images = selected_reference_images(session)
    if not selected_images:
        raise ValueError("Select at least one reference image before creating the player entity.")
    if not str(player_name or "").strip():
        raise ValueError("Enter a player name before generating player highlights.")

    session = update_job_status(session, "entity_creation", "running", increment_attempt=True)
    session = save_player_entity_session(session)

    try:
        collection = ensure_entity_collection(APP_ENTITY_COLLECTION_NAME)
        collection_id = collection.get("_id") or collection.get("id")
        session = set_entity_collection(session, collection_id, collection.get("name") or APP_ENTITY_COLLECTION_NAME)

        removed_entities = prune_app_managed_entities(collection_id, keep_session_id=session["session_id"])
        for entity in removed_entities:
            _delete_entity_assets(entity.get("asset_ids", []))

        previous_entity = find_entity_for_session(collection_id, session["session_id"])
        previous_session_entity = _current_entity_for_session(session)
        previous_asset_ids = []
        if previous_session_entity:
            previous_asset_ids.extend(previous_session_entity.get("asset_ids", []))
        if previous_entity:
            previous_asset_ids.extend(previous_entity.get("asset_ids", []))
            delete_entity(collection_id, previous_entity.get("_id") or previous_entity.get("id"))
        _delete_entity_assets(previous_asset_ids)

        uploaded_images = []
        for image in selected_images:
            asset = create_asset(
                image["path"],
                mime_type="image/jpeg",
                metadata={
                    APP_MANAGED_METADATA_KEY: APP_MANAGED_METADATA_VALUE,
                    "session_id": session["session_id"],
                    "group_id": image["group_id"],
                    "player_name": player_name,
                },
            )
            asset_id = asset.get("_id") or asset.get("id")
            wait_for_asset_ready(asset_id)
            updated = dict(image)
            updated["upload_status"] = "ready"
            updated["remote_asset_id"] = asset_id
            uploaded_images.append(updated)

        session = set_reference_images(session, uploaded_images)

        entity = create_entity(
            collection_id=collection_id,
            name=player_name,
            asset_ids=[image["remote_asset_id"] for image in uploaded_images],
            metadata={
                APP_MANAGED_METADATA_KEY: APP_MANAGED_METADATA_VALUE,
                "session_id": session["session_id"],
                "video_hash": session["video"].get("file_hash"),
                "player_name": player_name,
            },
        )
        entity_id = entity.get("_id") or entity.get("id")
        ready_entity = wait_for_entity_ready(collection_id, entity_id)

        session = add_or_replace_person_entity(
            session,
            {
                "entity_id": entity_id,
                "entity_name": player_name,
                "group_id": session.get("selected_person_group_id"),
                "collection_id": collection_id,
                "asset_ids": [image["remote_asset_id"] for image in uploaded_images],
                "status": ready_entity.get("status"),
                "session_id": session["session_id"],
                "last_error": "",
            },
        )
        session = update_job_status(session, "entity_creation", "ready", can_retry=False)
        session = save_player_entity_session(session)
        logger.info("Created player entity '%s' for session %s", player_name, session["session_id"])
        return session
    except Exception as error:
        session = update_job_status(session, "entity_creation", "failed", last_error=str(error), can_retry=True)
        save_player_entity_session(session)
        raise


def generate_player_highlights(
    video_path,
    tag_file,
    prompts,
    buffer_seconds,
    search_options=None,
    transcription_options=None,
    threshold="low",
    page_limit=12,
):
    session = load_player_entity_session(video_path)
    entity = _current_entity_for_session(session)
    if not entity:
        raise ValueError("Create a player entity before generating player highlights.")

    session = update_job_status(session, "entity_search", "running", increment_attempt=True)
    session = save_player_entity_session(session)

    cleaned_prompts = [prompt.strip() for prompt in prompts or DEFAULT_ENTITY_EVENT_PROMPTS if prompt.strip()]
    try:
        raw_matches = search_entity_highlights_multiple(
            index_id=session["video"]["index_id"],
            entity_id=entity["entity_id"],
            prompts=cleaned_prompts,
            search_options=search_options or ["visual", "audio", "transcription"],
            transcription_options=transcription_options or ["semantic", "lexical"],
            threshold=threshold,
            page_limit=page_limit,
            video_ids=[session["video"]["video_id"]] if session["video"].get("video_id") else None,
        )

        video_matches = []
        for match in raw_matches:
            if session["video"].get("video_id") and match.get("video_id") not in {None, session["video"]["video_id"]}:
                continue

            cleaned_query = match.get("query", "").replace(f"<@{entity['entity_id']}>", "").strip()
            enriched_match = dict(match)
            enriched_match["query"] = f"{entity['entity_name']} {cleaned_query}".strip()
            enriched_match["search_origin"] = "entity"
            enriched_match["entity_id"] = entity["entity_id"]
            enriched_match["entity_name"] = entity["entity_name"]
            video_matches.append(enriched_match)

        payload = load_tag_payload(tag_file, video_path=video_path)
        payload["video_path"] = video_path
        ai_tags = create_ai_tags_from_highlights(video_matches, buffer_seconds=buffer_seconds)
        payload = upsert_tags(payload, ai_tags)
        save_tag_payload(tag_file, payload)

        session = set_search_matches(session, video_matches)
        session = update_job_status(session, "entity_search", "ready", can_retry=False)
        session = save_player_entity_session(session)

        return {
            "session": session,
            "payload": payload,
            "ai_tags": ai_tags,
            "raw_matches": raw_matches,
            "video_matches": video_matches,
            "queries": build_entity_search_queries(entity["entity_id"], cleaned_prompts),
        }
    except Exception as error:
        session = update_job_status(session, "entity_search", "failed", last_error=str(error), can_retry=True)
        save_player_entity_session(session)
        raise
