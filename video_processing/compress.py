import ffmpeg

from utils.media_processing import (
    AUDIO_STATUS_DROPPED,
    AUDIO_STATUS_OK,
    AUDIO_STATUS_REPAIRED,
    MediaProcessResult,
    build_failure_result,
    cleanup_output_file,
)


def _compress_with_mode(input_path, output_path, mode):
    cleanup_output_file(output_path)

    input_kwargs = {}
    output_kwargs = {
        "vf": "scale=-1:720",
        "crf": 28,
        "preset": "fast",
        "movflags": "+faststart",
        "pix_fmt": "yuv420p",
        "c:v": "libx264",
    }

    if mode == "normal":
        output_kwargs.update({"c:a": "aac", "b:a": "128k", "ac": 2, "ar": 44100})
    elif mode == "repair":
        input_kwargs.update({"fflags": "+discardcorrupt", "err_detect": "ignore_err"})
        output_kwargs.update(
            {
                "c:a": "aac",
                "b:a": "128k",
                "ac": 2,
                "ar": 44100,
                "af": "aresample=async=1:first_pts=0",
            }
        )
    elif mode == "video_only":
        output_kwargs.update({"an": None})
    else:
        raise ValueError(f"Unsupported compression mode: {mode}")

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


def compress_video(input_path, output_path, allow_audio_drop=False):
    """
    Compresses the input video to 720p and hardens the pipeline against bad AAC audio.
    """
    normal_error = _compress_with_mode(input_path, output_path, "normal")
    if normal_error is None:
        return MediaProcessResult(output_path=output_path, audio_status=AUDIO_STATUS_OK)

    repair_error = _compress_with_mode(input_path, output_path, "repair")
    if repair_error is None:
        warning = "Source audio required repair before compression succeeded."
        return MediaProcessResult(
            output_path=output_path,
            audio_status=AUDIO_STATUS_REPAIRED,
            warnings=[warning],
            ffmpeg_error_summary=warning,
        )

    warnings = [
        "Initial audio decode failed during compression.",
        "Audio repair attempt also failed.",
    ]
    if not allow_audio_drop:
        return build_failure_result(
            repair_error or normal_error,
            warnings=warnings,
            requires_audio_confirmation=True,
        )

    silent_error = _compress_with_mode(input_path, output_path, "video_only")
    if silent_error is None:
        warning = "Compressed output was generated without audio after repair failed."
        return MediaProcessResult(
            output_path=output_path,
            audio_status=AUDIO_STATUS_DROPPED,
            warnings=warnings + [warning],
            ffmpeg_error_summary=warning,
        )

    return build_failure_result(silent_error, warnings=warnings)
