import argparse
import os
import sys

from utils.helpers import cleanup_temp_files
from utils.highlight_workflow import (
    DEFAULT_QUERIES,
    build_reel_from_tags,
    ensure_data_directories,
    load_existing_tags,
    prepare_video_ids,
    search_and_update_tags,
)
from utils.logging import setup_logger
from utils.media_processing import AUDIO_STATUS_DROPPED, AUDIO_STATUS_REPAIRED
from utils.tagging import default_tag_file_for_video, filter_tags, normalize_jersey_numbers


def parse_args():
    parser = argparse.ArgumentParser(description="AI Highlight Reel Generator")
    parser.add_argument(
        "--input",
        "-i",
        type=str,
        default=None,
        help="Input video file path. Required when not using --video-id/--index-id.",
    )
    parser.add_argument(
        "--queries",
        "-q",
        type=str,
        nargs="+",
        default=DEFAULT_QUERIES,
        help="List of base highlight queries.",
    )
    parser.add_argument("--output", "-o", type=str, default="highlight_reel.mp4", help="Output filename")
    parser.add_argument("--buffer", "-b", type=int, default=5, help="Buffer time in seconds around each highlight")
    parser.add_argument("--index", type=str, default="highlight-reel-index", help="Twelve Labs index name")
    parser.add_argument("--video-id", type=str, help="Skip upload and use an existing Twelve Labs video ID")
    parser.add_argument("--index-id", type=str, help="Use an existing Twelve Labs index ID")
    parser.add_argument("--player", type=str, help="Player name to include in generated highlight queries")
    parser.add_argument(
        "--jersey",
        type=str,
        nargs="+",
        default=[],
        help="Jersey number filters to include in generated highlight queries",
    )
    parser.add_argument("--tag-file", type=str, help="Path to a sidecar JSON tag file")
    parser.add_argument("--manual-only", action="store_true", help="Build the reel from accepted manual tags only")
    parser.add_argument(
        "--filter-jersey",
        type=str,
        nargs="+",
        default=[],
        help="Only export accepted tags that include these jersey numbers",
    )
    parser.add_argument(
        "--search-options",
        type=str,
        nargs="+",
        default=["transcription"],
        metavar="OPTION",
        help="Search modalities to use (e.g. transcription visual audio).",
    )
    parser.add_argument(
        "--transcription-options",
        type=str,
        nargs="+",
        default=["semantic", "lexical"],
        metavar="OPTION",
        help="Transcription sub-options to use (e.g. semantic lexical).",
    )
    parser.add_argument(
        "--threshold",
        type=str,
        default="low",
        choices=["low", "medium", "high"],
        help="Confidence threshold for search results.",
    )
    parser.add_argument(
        "--page-limit",
        type=int,
        default=12,
        help="Maximum number of search results per query.",
    )
    return parser.parse_args()


def resolve_tag_file(args):
    if args.tag_file:
        return args.tag_file
    if args.input:
        return default_tag_file_for_video(args.input)
    fallback_name = args.video_id or "highlight_session"
    return os.path.join("data", "tags", f"{fallback_name}.tags.json")


def validate_args(args, logger):
    if not (args.video_id and args.index_id):
        if not args.input:
            logger.error("--input/-i is required when not providing both --video-id and --index-id.")
            sys.exit(1)
        if not os.path.exists(args.input):
            logger.error(f"Input file not found: {args.input}")
            sys.exit(1)
    elif args.input and not os.path.exists(args.input):
        logger.error(f"Input file not found: {args.input}")
        sys.exit(1)

    if args.manual_only and not os.path.exists(resolve_tag_file(args)):
        logger.error("Manual-only export requires an existing tag file.")
        sys.exit(1)


def prompt_continue_without_audio(logger, summary):
    if not sys.stdin.isatty():
        logger.error("%s Re-run interactively to approve continue-without-audio fallback.", summary)
        return False

    print(summary)
    answer = input("Audio repair failed. Continue without audio? [y/N]: ").strip().lower()
    return answer in {"y", "yes"}


