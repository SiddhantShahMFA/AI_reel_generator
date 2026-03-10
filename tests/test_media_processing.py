import unittest

from utils.media_processing import (
    AUDIO_STATUS_DROPPED,
    AUDIO_STATUS_FAILED,
    MediaProcessResult,
    build_failure_result,
    is_probable_corrupt_audio,
    summarize_ffmpeg_error,
)


class MediaProcessingTests(unittest.TestCase):
    def test_detects_probable_corrupt_aac_errors(self):
        stderr = (
            "[aac @ 0x123] Sample rate index in program config element does not match\n"
            "[aist#0:1/aac @ 0x456] Error submitting packet to decoder: Invalid data found when processing input\n"
        )

        self.assertTrue(is_probable_corrupt_audio(stderr))

    def test_summarize_ffmpeg_error_returns_actionable_audio_message(self):
        stderr = "[aac @ 0x123] Prediction is not allowed in AAC-LC."

        summary = summarize_ffmpeg_error(stderr)

        self.assertIn("Corrupt audio stream detected", summary)
        self.assertIn("without audio", summary)

    def test_build_failure_result_can_require_audio_confirmation(self):
        result = build_failure_result(
            "[aac] invalid band type",
            warnings=["repair failed"],
            requires_audio_confirmation=True,
        )

        self.assertEqual(result.audio_status, AUDIO_STATUS_FAILED)
        self.assertTrue(result.requires_audio_confirmation)
        self.assertEqual(result.warnings, ["repair failed"])

    def test_media_process_result_succeeded_tracks_audio_drop(self):
        result = MediaProcessResult(output_path="out.mp4", audio_status=AUDIO_STATUS_DROPPED)

        self.assertTrue(result.succeeded)


if __name__ == "__main__":
    unittest.main()
