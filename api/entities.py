import json
import time
from datetime import datetime

import requests

from .config import BASE_URL, HEADERS

ENTITY_POLL_INTERVAL_SECONDS = 3
APP_ENTITY_COLLECTION_NAME = "ai-highlight-player-entities"
APP_MANAGED_METADATA_KEY = "managed_by"
APP_MANAGED_METADATA_VALUE = "ai-highlight-reel"
FREE_PLAN_ENTITY_LIMIT = 15
MAX_PAGE_LIMIT = 50


def _extract_identifier(payload):
    return payload.get("_id") or payload.get("id")


def _parse_created_at(record):
    raw_value = record.get("created_at") or record.get("updated_at") or ""
    if not raw_value:
        return datetime.min
    try:
        return datetime.fromisoformat(raw_value.replace("Z", "+00:00"))
    except ValueError:
        return datetime.min


def _normalized_page_limit(page_limit):
    try:
        value = int(page_limit)
    except (TypeError, ValueError):
        value = MAX_PAGE_LIMIT
    return max(1, min(value, MAX_PAGE_LIMIT))


def list_entity_collections(page_limit=50):
    url = f"{BASE_URL}/entity-collections"
    response = requests.get(
        url,
        headers=HEADERS,
        params={"page": 1, "page_limit": _normalized_page_limit(page_limit)},
    )
    if response.status_code != 200:
        raise RuntimeError(f"Error listing entity collections: {response.text}")
    return response.json().get("data", [])


def create_entity_collection(name):
    url = f"{BASE_URL}/entity-collections"
    response = requests.post(url, headers=HEADERS, json={"name": name})
    if response.status_code != 201:
        raise RuntimeError(f"Error creating entity collection: {response.text}")
    return response.json()


def ensure_entity_collection(name=APP_ENTITY_COLLECTION_NAME):
    for collection in list_entity_collections():
        if collection.get("name") == name:
            return collection
    return create_entity_collection(name)


def list_entities(collection_id, page_limit=MAX_PAGE_LIMIT):
    url = f"{BASE_URL}/entity-collections/{collection_id}/entities"
    response = requests.get(
        url,
        headers=HEADERS,
        params={"page": 1, "page_limit": _normalized_page_limit(page_limit)},
    )
    if response.status_code != 200:
        raise RuntimeError(f"Error listing entities: {response.text}")
    return response.json().get("data", [])


def create_entity(collection_id, name, asset_ids, metadata=None):
    url = f"{BASE_URL}/entity-collections/{collection_id}/entities"
    payload = {
        "name": name,
        "asset_ids": asset_ids,
        "metadata": metadata or {},
    }
    response = requests.post(url, headers=HEADERS, json=payload)
    if response.status_code != 201:
        raise RuntimeError(f"Error creating entity: {response.text}")
    return response.json()


def retrieve_entity(collection_id, entity_id):
    url = f"{BASE_URL}/entity-collections/{collection_id}/entities/{entity_id}"
    response = requests.get(url, headers=HEADERS)
    if response.status_code != 200:
        raise RuntimeError(f"Error retrieving entity: {response.text}")
    return response.json()


def wait_for_entity_ready(collection_id, entity_id, poll_interval=ENTITY_POLL_INTERVAL_SECONDS):
    while True:
        entity = retrieve_entity(collection_id, entity_id)
        status = entity.get("status")
        print(f"Entity status: {status}")

        if status == "ready":
            return entity
        if status == "failed":
            raise RuntimeError(f"Entity creation failed: {json.dumps(entity)}")

        time.sleep(poll_interval)


def delete_entity(collection_id, entity_id):
    url = f"{BASE_URL}/entity-collections/{collection_id}/entities/{entity_id}"
    response = requests.delete(url, headers=HEADERS)
    if response.status_code not in {200, 202, 204, 404}:
        raise RuntimeError(f"Error deleting entity: {response.text}")
    return response.status_code != 404


def is_app_managed_entity(entity):
    metadata = entity.get("metadata") or {}
    return metadata.get(APP_MANAGED_METADATA_KEY) == APP_MANAGED_METADATA_VALUE


def find_entity_for_session(collection_id, session_id):
    for entity in list_entities(collection_id):
        metadata = entity.get("metadata") or {}
        if metadata.get("session_id") == session_id and is_app_managed_entity(entity):
            return entity
    return None


def prune_app_managed_entities(collection_id, keep_session_id=None, max_entities=FREE_PLAN_ENTITY_LIMIT):
    entities = [entity for entity in list_entities(collection_id) if is_app_managed_entity(entity)]
    if len(entities) < max_entities:
        return []

    deletable = []
    for entity in sorted(entities, key=_parse_created_at):
        metadata = entity.get("metadata") or {}
        if keep_session_id and metadata.get("session_id") == keep_session_id:
            continue
        deletable.append(entity)
        if len(entities) - len(deletable) < max_entities:
            break

    removed_entities = []
    for entity in deletable:
        delete_entity(collection_id, _extract_identifier(entity))
        removed_entities.append(entity)
    return removed_entities
