import os
import tempfile
import unittest

from utils.query_builder import build_search_queries
from utils.tagging import (
    AI_SOURCE,
    MANUAL_JERSEY_SOURCE,
    MANUAL_TOUCH_SOURCE,
    create_tag,
    create_ai_tags_from_highlights,
    load_tag_payload,
    select_export_tags,
    upsert_tags,
)


class SearchQueryTests(unittest.TestCase):
    def test_build_search_queries_expands_player_and_jersey_inputs(self):
        queries = build_search_queries(
            ["goal scored"],
            player="",
            jersey_numbers=["7"],
        )

        self.assertIn("goal scored", queries)
        self.assertIn("Mbappe goal scored", queries)
        self.assertIn("player wearing jersey 7 goal scored", queries)
        self.assertIn("jersey 7 highlight", queries)


class TagSelectionTests(unittest.TestCase):
    def test_ai_tags_are_created_from_highlights(self):
        highlights = [
            {
                "start": 10,
                "end": 20,
                "query": "goal scored",
                "score": 0.9,
                "video_id": "video_123",
            }
        ]

        tags = create_ai_tags_from_highlights(highlights, buffer_seconds=5)

        self.assertEqual(len(tags), 1)
        self.assertEqual(tags[0]["source"], AI_SOURCE)
        self.assertEqual(tags[0]["start_sec"], 5.0)
        self.assertEqual(tags[0]["end_sec"], 25.0)

    def test_manual_tags_override_overlapping_ai_tags(self):
        ai_tag = create_tag(10, 20, AI_SOURCE, label="AI")
        manual_tag = create_tag(12, 18, MANUAL_TOUCH_SOURCE, label="Manual")

        selected_tags = select_export_tags([ai_tag, manual_tag])

        self.assertEqual([tag["id"] for tag in selected_tags], [manual_tag["id"]])

    def test_filter_jersey_only_returns_matching_tags(self):
        ai_tag = create_tag(10, 20, AI_SOURCE, label="AI", jersey_numbers=["9"])
        manual_tag = create_tag(30, 40, MANUAL_JERSEY_SOURCE, label="Manual", jersey_numbers=["10"])

        selected_tags = select_export_tags([ai_tag, manual_tag], filter_jersey=["10"])

        self.assertEqual(len(selected_tags), 1)
        self.assertEqual(selected_tags[0]["jersey_numbers"], ["10"])

    def test_upsert_preserves_manual_conversion(self):
        payload = {
            "video_path": "match.mp4",
            "created_at": "2026-03-10T00:00:00+00:00",
            "updated_at": "2026-03-10T00:00:00+00:00",
            "tags": [],
        }
        ai_tag = create_tag(10, 20, AI_SOURCE, label="AI")
        payload = upsert_tags(payload, [ai_tag])

        converted = dict(payload["tags"][0])
        converted["source"] = MANUAL_JERSEY_SOURCE
        converted["jersey_numbers"] = ["10"]
        payload["tags"] = [converted]

        refreshed = create_tag(10, 20, AI_SOURCE, label="AI")
        payload = upsert_tags(payload, [refreshed])

        self.assertEqual(payload["tags"][0]["source"], MANUAL_JERSEY_SOURCE)
        self.assertEqual(payload["tags"][0]["jersey_numbers"], ["10"])


class TagPayloadLoadingTests(unittest.TestCase):
    def test_load_tag_payload_returns_default_payload_for_empty_file(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            tag_file = os.path.join(temp_dir, "empty.tags.json")
            with open(tag_file, "w", encoding="utf-8"):
                pass

            payload = load_tag_payload(tag_file, video_path="match.mp4")

        self.assertEqual(payload["video_path"], "match.mp4")
        self.assertEqual(payload["tags"], [])
        self.assertIn("created_at", payload)
        self.assertIn("updated_at", payload)


if __name__ == "__main__":
    unittest.main()
