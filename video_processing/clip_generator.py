import ffmpeg

from utils.media_processing import (
    AUDIO_STATUS_DROPPED,
    AUDIO_STATUS_OK,
    AUDIO_STATUS_REPAIRED,
    MediaProcessResult,
    build_failure_result,
    cleanup_output_file,
)


def _extract_with_mode(input_path, start_time, duration, output_path, mode):
    cleanup_output_file(output_path)
    input_kwargs = {"ss": start_time, "t": duration}
    output_kwargs = {}

    if mode == "copy":
        output_kwargs.update({"c": "copy"})
    elif mode == "normal":
        output_kwargs.update({"vcodec": "libx264", "acodec": "aac", "ac": 2, "ar": 44100, "pix_fmt": "yuv420p"})
    elif mode == "repair":
        input_kwargs.update({"fflags": "+discardcorrupt", "err_detect": "ignore_err"})
        output_kwargs.update(
            {
                "vcodec": "libx264",
                "acodec": "aac",
                "ac": 2,
                "ar": 44100,
                "af": "aresample=async=1:first_pts=0",
                "pix_fmt": "yuv420p",
            }
        )
    elif mode == "video_only":
        output_kwargs.update({"vcodec": "libx264", "an": None, "pix_fmt": "yuv420p"})
    else:
        raise ValueError(f"Unsupported clip extraction mode: {mode}")

    try:
        (
            ffmpeg
            .input(input_path, **input_kwargs)
            .output(output_path, **output_kwargs)
            .overwrite_output()
            .run(capture_stdout=True, capture_stderr=True)
        )
        return None
    except ffmpeg.Error as error:
        cleanup_output_file(output_path)
        return error.stderr.decode("utf8", errors="replace")


def extract_clip(input_path, start_time, end_time, output_path, allow_audio_drop=False):
    """
    Extracts a clip from the input video and retries with safer audio handling if needed.
    """
    duration = end_time - start_time
    if duration <= 0:
        return build_failure_result("Clip duration must be greater than zero.")

    copy_error = _extract_with_mode(input_path, start_time, duration, output_path, "copy")
    if copy_error is None:
        return MediaProcessResult(output_path=output_path, audio_status=AUDIO_STATUS_OK)

    normal_error = _extract_with_mode(input_path, start_time, duration, output_path, "normal")
    if normal_error is None:
        return MediaProcessResult(output_path=output_path, audio_status=AUDIO_STATUS_OK)

    repair_error = _extract_with_mode(input_path, start_time, duration, output_path, "repair")
    if repair_error is None:
        warning = "Clip audio required repair before extraction succeeded."
        return MediaProcessResult(
            output_path=output_path,
            audio_status=AUDIO_STATUS_REPAIRED,
            warnings=[warning],
            ffmpeg_error_summary=warning,
        )

    warnings = [
        "Clip extraction with copied streams failed.",
        "Clip re-encode with audio repair also failed.",
    ]
    if not allow_audio_drop:
        return build_failure_result(
            repair_error or normal_error or copy_error,
            warnings=warnings,
            requires_audio_confirmation=True,
        )

    silent_error = _extract_with_mode(input_path, start_time, duration, output_path, "video_only")
    if silent_error is None:
        warning = "Clip was extracted without audio after repair failed."
        return MediaProcessResult(
            output_path=output_path,
            audio_status=AUDIO_STATUS_DROPPED,
            warnings=warnings + [warning],
            ffmpeg_error_summary=warning,
        )

    return build_failure_result(silent_error, warnings=warnings)
