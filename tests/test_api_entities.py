import unittest
from unittest.mock import Mock, patch

from api.entities import (
    APP_MANAGED_METADATA_KEY,
    APP_MANAGED_METADATA_VALUE,
    ensure_entity_collection,
    list_entities,
    prune_app_managed_entities,
)


class EntityApiTests(unittest.TestCase):
    @patch("api.entities.requests.get")
    def test_list_entities_clamps_page_limit_to_documented_max(self, mock_get):
        response = Mock()
        response.status_code = 200
        response.json.return_value = {"data": []}
        mock_get.return_value = response

        list_entities("collection_1", page_limit=100)

        self.assertEqual(mock_get.call_args.kwargs["params"]["page_limit"], 50)

    @patch("api.entities.list_entity_collections")
    @patch("api.entities.create_entity_collection")
    def test_ensure_entity_collection_reuses_existing_collection(self, mock_create, mock_list):
        mock_list.return_value = [{"_id": "collection_1", "name": "ai-highlight-player-entities"}]

        collection = ensure_entity_collection("ai-highlight-player-entities")

        self.assertEqual(collection["_id"], "collection_1")
        mock_create.assert_not_called()

    @patch("api.entities.delete_entity")
    @patch("api.entities.list_entities")
    def test_prune_app_managed_entities_deletes_oldest_non_current_entity(self, mock_list_entities, mock_delete_entity):
        mock_list_entities.return_value = [
            {
                "_id": "entity_old",
                "created_at": "2026-03-10T00:00:00+00:00",
                "metadata": {
                    APP_MANAGED_METADATA_KEY: APP_MANAGED_METADATA_VALUE,
                    "session_id": "session_old",
                },
            },
            {
                "_id": "entity_keep",
                "created_at": "2026-03-11T00:00:00+00:00",
                "metadata": {
                    APP_MANAGED_METADATA_KEY: APP_MANAGED_METADATA_VALUE,
                    "session_id": "session_keep",
                },
            },
        ]

        removed = prune_app_managed_entities("collection_1", keep_session_id="session_keep", max_entities=2)

        self.assertEqual([entity["_id"] for entity in removed], ["entity_old"])
        mock_delete_entity.assert_called_once_with("collection_1", "entity_old")
