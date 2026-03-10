import os
from dataclasses import dataclass, field
from typing import List, Optional


AUDIO_STATUS_OK = "ok"
AUDIO_STATUS_REPAIRED = "repaired"
AUDIO_STATUS_DROPPED = "dropped"
AUDIO_STATUS_FAILED = "failed"

CORRUPT_AUDIO_PATTERNS = (
    "error submitting packet to decoder",
    "invalid data found when processing input",
    "sample rate index in program config element does not match",
    "prediction is not allowed in aac-lc",
    "channel element",
    "reserved bit set",
    "number of bands",
    "invalid band type",
    "decode_pce",
    "skip_data_stream_element",
    "ms_present = 3 is reserved",
    "sbr was found before the first channel element",
    "audio parameters changed to",
    "failed to configure output pad on auto_aresample",
    "error reinitializing filters",
    "aac",
)


@dataclass
class MediaProcessResult:
    output_path: Optional[str]
    audio_status: str
    warnings: List[str] = field(default_factory=list)
    ffmpeg_error_summary: str = ""
    requires_audio_confirmation: bool = False

    @property
    def succeeded(self) -> bool:
        return self.output_path is not None and self.audio_status in {
            AUDIO_STATUS_OK,
            AUDIO_STATUS_REPAIRED,
            AUDIO_STATUS_DROPPED,
        }


def cleanup_output_file(output_path):
    if output_path and os.path.exists(output_path):
        os.remove(output_path)


def is_probable_corrupt_audio(error_text):
    lowered = (error_text or "").lower()
    return any(pattern in lowered for pattern in CORRUPT_AUDIO_PATTERNS)


def summarize_ffmpeg_error(error_text):
    if not error_text:
        return "FFmpeg failed to process the media."

    if is_probable_corrupt_audio(error_text):
        return (
            "Corrupt audio stream detected while decoding AAC. "
            "The pipeline can retry without audio if you approve."
        )

    lines = [line.strip() for line in error_text.splitlines() if line.strip()]
    if not lines:
        return "FFmpeg failed to process the media."
    return lines[-1]


def build_failure_result(
    error_text,
    warnings=None,
    requires_audio_confirmation=False,
):
    return MediaProcessResult(
        output_path=None,
        audio_status=AUDIO_STATUS_FAILED,
        warnings=list(warnings or []),
        ffmpeg_error_summary=summarize_ffmpeg_error(error_text),
        requires_audio_confirmation=requires_audio_confirmation,
    )
