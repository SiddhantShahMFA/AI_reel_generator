import os
import tempfile
import unittest

from utils.player_entity_session import (
    default_player_entity_session_file,
    load_player_entity_session,
    save_player_entity_session,
    set_face_candidates,
    set_selected_person_group,
)


class PlayerEntitySessionTests(unittest.TestCase):
    def test_load_and_save_player_entity_session_uses_existing_schema(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            video_path = os.path.join(temp_dir, "match.mp4")
            with open(video_path, "wb") as handle:
                handle.write(b"video-data")

            session = load_player_entity_session(video_path, session_dir=temp_dir)
            self.assertEqual(session["video"]["video_path"], video_path)
            self.assertEqual(session["jobs"]["indexing"]["status"], "pending")

            session = set_face_candidates(
                session,
                [
                    {
                        "group_id": "group_0",
                        "thumbnail_paths": ["a.jpg"],
                        "image_paths": ["a.jpg"],
                        "images": [{"path": "a.jpg", "width": 128, "height": 128, "score": 0.9}],
                        "sample_count": 3,
                        "quality_score": 0.9,
                        "selected": False,
                    }
                ],
            )
            session = set_selected_person_group(session, "group_0")
            session_file = default_player_entity_session_file(video_path, session_dir=temp_dir)
            saved = save_player_entity_session(session, session_file=session_file)

            reloaded = load_player_entity_session(video_path, session_dir=temp_dir)
            self.assertEqual(saved["selected_person_group_id"], "group_0")
            self.assertEqual(reloaded["selected_person_group_id"], "group_0")
            self.assertEqual(reloaded["face_candidates"][0]["group_id"], "group_0")
