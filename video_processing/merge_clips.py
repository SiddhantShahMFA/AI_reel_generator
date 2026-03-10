from moviepy import VideoFileClip, concatenate_videoclips

from utils.media_processing import (
    AUDIO_STATUS_DROPPED,
    AUDIO_STATUS_OK,
    MediaProcessResult,
    build_failure_result,
    cleanup_output_file,
)


def _close_clips(clips, final_clip=None):
    for clip in clips:
        clip.close()
    if final_clip is not None:
        final_clip.close()


def _merge_with_audio_mode(clip_paths, output_path, include_audio):
    cleanup_output_file(output_path)
    clips = []
    final_clip = None

    try:
        clips = [VideoFileClip(path, audio=include_audio) for path in clip_paths]
        final_clip = concatenate_videoclips(clips, method="compose")
        write_kwargs = {"codec": "libx264", "fps": 25}
        if include_audio:
            write_kwargs["audio_codec"] = "aac"
        else:
            write_kwargs["audio"] = False
        final_clip.write_videofile(output_path, **write_kwargs)
        return None
    except Exception as error:
        cleanup_output_file(output_path)
        return str(error)
    finally:
        _close_clips(clips, final_clip=final_clip)


def merge_clips(clip_paths, output_path, allow_audio_drop=False):
    """
    Concatenates clips and retries without audio if decoding the source audio fails.
    """
    normal_error = _merge_with_audio_mode(clip_paths, output_path, include_audio=True)
    if normal_error is None:
        return MediaProcessResult(output_path=output_path, audio_status=AUDIO_STATUS_OK)

    warning = "Clip merge hit an audio decoding/filtering error."
    if not allow_audio_drop:
        return build_failure_result(
            normal_error,
            warnings=[warning],
            requires_audio_confirmation=True,
        )

    silent_error = _merge_with_audio_mode(clip_paths, output_path, include_audio=False)
    if silent_error is None:
        return MediaProcessResult(
            output_path=output_path,
            audio_status=AUDIO_STATUS_DROPPED,
            warnings=[warning, "Merged output was rebuilt without audio."],
            ffmpeg_error_summary="Merged output was rebuilt without audio.",
        )

    return build_failure_result(silent_error, warnings=[warning])
