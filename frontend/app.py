import os
import sys

import streamlit as st

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.helpers import ensure_directory, get_video_duration
from utils.highlight_workflow import (
    DEFAULT_QUERIES,
    build_reel_from_tags,
    load_existing_tags,
    prepare_video_ids,
    search_and_update_tags,
)
from utils.logging import setup_logger
from utils.media_processing import AUDIO_STATUS_DROPPED, AUDIO_STATUS_REPAIRED
from utils.player_entity_session import (
    load_player_entity_session,
    selected_reference_images,
)
from utils.player_entity_workflow import (
    create_or_replace_player_entity,
    generate_player_highlights,
    prepare_player_entity_session,
    select_player_group,
    update_reference_image_selection,
)
from utils.query_builder import DEFAULT_ENTITY_EVENT_PROMPTS
from utils.tagging import (
    AI_SOURCE,
    MANUAL_JERSEY_SOURCE,
    MANUAL_TOUCH_SOURCE,
    create_tag,
    default_tag_file_for_video,
    format_tag_label,
    normalize_jersey_numbers,
    replace_or_add_tag,
    save_tag_payload,
    select_export_tags,
    update_tag,
)


st.set_page_config(page_title="AI Highlight Reel Generator", layout="wide")
st.title("AI Highlight Reel Generator")
st.caption("Generate AI highlight candidates, manually tag moments, assign jerseys, and export player-specific reels.")


def initialize_state():
    defaults = {
        "uploaded_name": None,
        "video_path": None,
        "video_duration": 0.0,
        "tag_file": None,
        "payload": None,
        "player_session": None,
        "manual_start": 0.0,
        "manual_end": 5.0,
        "generated_output": None,
        "pending_audio_action": None,
        "pending_audio_message": "",
        "latest_warnings": [],
        "player_prompts_input": ", ".join(DEFAULT_ENTITY_EVENT_PROMPTS),
        "player_prepare_attempted_for": None,
    }
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def reset_state_for_upload(uploaded_name):
    if st.session_state.uploaded_name == uploaded_name:
        return

    st.session_state.uploaded_name = uploaded_name
    st.session_state.video_path = None
    st.session_state.video_duration = 0.0
    st.session_state.tag_file = None
    st.session_state.payload = None
    st.session_state.player_session = None
    st.session_state.manual_start = 0.0
    st.session_state.manual_end = 5.0
    st.session_state.generated_output = None
    st.session_state.pending_audio_action = None
    st.session_state.pending_audio_message = ""
    st.session_state.latest_warnings = []
    st.session_state.player_prompts_input = ", ".join(DEFAULT_ENTITY_EVENT_PROMPTS)
    st.session_state.player_prepare_attempted_for = None


def refresh_player_session():
    if st.session_state.video_path:
        st.session_state.player_session = load_player_entity_session(st.session_state.video_path)
    return st.session_state.player_session


def player_preparation_needs_run(session):
    if not session:
        return False

    video_state = session.get("video", {})
    has_indexed_video = bool(video_state.get("index_id") and video_state.get("video_id"))
    has_face_candidates = bool(session.get("face_candidates"))
    return not (has_indexed_video and has_face_candidates)


def ensure_auto_player_prepare(video_path):
    if not video_path:
        return

    session = refresh_player_session()
    if not session:
        return

    if st.session_state.player_prepare_attempted_for == video_path:
        return

    st.session_state.player_prepare_attempted_for = video_path
    if not player_preparation_needs_run(session):
        return

    with st.spinner("Processing upload: indexing video and extracting player face clusters..."):
        run_player_prepare(video_path, allow_audio_drop=False)


def save_uploaded_video(uploaded_file):
    ensure_directory("data/raw")
    video_path = os.path.join("data/raw", uploaded_file.name)
    with open(video_path, "wb") as handle:
        handle.write(uploaded_file.getbuffer())
    return video_path


def persist_payload(payload):
    save_tag_payload(st.session_state.tag_file, payload)
    st.session_state.payload = load_existing_tags(st.session_state.tag_file, video_path=st.session_state.video_path)