def log_media_result(logger, media_result):
    for warning in media_result.warnings:
        logger.warning(warning)

    if media_result.audio_status == AUDIO_STATUS_REPAIRED:
        logger.warning("Audio was repaired so the pipeline could continue.")
    elif media_result.audio_status == AUDIO_STATUS_DROPPED:
        logger.warning("The pipeline continued without source audio.")


def main():
    args = parse_args()
    logger = setup_logger()
    validate_args(args, logger)

    ensure_data_directories()
    tag_file = resolve_tag_file(args)
    filter_jersey = normalize_jersey_numbers(args.filter_jersey)
    compressed_path = None

    try:
        compression_allow_audio_drop = False

        if args.manual_only:
            payload = load_existing_tags(tag_file, video_path=args.input)
            logger.info(f"Loaded existing tags from {tag_file}")
        else:
            while True:
                prepare_result = prepare_video_ids(
                    input_path=args.input,
                    index_name=args.index,
                    logger=logger,
                    video_id=args.video_id,
                    index_id=args.index_id,
                    allow_audio_drop=compression_allow_audio_drop,
                )
                compression_result = prepare_result["compressed_result"]

                if compression_result.requires_audio_confirmation:
                    approved = prompt_continue_without_audio(logger, compression_result.ffmpeg_error_summary)
                    if not approved:
                        sys.exit(1)
                    compression_allow_audio_drop = True
                    continue

                if compression_result.output_path:
                    compressed_path = compression_result.output_path
                    log_media_result(logger, compression_result)

                if prepare_result["index_id"] is None or prepare_result["video_id"] is None:
                    raise RuntimeError(compression_result.ffmpeg_error_summary or "Compression failed.")

                logger.info("Searching for AI highlight candidates...")
                search_result = search_and_update_tags(
                    tag_file=tag_file,
                    video_path=args.input,
                    index_id=prepare_result["index_id"],
                    video_id=prepare_result["video_id"],
                    queries=args.queries,
                    buffer_seconds=args.buffer,
                    search_options=args.search_options,
                    transcription_options=args.transcription_options,
                    threshold=args.threshold,
                    page_limit=args.page_limit,
                    player=args.player,
                    jersey_numbers=args.jersey,
                )
                payload = search_result["payload"]
                logger.info(
                    "Saved %s total tags (%s accepted) to %s",
                    len(payload.get("tags", [])),
                    len(filter_tags(payload.get("tags", []), accepted_only=True)),
                    tag_file,
                )
                break

        if not payload.get("tags"):
            logger.warning("No tags were available to build a highlight reel.")
            sys.exit(0)

        export_allow_audio_drop = compression_allow_audio_drop
        while True:
            export_result = build_reel_from_tags(
                input_path=args.input,
                tags=payload["tags"],
                output_path=args.output,
                manual_only=args.manual_only,
                filter_jersey=filter_jersey,
                allow_audio_drop=export_allow_audio_drop,
            )

            media_result = export_result["media_result"]
            if media_result.requires_audio_confirmation:
                approved = prompt_continue_without_audio(logger, media_result.ffmpeg_error_summary)
                if not approved:
                    sys.exit(1)
                export_allow_audio_drop = True
                continue

            if not media_result.succeeded:
                raise RuntimeError(media_result.ffmpeg_error_summary or "Highlight reel export failed.")

            log_media_result(logger, media_result)
            logger.info(
                "Done. Generated %s from %s selected tag(s).",
                export_result["output_path"],
                len(export_result["selected_tags"]),
            )
            break
    except FileNotFoundError as error:
        logger.error(str(error))
        sys.exit(1)
    except ValueError as error:
        logger.warning(str(error))
        sys.exit(0)
    except RuntimeError as error:
        logger.error(str(error))
        sys.exit(1)
    finally:
        cleanup_temp_files([compressed_path])


if __name__ == "__main__":
    main()
