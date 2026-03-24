import json
import time

import requests

from .config import BASE_URL, HEADERS

INDEX_POLL_INTERVAL_SECONDS = 5


def _extract_identifier(payload):
    return payload.get("_id") or payload.get("id")


def _model_options():
    return ["visual", "audio"]


def list_indexes(page_limit=50):
    url = f"{BASE_URL}/indexes"
    response = requests.get(
        url,
        headers=HEADERS,
        params={"page": 1, "page_limit": page_limit},
    )
    if response.status_code != 200:
        raise RuntimeError(f"Error listing indexes: {response.text}")
    return response.json().get("data", [])


def create_index(index_name="highlight-reel-index"):
    """
    Create a Marengo 3.0 index or reuse an existing index with the same name.
    Under the current Twelve Labs Marengo 3.0 contract, model_options only
    accept visual and audio. Transcription is configured at search time.
    """
    url = f"{BASE_URL}/indexes"
    payload = {
        "index_name": index_name,
        "models": [
            {
                "model_name": "marengo3.0",
                "model_options": _model_options(),
            }
        ],
    }
    response = requests.post(url, headers=HEADERS, json=payload)

    if response.status_code == 201:
        return _extract_identifier(response.json())

    if response.status_code not in {400, 409}:
        raise RuntimeError(f"Error creating index: {response.text}")

    for index in list_indexes():
        if index.get("index_name") == index_name or index.get("name") == index_name:
            return _extract_identifier(index)

    raise RuntimeError(f"Unable to create or reuse index '{index_name}': {response.text}")


def create_indexed_asset(index_id, asset_id):
    """
    Start indexing an uploaded asset.
    """
    url = f"{BASE_URL}/indexes/{index_id}/indexed-assets"
    payload = {"asset_id": asset_id}
    response = requests.post(url, headers=HEADERS, json=payload)
    if response.status_code not in {200, 201, 202}:
        raise RuntimeError(f"Error indexing asset: {response.text}")
    return _extract_identifier(response.json())


def retrieve_indexed_asset(index_id, indexed_asset_id):
    url = f"{BASE_URL}/indexes/{index_id}/indexed-assets/{indexed_asset_id}"
    response = requests.get(url, headers=HEADERS)
    if response.status_code != 200:
        raise RuntimeError(f"Error retrieving indexed asset: {response.text}")
    return response.json()


def wait_for_indexed_asset(index_id, indexed_asset_id, poll_interval=INDEX_POLL_INTERVAL_SECONDS):
    """
    Poll the indexed asset until it becomes searchable.
    """
    while True:
        indexed_asset = retrieve_indexed_asset(index_id, indexed_asset_id)
        status = indexed_asset.get("status")
        print(f"Indexed asset status: {status}")

        if status == "ready":
            return indexed_asset
        if status == "failed":
            error_text = indexed_asset.get("error") or json.dumps(indexed_asset)
            raise RuntimeError(f"Indexed asset failed: {error_text}")

        time.sleep(poll_interval)