def queue_audio_confirmation(action_type, params, message):
    st.session_state.pending_audio_action = {"type": action_type, "params": params}
    st.session_state.pending_audio_message = message


def clear_audio_confirmation():
    st.session_state.pending_audio_action = None
    st.session_state.pending_audio_message = ""


def update_warning_state(warnings, audio_status=None):
    combined = list(warnings or [])
    if audio_status == AUDIO_STATUS_REPAIRED:
        combined.append("Audio was repaired so the pipeline could continue.")
    elif audio_status == AUDIO_STATUS_DROPPED:
        combined.append("The pipeline continued without source audio.")
    st.session_state.latest_warnings = combined


def run_ai_candidate_generation(params, allow_audio_drop=False):
    logger = setup_logger()
    try:
        prepare_result = prepare_video_ids(
            input_path=params["video_path"],
            index_name="highlight-reel-index",
            logger=logger,
            allow_audio_drop=allow_audio_drop,
        )

        if prepare_result["index_id"] is None or prepare_result["video_id"] is None:
            upload_result = prepare_result["compressed_result"]
            st.error(upload_result.ffmpeg_error_summary or "Video upload preparation failed.")
            return

        result = search_and_update_tags(
            tag_file=st.session_state.tag_file,
            video_path=params["video_path"],
            index_id=prepare_result["index_id"],
            video_id=prepare_result["video_id"],
            queries=params["queries"],
            buffer_seconds=params["buffer_seconds"],
            search_options=params["search_options"],
            transcription_options=params["transcription_options"],
            threshold=params["threshold"],
            page_limit=params["page_limit"],
            player=params["player"],
            jersey_numbers=params["jersey_numbers"],
        )
        st.session_state.payload = result["payload"]
        upload_result = prepare_result["compressed_result"]
        update_warning_state(upload_result.warnings, audio_status=upload_result.audio_status)
        clear_audio_confirmation()
        st.success(f"Saved {len(result['ai_tags'])} AI tag(s) to the sidecar JSON file.")
    except RuntimeError as error:
        st.error(str(error))


def run_player_prepare(video_path, allow_audio_drop=False):
    logger = setup_logger()

    try:
        result = prepare_player_entity_session(
            video_path=video_path,
            index_name="highlight-reel-index",
            logger=logger,
            allow_audio_drop=allow_audio_drop,
        )
        upload_result = result["compression_result"]
        st.session_state.player_session = result["session"]

        update_warning_state(upload_result.warnings, audio_status=upload_result.audio_status)
        clear_audio_confirmation()
        if result["session"].get("face_candidates"):
            st.success("Player search preparation finished. Choose a face cluster to continue.")
        else:
            st.info("Preparation finished, but no usable face clusters were found. Use the fallback text search below.")
    except RuntimeError as error:
        st.error(str(error))


def run_player_highlight_generation(params):
    logger = setup_logger()

    try:
        refresh_player_session()
        selected_paths = params["selected_paths"]
        if not selected_paths:
            st.error("Select at least one reference image before generating player highlights.")
            return

        st.session_state.player_session = update_reference_image_selection(
            st.session_state.video_path,
            selected_paths,
        )
        st.session_state.player_session = create_or_replace_player_entity(
            st.session_state.video_path,
            params["player_name"],
            logger,
        )

        result = generate_player_highlights(
            video_path=st.session_state.video_path,
            tag_file=st.session_state.tag_file,
            prompts=params["prompts"],
            buffer_seconds=params["buffer_seconds"],
            search_options=params["search_options"],
            transcription_options=params["transcription_options"],
            threshold=params["threshold"],
            page_limit=params["page_limit"],
        )
        st.session_state.player_session = result["session"]
        st.session_state.payload = result["payload"]
        st.success(f"Saved {len(result['ai_tags'])} player-specific AI tag(s) to the sidecar JSON file.")
    except (RuntimeError, ValueError) as error:
        st.error(str(error))


