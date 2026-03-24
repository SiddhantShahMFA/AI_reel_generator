import os
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

ffmpeg_module = types.ModuleType("ffmpeg")
sys.modules.setdefault("ffmpeg", ffmpeg_module)

clip_generator_module = types.ModuleType("video_processing.clip_generator")
clip_generator_module.extract_clip = Mock()
sys.modules.setdefault("video_processing.clip_generator", clip_generator_module)

formatting_module = types.ModuleType("video_processing.formatting")
formatting_module.resize_to_vertical = Mock()
sys.modules.setdefault("video_processing.formatting", formatting_module)

merge_clips_module = types.ModuleType("video_processing.merge_clips")
merge_clips_module.merge_clips = Mock()
sys.modules.setdefault("video_processing.merge_clips", merge_clips_module)

from utils.highlight_workflow import prepare_video_ids


class HighlightWorkflowTests(unittest.TestCase):
    @patch("utils.highlight_workflow.wait_for_indexed_asset")
    @patch("utils.highlight_workflow.create_indexed_asset")
    @patch("utils.highlight_workflow.wait_for_asset_ready")
    @patch("utils.highlight_workflow.create_asset")
    @patch("utils.highlight_workflow.create_index")
    def test_prepare_video_ids_uploads_raw_input_without_compressing(
        self,
        mock_create_index,
        mock_create_asset,
        mock_wait_for_asset_ready,
        mock_create_indexed_asset,
        mock_wait_for_indexed_asset,
    ):
        mock_create_index.return_value = "index_1"
        mock_create_asset.return_value = {"_id": "asset_1"}
        mock_create_indexed_asset.return_value = "indexed_1"

        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = os.path.join(temp_dir, "match.mp4")
            with open(input_path, "wb") as handle:
                handle.write(b"video-data")

            logger = Mock()
            result = prepare_video_ids(input_path, "highlight-reel-index", logger)

        self.assertEqual(result["index_id"], "index_1")
        self.assertEqual(result["video_id"], "indexed_1")
        self.assertEqual(result["asset_id"], "asset_1")
        self.assertEqual(result["indexed_asset_id"], "indexed_1")
        self.assertIsNone(result["compressed_result"].output_path)
        mock_create_asset.assert_called_once_with(input_path, metadata={"source": "ai-highlight-reel"})
        mock_wait_for_asset_ready.assert_called_once_with("asset_1")
        mock_create_indexed_asset.assert_called_once_with("index_1", "asset_1")
        mock_wait_for_indexed_asset.assert_called_once_with("index_1", "indexed_1")
