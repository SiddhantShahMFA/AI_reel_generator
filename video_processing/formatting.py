import os

from moviepy import CompositeVideoClip, ImageClip, TextClip, VideoFileClip
from moviepy.video.fx import Crop, Margin, Resize

from utils.media_processing import (
    AUDIO_STATUS_DROPPED,
    AUDIO_STATUS_OK,
    MediaProcessResult,
    build_failure_result,
    cleanup_output_file,
)


def _build_vertical_clip(clip, target_height):
    current_ratio = clip.w / clip.h
    target_ratio = 9 / 16

    if current_ratio > target_ratio:
        new_width = int(clip.h * target_ratio)
        x_center = clip.w / 2
        x1 = int(x_center - new_width / 2)
        x2 = int(x_center + new_width / 2)
        cropped_clip = clip.with_effects([Crop(x1=x1, y1=0, x2=x2, y2=clip.h)])
    else:
        new_height = int(clip.w / target_ratio)
        y_center = clip.h / 2
        y1 = int(y_center - new_height / 2)
        y2 = int(y_center + new_height / 2)
        cropped_clip = clip.with_effects([Crop(x1=0, y1=y1, x2=clip.w, y2=y2)])

    return cropped_clip.with_effects([Resize(height=target_height)])


def _write_clip_with_audio_mode(input_path, output_path, target_height, include_audio):
    cleanup_output_file(output_path)
    clip = None
    final_clip = None

    try:
        clip = VideoFileClip(input_path, audio=include_audio)
        final_clip = _build_vertical_clip(clip, target_height)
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
        if clip is not None:
            clip.close()
        if final_clip is not None:
            final_clip.close()


def resize_to_vertical(input_path, output_path, target_width=1080, target_height=1920, allow_audio_drop=False):
    """
    Resizes and crops the video to a vertical 9:16 aspect ratio.
    """
    normal_error = _write_clip_with_audio_mode(input_path, output_path, target_height, include_audio=True)
    if normal_error is None:
        return MediaProcessResult(output_path=output_path, audio_status=AUDIO_STATUS_OK)

    warning = "Vertical formatting hit an audio decoding/filtering error."
    if not allow_audio_drop:
        return build_failure_result(
            normal_error,
            warnings=[warning],
            requires_audio_confirmation=True,
        )

    silent_error = _write_clip_with_audio_mode(input_path, output_path, target_height, include_audio=False)
    if silent_error is None:
        return MediaProcessResult(
            output_path=output_path,
            audio_status=AUDIO_STATUS_DROPPED,
            warnings=[warning, "Formatted output was rebuilt without audio."],
            ffmpeg_error_summary="Formatted output was rebuilt without audio.",
        )

    return build_failure_result(silent_error, warnings=[warning])


def add_overlay(input_path, output_path, text=None, logo_path=None, allow_audio_drop=False):
    """
    Adds a text or logo overlay to the video.
    """
    cleanup_output_file(output_path)
    clip = None
    final = None

    def _compose(include_audio):
        local_clip = VideoFileClip(input_path, audio=include_audio)
        clips = [local_clip]

        if logo_path and os.path.exists(logo_path):
            logo = (
                ImageClip(logo_path)
                .with_duration(local_clip.duration)
                .with_effects([Resize(height=100), Margin(right=20, top=20, opacity=0)])
                .with_position(("right", "top"))
            )
            clips.append(logo)

        if text:
            try:
                txt_clip = (
                    TextClip(text=text, font_size=70, color="white", font="Arial-Bold")
                    .with_position("center")
                    .with_duration(5)
                )
                clips.append(txt_clip)
            except Exception as error:
                print(f"Text overlay failed (likely ImageMagick missing): {error}")

        composed = CompositeVideoClip(clips)
        return local_clip, composed

    try:
        clip, final = _compose(include_audio=True)
        final.write_videofile(output_path, codec="libx264", audio_codec="aac", fps=25)
        return MediaProcessResult(output_path=output_path, audio_status=AUDIO_STATUS_OK)
    except Exception as error:
        cleanup_output_file(output_path)
        warning = "Overlay rendering hit an audio decoding/filtering error."
        if clip is not None:
            clip.close()
        if final is not None:
            final.close()

        if not allow_audio_drop:
            return build_failure_result(
                str(error),
                warnings=[warning],
                requires_audio_confirmation=True,
            )

        try:
            clip, final = _compose(include_audio=False)
            final.write_videofile(output_path, codec="libx264", audio=False, fps=25)
            return MediaProcessResult(
                output_path=output_path,
                audio_status=AUDIO_STATUS_DROPPED,
                warnings=[warning, "Overlay output was rebuilt without audio."],
                ffmpeg_error_summary="Overlay output was rebuilt without audio.",
            )
        except Exception as silent_error:
            cleanup_output_file(output_path)
            return build_failure_result(str(silent_error), warnings=[warning])
    finally:
        if clip is not None:
            clip.close()
        if final is not None:
            final.close()