def run_reel_export(params, allow_audio_drop=False):
    try:
        result = build_reel_from_tags(
            input_path=st.session_state.video_path,
            tags=st.session_state.payload.get("tags", []),
            output_path=params["output_path"],
            manual_only=params["manual_only"],
            filter_jersey=params["filter_jersey"],
            selected_ids=params["selected_ids"],
            allow_audio_drop=allow_audio_drop,
        )
        media_result = result["media_result"]

        if media_result.requires_audio_confirmation:
            queue_audio_confirmation("export_reel", params, media_result.ffmpeg_error_summary)
            return

        if not media_result.succeeded:
            st.error(media_result.ffmpeg_error_summary or "Highlight reel export failed.")
            return

        st.session_state.generated_output = result["output_path"]
        update_warning_state(media_result.warnings, audio_status=media_result.audio_status)
        clear_audio_confirmation()
        st.success(f"Generated reel with {len(result['selected_tags'])} selected tag(s).")
    except (FileNotFoundError, RuntimeError, ValueError) as error:
        st.error(str(error))


def render_pending_audio_confirmation():
    pending_action = st.session_state.pending_audio_action
    if not pending_action:
        return

    st.warning(st.session_state.pending_audio_message)
    continue_column, cancel_column = st.columns(2)

    if continue_column.button("Continue Without Audio", use_container_width=True):
        action_type = pending_action["type"]
        params = pending_action["params"]
        if action_type == "export_reel":
            run_reel_export(params, allow_audio_drop=True)

    if cancel_column.button("Cancel", use_container_width=True):
        clear_audio_confirmation()
        st.info("Operation cancelled.")


def render_warning_state():
    for warning in st.session_state.latest_warnings:
        st.warning(warning)


def render_tag_summary():
    payload = st.session_state.payload or {"tags": []}
    tags = payload.get("tags", [])
    accepted_count = len([tag for tag in tags if tag.get("accepted")])
    manual_count = len([tag for tag in tags if tag.get("source") in {MANUAL_TOUCH_SOURCE, MANUAL_JERSEY_SOURCE}])

    col1, col2, col3 = st.columns(3)
    col1.metric("Total Tags", len(tags))
    col2.metric("Accepted Tags", accepted_count)
    col3.metric("Manual Tags", manual_count)
    st.caption(f"Tag file: `{st.session_state.tag_file}`")


def render_player_session_status():
    session = refresh_player_session()
    if not session:
        return

    tags = session.get("search_matches", [])
    entities = session.get("person_entities", [])
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Face Clusters", len(session.get("face_candidates", [])))
    col2.metric("Player Entities", len(entities))
    col3.metric("Search Matches", len(tags))
    col4.metric("Selected Images", len(selected_reference_images(session)))

    jobs = session.get("jobs", {})
    st.caption(
        " | ".join(
            f"{name}: {job.get('status', 'pending')}"
            for name, job in jobs.items()
        )
    )

    indexing_status = jobs.get("indexing", {}).get("status", "pending")
    face_status = jobs.get("extracting_faces", {}).get("status", "pending")
    if not player_preparation_needs_run(session):
        st.success("Upload processing is ready. Choose the player's face cluster to continue.")
        return

    if "failed" in {indexing_status, face_status}:
        st.warning("Player search preparation is incomplete. Retry below or use the fallback text search.")
        for job_name in ("indexing", "extracting_faces"):
            last_error = jobs.get(job_name, {}).get("last_error")
            if last_error:
                st.caption(f"{job_name}: {last_error}")
        if st.button("Retry Player Search Preparation", use_container_width=True):
            st.session_state.player_prepare_attempted_for = st.session_state.video_path
            with st.spinner("Retrying player search preparation..."):
                run_player_prepare(st.session_state.video_path, allow_audio_drop=False)
        return

    st.info("Player search preparation runs automatically after upload.")


