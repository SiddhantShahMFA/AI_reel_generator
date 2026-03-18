import unittest

from utils.query_builder import build_entity_search_queries, build_search_queries
from utils.tagging import (
    AI_SOURCE,
    MANUAL_JERSEY_SOURCE,
    MANUAL_TOUCH_SOURCE,
    create_tag,
    create_ai_tags_from_highlights,
    select_export_tags,
    upsert_tags,
)


class SearchQueryTests(unittest.TestCase):
    def test_build_search_queries_expands_player_and_jersey_inputs(self):
        queries = build_search_queries(
            ["goal scored"],
            player="Mbappe",
            jersey_numbers=["7"],
        )

        self.assertIn("goal scored", queries)
        self.assertIn("Mbappe goal scored", queries)
        self.assertIn("player wearing jersey 7 goal scored", queries)
        self.assertIn("jersey 7 highlight", queries)

    def test_build_entity_search_queries_formats_entity_prompts(self):
        queries = build_entity_search_queries("entity_123", ["scores a goal", "scores a goal", "makes an assist"])

        self.assertEqual(
            queries,
            ["<@entity_123> scores a goal", "<@entity_123> makes an assist"],
        )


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

    def test_ai_tags_preserve_entity_metadata(self):
        highlights = [
            {
                "start": 12,
                "end": 18,
                "query": "Mbappe scores a goal",
                "score": 0.8,
                "video_id": "video_123",
                "search_origin": "entity",
                "entity_id": "entity_123",
                "entity_name": "Mbappe",
            }
        ]

        tags = create_ai_tags_from_highlights(highlights, buffer_seconds=2)

        self.assertEqual(tags[0]["search_origin"], "entity")
        self.assertEqual(tags[0]["entity_id"], "entity_123")
        self.assertEqual(tags[0]["entity_name"], "Mbappe")


if __name__ == "__main__":
    unittest.main()
