import os
import tempfile
import unittest
from unittest.mock import Mock, patch

from utils.media_processing import MediaProcessResult
from utils.player_entity_session import load_player_entity_session, save_player_entity_session
from utils.player_entity_workflow import (
    create_or_replace_player_entity,
    generate_player_highlights,
    prepare_player_entity_session,
    select_player_group,
)
from utils.query_builder import DEFAULT_ENTITY_EVENT_PROMPTS


class PlayerEntityWorkflowTests(unittest.TestCase):
    @patch("utils.player_entity_workflow.detect_face_candidates")
    @patch("utils.player_entity_workflow._prepare_video_ids")
    def test_prepare_player_entity_session_runs_indexing_and_face_extraction(self, mock_prepare_video_ids, mock_detect_faces):
        mock_prepare_video_ids.return_value = {
            "index_id": "index_1",
            "video_id": "video_1",
            "asset_id": "asset_1",
            "indexed_asset_id": "video_1",
            "compressed_result": MediaProcessResult(output_path="compressed.mp4", audio_status="ok"),
        }
        mock_detect_faces.return_value = [
            {
                "group_id": "group_0",
                "thumbnail_paths": ["a.jpg"],
                "image_paths": ["a.jpg"],
                "images": [{"path": "a.jpg", "width": 128, "height": 128, "score": 0.9}],
                "sample_count": 3,
                "quality_score": 0.9,
                "selected": False,
            }
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            video_path = os.path.join(temp_dir, "match.mp4")
            with open(video_path, "wb") as handle:
                handle.write(b"video-data")

            with patch("utils.player_entity_session.SESSION_DIR", temp_dir), patch(
                "utils.player_entity_session.FACE_DIR", os.path.join(temp_dir, "faces")
            ):
                logger = Mock()
                result = prepare_player_entity_session(video_path, "highlight-reel-index", logger)

        self.assertEqual(result["session"]["video"]["index_id"], "index_1")
        self.assertEqual(len(result["session"]["face_candidates"]), 1)
        self.assertEqual(result["session"]["jobs"]["extracting_faces"]["status"], "ready")

    @patch("utils.player_entity_workflow.detect_face_candidates")
    @patch("utils.player_entity_workflow._prepare_video_ids")
    def test_prepare_player_entity_session_preserves_face_results_when_audio_confirmation_is_required(
        self,
        mock_prepare_video_ids,
        mock_detect_faces,
    ):
        mock_prepare_video_ids.return_value = {
            "index_id": None,
            "video_id": None,
            "asset_id": None,
            "indexed_asset_id": None,
            "compressed_result": MediaProcessResult(
                output_path=None,
                audio_status="failed",
                ffmpeg_error_summary="Corrupt audio stream detected while decoding AAC.",
                requires_audio_confirmation=True,
            ),
        }
        mock_detect_faces.return_value = [
            {
                "group_id": "group_0",
                "thumbnail_paths": ["a.jpg"],
                "image_paths": ["a.jpg"],
                "images": [{"path": "a.jpg", "width": 128, "height": 128, "score": 0.9}],
                "sample_count": 3,
                "quality_score": 0.9,
                "selected": False,
            }
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            video_path = os.path.join(temp_dir, "match.mp4")
            with open(video_path, "wb") as handle:
                handle.write(b"video-data")

            with patch("utils.player_entity_session.SESSION_DIR", temp_dir), patch(
                "utils.player_entity_session.FACE_DIR", os.path.join(temp_dir, "faces")
            ):
                logger = Mock()
                result = prepare_player_entity_session(video_path, "highlight-reel-index", logger)

        self.assertTrue(result["compression_result"].requires_audio_confirmation)
        self.assertEqual(len(result["session"]["face_candidates"]), 1)

    @patch("utils.player_entity_workflow.detect_face_candidates")
    @patch("utils.player_entity_workflow._prepare_video_ids")
    def test_prepare_player_entity_session_reuses_existing_index_and_face_candidates(
        self,
        mock_prepare_video_ids,
        mock_detect_faces,
    ):
        with tempfile.TemporaryDirectory() as temp_dir:
            video_path = os.path.join(temp_dir, "match.mp4")
            with open(video_path, "wb") as handle:
                handle.write(b"video-data")

            with patch("utils.player_entity_session.SESSION_DIR", temp_dir), patch(
                "utils.player_entity_session.FACE_DIR", os.path.join(temp_dir, "faces")
            ):
                session = load_player_entity_session(video_path)
                session["video"]["index_id"] = "index_1"
                session["video"]["video_id"] = "video_1"
                session["face_candidates"] = [
                    {
                        "group_id": "group_0",
                        "thumbnail_paths": ["a.jpg"],
                        "image_paths": ["a.jpg"],
                        "images": [{"path": "a.jpg", "width": 128, "height": 128, "score": 0.9}],
                        "sample_count": 3,
                        "quality_score": 0.9,
                        "selected": False,
                    }
                ]
                save_player_entity_session(session)

                logger = Mock()
                result = prepare_player_entity_session(video_path, "highlight-reel-index", logger)

        self.assertEqual(result["session"]["video"]["index_id"], "index_1")
        self.assertEqual(len(result["session"]["face_candidates"]), 1)
        mock_prepare_video_ids.assert_not_called()
        mock_detect_faces.assert_not_called()

    @patch("utils.player_entity_workflow.wait_for_entity_ready")
    @patch("utils.player_entity_workflow.create_entity")
    @patch("utils.player_entity_workflow.wait_for_asset_ready")
    @patch("utils.player_entity_workflow.create_asset")
    @patch("utils.player_entity_workflow.delete_asset")
    @patch("utils.player_entity_workflow.delete_entity")
    @patch("utils.player_entity_workflow.find_entity_for_session")
    @patch("utils.player_entity_workflow.prune_app_managed_entities")
    @patch("utils.player_entity_workflow.ensure_entity_collection")
    def test_create_or_replace_player_entity_replaces_same_session_entity(
        self,
        mock_ensure_collection,
        mock_prune,
        mock_find_entity,
        mock_delete_entity,
        mock_delete_asset,
        mock_create_asset,
        mock_wait_for_asset_ready,
        mock_create_entity,
        mock_wait_for_entity_ready,
    ):
        mock_ensure_collection.return_value = {"_id": "collection_1", "name": "ai-highlight-player-entities"}
        mock_prune.return_value = []
        mock_find_entity.return_value = {"_id": "entity_old", "asset_ids": ["old_asset"]}
        mock_create_asset.return_value = {"_id": "asset_new"}
        mock_create_entity.return_value = {"_id": "entity_new"}
        mock_wait_for_entity_ready.return_value = {"status": "ready"}

        with tempfile.TemporaryDirectory() as temp_dir:
            video_path = os.path.join(temp_dir, "match.mp4")
            with open(video_path, "wb") as handle:
                handle.write(b"video-data")

            with patch("utils.player_entity_session.SESSION_DIR", temp_dir), patch(
                "utils.player_entity_session.FACE_DIR", os.path.join(temp_dir, "faces")
            ):
                session = load_player_entity_session(video_path)
                session["selected_person_group_id"] = "group_0"
                session["reference_images"] = [
                    {
                        "group_id": "group_0",
                        "path": os.path.join(temp_dir, "ref.jpg"),
                        "width": 128,
                        "height": 128,
                        "selected_by_user": True,
                        "upload_status": "pending",
                        "remote_asset_id": None,
                    }
                ]
                with open(session["reference_images"][0]["path"], "wb") as handle:
                    handle.write(b"image")
                session["person_entities"] = [{"session_id": session["session_id"], "asset_ids": ["old_asset"]}]
                save_player_entity_session(session)

                logger = Mock()
                updated = create_or_replace_player_entity(video_path, "Mbappe", logger)

        self.assertEqual(updated["person_entities"][-1]["entity_id"], "entity_new")
        mock_delete_entity.assert_called_once_with("collection_1", "entity_old")
        mock_delete_asset.assert_called_with("old_asset")

    @patch("utils.player_entity_workflow.search_entity_highlights_multiple")
    def test_generate_player_highlights_converts_matches_into_entity_tags(self, mock_search):
        mock_search.return_value = [
            {
                "start": 10,
                "end": 20,
                "query": "<@entity_1> scores a goal",
                "score": 0.9,
                "video_id": "video_1",
            }
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            video_path = os.path.join(temp_dir, "match.mp4")
            tag_file = os.path.join(temp_dir, "tags.json")
            with open(video_path, "wb") as handle:
                handle.write(b"video-data")

            with patch("utils.player_entity_session.SESSION_DIR", temp_dir), patch(
                "utils.player_entity_session.FACE_DIR", os.path.join(temp_dir, "faces")
            ):
                session = load_player_entity_session(video_path)
                session["video"]["index_id"] = "index_1"
                session["video"]["video_id"] = "video_1"
                session["person_entities"] = [
                    {
                        "entity_id": "entity_1",
                        "entity_name": "Mbappe",
                        "session_id": session["session_id"],
                    }
                ]
                save_player_entity_session(session)

                result = generate_player_highlights(
                    video_path=video_path,
                    tag_file=tag_file,
                    prompts=["scores a goal"],
                    buffer_seconds=2,
                )

        self.assertEqual(result["ai_tags"][0]["entity_name"], "Mbappe")
        self.assertEqual(result["ai_tags"][0]["search_origin"], "entity")

    @patch("utils.player_entity_workflow.search_entity_highlights_multiple")
    def test_generate_player_highlights_uses_default_entity_prompts_when_none_are_provided(self, mock_search):
        mock_search.return_value = []

        with tempfile.TemporaryDirectory() as temp_dir:
            video_path = os.path.join(temp_dir, "match.mp4")
            tag_file = os.path.join(temp_dir, "tags.json")
            with open(video_path, "wb") as handle:
                handle.write(b"video-data")

            with patch("utils.player_entity_session.SESSION_DIR", temp_dir), patch(
                "utils.player_entity_session.FACE_DIR", os.path.join(temp_dir, "faces")
            ):
                session = load_player_entity_session(video_path)
                session["video"]["index_id"] = "index_1"
                session["video"]["video_id"] = "video_1"
                session["person_entities"] = [
                    {
                        "entity_id": "entity_1",
                        "entity_name": "Mbappe",
                        "session_id": session["session_id"],
                    }
                ]
                save_player_entity_session(session)

                result = generate_player_highlights(
                    video_path=video_path,
                    tag_file=tag_file,
                    prompts=None,
                    buffer_seconds=2,
                )

        self.assertEqual(mock_search.call_args.kwargs["prompts"], DEFAULT_ENTITY_EVENT_PROMPTS)
        self.assertEqual(
            result["queries"],
            ["<@entity_1> goal", "<@entity_1> audience excited"],
        )
