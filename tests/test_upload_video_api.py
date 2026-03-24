import os
import tempfile
import unittest
from unittest.mock import Mock, patch

from api.assets import create_asset, wait_for_asset_ready
from api.upload_video import create_index, create_indexed_asset, wait_for_indexed_asset


class UploadVideoApiTests(unittest.TestCase):
    @patch("api.upload_video.requests.post")
    def test_create_index_uses_supported_marengo3_options(self, mock_post):
        response = Mock()
        response.status_code = 201
        response.json.return_value = {"_id": "index_1"}
        mock_post.return_value = response

        index_id = create_index("highlight-reel-index")

        self.assertEqual(index_id, "index_1")
        payload = mock_post.call_args.kwargs["json"]
        self.assertEqual(payload["models"][0]["model_name"], "marengo3.0")
        self.assertEqual(payload["models"][0]["model_options"], ["visual", "audio"])

    @patch("api.assets.requests.post")
    def test_create_asset_uploads_local_file(self, mock_post):
        response = Mock()
        response.status_code = 201
        response.json.return_value = {"_id": "asset_1"}
        mock_post.return_value = response

        with tempfile.TemporaryDirectory() as temp_dir:
            file_path = os.path.join(temp_dir, "clip.mp4")
            with open(file_path, "wb") as handle:
                handle.write(b"video")

            asset = create_asset(file_path)

        self.assertEqual(asset["_id"], "asset_1")
        files = mock_post.call_args.kwargs["files"]
        self.assertEqual(files["method"], (None, "direct"))
        self.assertEqual(files["filename"], (None, "clip.mp4"))
        self.assertEqual(files["file"][0], "clip.mp4")

    @patch("api.assets.retrieve_asset")
    def test_wait_for_asset_ready_polls_until_ready(self, mock_retrieve_asset):
        mock_retrieve_asset.side_effect = [
            {"status": "processing"},
            {"status": "ready", "_id": "asset_1"},
        ]

        asset = wait_for_asset_ready("asset_1", poll_interval=0)

        self.assertEqual(asset["status"], "ready")

    @patch("api.upload_video.requests.post")
    def test_create_indexed_asset_returns_identifier(self, mock_post):
        response = Mock()
        response.status_code = 202
        response.json.return_value = {"_id": "indexed_1"}
        mock_post.return_value = response

        indexed_asset_id = create_indexed_asset("index_1", "asset_1")

        self.assertEqual(indexed_asset_id, "indexed_1")

    @patch("api.upload_video.retrieve_indexed_asset")
    def test_wait_for_indexed_asset_polls_until_ready(self, mock_retrieve_indexed_asset):
        mock_retrieve_indexed_asset.side_effect = [
            {"status": "processing"},
            {"status": "ready", "_id": "indexed_1"},
        ]

        indexed_asset = wait_for_indexed_asset("index_1", "indexed_1", poll_interval=0)

        self.assertEqual(indexed_asset["status"], "ready")
