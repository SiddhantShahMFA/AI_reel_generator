import os
import sys

import streamlit as st

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.helpers import cleanup_temp_files, ensure_directory, get_video_duration
from utils.highlight_workflow import (
    DEFAULT_QUERIES,
    build_reel_from_tags,
    load_existing_tags,
    prepare_video_ids,
    search_and_update_tags,
)
from utils.logging import setup_logger
from utils.media_processing import AUDIO_STATUS_DROPPED, AUDIO_STATUS_REPAIRED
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
        "manual_start": 0.0,
        "manual_end": 5.0,
        "generated_output": None,
        "pending_audio_action": None,
        "pending_audio_message": "",
        "latest_warnings": [],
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
    st.session_state.manual_start = 0.0
    st.session_state.manual_end = 5.0
    st.session_state.generated_output = None
    st.session_state.pending_audio_action = None
    st.session_state.pending_audio_message = ""
    st.session_state.latest_warnings = []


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
    compressed_path = None

    try:
        prepare_result = prepare_video_ids(
            input_path=params["video_path"],
            index_name="highlight-reel-index",
            logger=logger,
            allow_audio_drop=allow_audio_drop,
        )
        compression_result = prepare_result["compressed_result"]

        if compression_result.requires_audio_confirmation:
            queue_audio_confirmation("generate_ai", params, compression_result.ffmpeg_error_summary)
            return

        if prepare_result["index_id"] is None or prepare_result["video_id"] is None:
            st.error(compression_result.ffmpeg_error_summary or "Compression failed.")
            return

        if compression_result.output_path:
            compressed_path = compression_result.output_path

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
        update_warning_state(compression_result.warnings, audio_status=compression_result.audio_status)
        clear_audio_confirmation()
        st.success(f"Saved {len(result['ai_tags'])} AI tag(s) to the sidecar JSON file.")
    except RuntimeError as error:
        st.error(str(error))
    finally:
        cleanup_temp_files([compressed_path])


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
        if action_type == "generate_ai":
            run_ai_candidate_generation(params, allow_audio_drop=True)
        elif action_type == "export_reel":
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
    st.video(uploaded_file)

    render_pending_audio_confirmation()
    render_warning_state()

    with st.expander("AI Search Inputs", expanded=True):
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