def render_manual_tagging():
    st.subheader("Manual Tagging")
    duration = max(st.session_state.video_duration, 1.0)
    preview_time = st.slider("Preview timestamp (seconds)", 0.0, float(duration), float(st.session_state.manual_start), 0.5)

    start_column, end_column = st.columns(2)
    if start_column.button("Mark Start", use_container_width=True):
        st.session_state.manual_start = round(preview_time, 2)
    if end_column.button("Mark End", use_container_width=True):
        st.session_state.manual_end = round(preview_time, 2)

    st.write(f"Start: `{st.session_state.manual_start:.2f}s`  End: `{st.session_state.manual_end:.2f}s`")

    manual_label = st.text_input("Highlight label", value="Manual highlight", key="manual_label")
    manual_jerseys = st.text_input("Jersey numbers", value="", key="manual_jerseys")
    manual_notes = st.text_area("Notes", value="", key="manual_notes")

    if st.button("Save Highlight", use_container_width=True):
        if st.session_state.manual_end <= st.session_state.manual_start:
            st.error("End time must be greater than start time.")
        else:
            jersey_numbers = normalize_jersey_numbers(manual_jerseys)
            source = MANUAL_JERSEY_SOURCE if jersey_numbers else MANUAL_TOUCH_SOURCE
            manual_tag = create_tag(
                start_sec=st.session_state.manual_start,
                end_sec=st.session_state.manual_end,
                source=source,
                label=manual_label,
                jersey_numbers=jersey_numbers,
                notes=manual_notes,
                accepted=True,
            )
            payload = replace_or_add_tag(st.session_state.payload, manual_tag)
            persist_payload(payload)
            st.success("Manual tag saved.")


def render_existing_tags():
    st.subheader("Review Tags")
    tags = sorted(st.session_state.payload.get("tags", []), key=lambda tag: (tag["start_sec"], tag["end_sec"], tag["id"]))

    if not tags:
        st.info("No tags available yet.")
        return

    for tag in tags:
        title = format_tag_label(tag)
        with st.expander(title, expanded=False):
            st.write(f"Source: `{tag['source']}`")
            st.write(f"Accepted: `{tag['accepted']}`")
            if tag.get("query"):
                st.write(f"Query: `{tag['query']}`")
            if tag.get("entity_name"):
                st.write(f"Entity: `{tag['entity_name']}`")
            if tag.get("score") is not None:
                st.write(f"Score: `{tag['score']}`")

            jersey_value = ", ".join(tag.get("jersey_numbers", []))
            notes_value = tag.get("notes", "")
            label_value = tag.get("label", "")

            jersey_key = f"jerseys_{tag['id']}"
            notes_key = f"notes_{tag['id']}"
            label_key = f"label_{tag['id']}"

            st.text_input("Jersey numbers", value=jersey_value, key=jersey_key)
            st.text_input("Label", value=label_value, key=label_key)
            st.text_area("Notes", value=notes_value, key=notes_key)

            keep_column, reject_column, save_column = st.columns(3)

            if keep_column.button("Keep", key=f"keep_{tag['id']}", use_container_width=True):
                payload = update_tag(st.session_state.payload, tag["id"], accepted=True)
                persist_payload(payload)
                st.success("Tag kept.")

            if reject_column.button("Reject", key=f"reject_{tag['id']}", use_container_width=True):
                payload = update_tag(st.session_state.payload, tag["id"], accepted=False)
                persist_payload(payload)
                st.warning("Tag rejected.")

            if save_column.button("Assign Jersey", key=f"save_{tag['id']}", use_container_width=True):
                jersey_numbers = normalize_jersey_numbers(st.session_state[jersey_key])
                updated_source = tag["source"]
                if jersey_numbers and tag["source"] == AI_SOURCE:
                    updated_source = MANUAL_JERSEY_SOURCE

                payload = update_tag(
                    st.session_state.payload,
                    tag["id"],
                    jersey_numbers=jersey_numbers,
                    notes=st.session_state[notes_key],
                    label=st.session_state[label_key],
                    source=updated_source,
                )
                persist_payload(payload)
                st.success("Tag updated.")


