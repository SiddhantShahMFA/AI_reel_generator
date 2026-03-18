import unittest
from unittest.mock import Mock, patch

from api.search_events import search_entity_highlights_multiple


class SearchEventsTests(unittest.TestCase):
    @patch("api.search_events.requests.post")
    def test_search_entity_highlights_formats_entity_queries_and_video_filter(self, mock_post):
        response = Mock()
        response.status_code = 200
        response.json.return_value = {"data": [{"video_id": "video_1"}]}
        mock_post.return_value = response

        results = search_entity_highlights_multiple(
            index_id="index_1",
            entity_id="entity_1",
            prompts=["scores a goal"],
            video_ids=["video_1"],
        )

        self.assertEqual(len(results), 1)
        files = mock_post.call_args.kwargs["files"]
        self.assertIn(("query_text", (None, "<@entity_1> scores a goal")), files)
        self.assertIn(("filter", (None, '{"id": ["video_1"]}')), files)