def render_export_controls():
    st.subheader("Export Reel")
    export_mode = st.radio(
        "Export mode",
        ("All accepted highlights", "Selected jersey", "Selected tags only"),
        horizontal=True,
    )
    manual_only = st.checkbox("Manual tags only", value=False)
    output_path = st.text_input("Output file", value="highlight_reel.mp4")

    filter_jersey = []
    selected_ids = []

    if export_mode == "Selected jersey":
        jersey_input = st.text_input("Filter jersey numbers", value="")
        filter_jersey = normalize_jersey_numbers(jersey_input)

    if export_mode == "Selected tags only":
        tag_options = {
            format_tag_label(tag): tag["id"]
            for tag in select_export_tags(st.session_state.payload.get("tags", []), manual_only=manual_only)
        }
        selected_labels = st.multiselect("Choose tags", list(tag_options.keys()))
        selected_ids = [tag_options[label] for label in selected_labels]

    if st.button("Build Highlight Reel", use_container_width=True):
        export_params = {
            "output_path": output_path,
            "manual_only": manual_only,
            "filter_jersey": filter_jersey,
            "selected_ids": selected_ids,
        }
        run_reel_export(export_params, allow_audio_drop=False)


def render_player_clusters():
    session = refresh_player_session()
    if not session:
        return

    st.subheader("Player Clusters")
    candidates = session.get("face_candidates", [])
    if not candidates:
        if player_preparation_needs_run(session):
            st.info("Processing is still preparing player face clusters.")
        else:
            st.info("No usable face clusters were found. Use the fallback text search below.")
        return

    selected_group_id = session.get("selected_person_group_id")
    for candidate in candidates:
        with st.container(border=True):
            st.write(
                f"Cluster `{candidate['group_id']}` | faces: `{candidate.get('sample_count', 0)}` | "
                f"quality: `{candidate.get('quality_score', 0)}`"
            )
            st.image(candidate.get("thumbnail_paths", []), width=110)
            if selected_group_id == candidate["group_id"]:
                st.caption("Selected cluster")
            if st.button("Use This Cluster", key=f"use_cluster_{candidate['group_id']}", use_container_width=True):
                st.session_state.player_session = select_player_group(st.session_state.video_path, candidate["group_id"])
                st.success(f"Selected {candidate['group_id']}. You can review the reference images or name the player now.")


def _selected_reference_paths_from_ui(session):
    current_group = session.get("selected_person_group_id")
    reference_images = [
        image for image in session.get("reference_images", [])
        if image.get("group_id") == current_group
    ]
    selected_paths = []
    for index, image in enumerate(reference_images):
        key = f"ref_select_{current_group}_{index}"
        if st.session_state.get(key, image.get("selected_by_user", False)):
            selected_paths.append(image["path"])
    return reference_images, selected_paths


def render_reference_image_selection():
    session = refresh_player_session()
    if not session or not session.get("selected_person_group_id"):
        return

    reference_images = [
        image for image in session.get("reference_images", [])
        if image.get("group_id") == session.get("selected_person_group_id")
    ]
    if not reference_images:
        return

    st.caption("The top reference images are auto-selected. Review them only if you want to fine-tune the player entity.")
    with st.expander("Optional: Review Reference Images", expanded=False):
        columns = st.columns(5)
        for index, image in enumerate(reference_images):
            column = columns[index % len(columns)]
            key = f"ref_select_{session['selected_person_group_id']}_{index}"
            with column:
                st.image(image["path"], use_container_width=True)
                st.checkbox("Use", value=image.get("selected_by_user", False), key=key)

        if st.button("Save Reference Image Selection", use_container_width=True):
            _, selected_paths = _selected_reference_paths_from_ui(session)
            st.session_state.player_session = update_reference_image_selection(
                st.session_state.video_path,
                selected_paths,
            )
            st.success("Reference image selection saved.")


def render_player_highlight_controls():
    session = refresh_player_session()
    if not session:
        return
    if not session.get("selected_person_group_id"):
        if session.get("face_candidates"):
            st.info("Choose a face cluster first, then optionally review images and name the player.")
        return

    st.subheader("Name Player And Generate Highlights")
    current_entity = next(
        (
            entity for entity in reversed(session.get("person_entities", []))
            if entity.get("session_id") == session.get("session_id")
        ),
        None,
    )
    default_player_name = current_entity.get("entity_name") if current_entity else ""
    player_name = st.text_input("Player name", value=default_player_name, key="player_name_input")
    prompts_input = st.text_input(
        "Player search prompts",
        value=st.session_state.player_prompts_input,
        key="player_prompts_input",
    )
    st.caption("Default prompts start with `goal, audience excited`, and you can edit them before running search.")
    buffer_seconds = st.slider("Player highlight buffer (seconds)", 0, 10, 5)

    with st.expander("Advanced Search Settings", expanded=False):
        left_column, right_column = st.columns(2)
        search_options = left_column.multiselect(
            "Player search options",
            options=["visual", "audio", "transcription"],
            default=["visual", "audio", "transcription"],
            key="player_search_options",
        )
        transcription_options = right_column.multiselect(
            "Player transcription options",
            options=["semantic", "lexical"],
            default=["semantic", "lexical"],
            key="player_transcription_options",
        )

        threshold = st.selectbox("Player confidence threshold", ("low", "medium", "high"), index=0, key="player_threshold")
        page_limit = st.slider("Player results per query", 1, 20, 12, key="player_page_limit")

    if st.button("Generate Player Highlight Candidates", use_container_width=True):
        prompts = [prompt.strip() for prompt in prompts_input.split(",") if prompt.strip()]
        _, selected_paths = _selected_reference_paths_from_ui(session)
        run_player_highlight_generation(
            {
                "player_name": player_name.strip(),
                "selected_paths": selected_paths,
                "prompts": prompts,
                "buffer_seconds": buffer_seconds,
                "search_options": search_options,
                "transcription_options": transcription_options,
                "threshold": threshold,
                "page_limit": page_limit,
            }
        )


initialize_state()

uploaded_file = st.file_uploader("Upload a sports video", type=["mp4", "mov"])

if uploaded_file is not None:
    reset_state_for_upload(uploaded_file.name)
    video_path = save_uploaded_video(uploaded_file)
    tag_file = default_tag_file_for_video(video_path)

    st.session_state.video_path = video_path
    st.session_state.video_duration = get_video_duration(video_path)
    st.session_state.tag_file = tag_file
    st.session_state.payload = load_existing_tags(tag_file, video_path=video_path)
    st.session_state.player_session = load_player_entity_session(video_path)
    st.video(uploaded_file)

    ensure_auto_player_prepare(video_path)
    render_pending_audio_confirmation()
    render_warning_state()

    with st.expander("Player Entity Search (Beta)", expanded=True):
        st.write("Upload processing starts automatically. Choose a cluster once the player faces are ready.")
        render_player_session_status()
        render_player_clusters()
        render_reference_image_selection()
        render_player_highlight_controls()

    with st.expander("Text-Only AI Search", expanded=False):
        queries_input = st.text_input("Base highlight queries", ", ".join(DEFAULT_QUERIES))
        player_input = st.text_input("Player name", "")
        jersey_input = st.text_input("Jersey numbers for AI query expansion", "")
        buffer_seconds = st.slider("Buffer (seconds)", 0, 10, 5)

        advanced_left, advanced_right = st.columns(2)
        search_options = advanced_left.multiselect(
            "Search options",
            options=["transcription", "visual", "audio"],
            default=["transcription"],
        )
        transcription_options = advanced_right.multiselect(
            "Transcription options",
            options=["semantic", "lexical"],
            default=["semantic", "lexical"],
        )

        threshold = st.selectbox("Confidence threshold", ("low", "medium", "high"), index=0)
        page_limit = st.slider("Results per query", 1, 20, 12)

        if st.button("Generate AI Highlight Candidates", use_container_width=True):
            queries = [query.strip() for query in queries_input.split(",") if query.strip()]
            ai_params = {
                "video_path": video_path,
                "queries": queries,
                "buffer_seconds": buffer_seconds,
                "search_options": search_options,
                "transcription_options": transcription_options,
                "threshold": threshold,
                "page_limit": page_limit,
                "player": player_input or None,
                "jersey_numbers": normalize_jersey_numbers(jersey_input),
            }
            run_ai_candidate_generation(ai_params, allow_audio_drop=False)

    if st.session_state.payload:
        render_tag_summary()
        render_manual_tagging()
        render_existing_tags()
        render_export_controls()

    if st.session_state.generated_output and os.path.exists(st.session_state.generated_output):
        st.subheader("Generated Reel")
        st.video(st.session_state.generated_output)
