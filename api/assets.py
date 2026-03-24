import os
import time
import json

import requests

from .config import BASE_URL, HEADERS

ASSET_POLL_INTERVAL_SECONDS = 3


def _extract_identifier(payload):
    return payload.get("_id") or payload.get("id")


def create_asset(file_path, mime_type="application/octet-stream", metadata=None):
    """
    Upload a local file as a TwelveLabs asset.
    """
    url = f"{BASE_URL}/assets"
    file_name = os.path.basename(file_path)
    with open(file_path, "rb") as handle:
        # Direct uploads on the current Twelve Labs v1.3 contract require method=direct.
        files = {
            "method": (None, "direct"),
            "filename": (None, file_name),
            "file": (file_name, handle, mime_type),
        }
        if metadata:
            files["metadata"] = (None, json.dumps(metadata))
        response = requests.post(url, headers=HEADERS, files=files)

    if response.status_code != 201:
        raise RuntimeError(f"Error uploading asset: {response.text}")

    return response.json()


def retrieve_asset(asset_id):
    url = f"{BASE_URL}/assets/{asset_id}"
    response = requests.get(url, headers=HEADERS)
    if response.status_code != 200:
        raise RuntimeError(f"Error retrieving asset: {response.text}")
    return response.json()


def wait_for_asset_ready(asset_id, poll_interval=ASSET_POLL_INTERVAL_SECONDS):
    while True:
        asset = retrieve_asset(asset_id)
        status = asset.get("status")
        print(f"Asset status: {status}")

        if status == "ready":
            return asset
        if status == "failed":
            raise RuntimeError(f"Asset processing failed: {asset}")

        time.sleep(poll_interval)


def delete_asset(asset_id):
    url = f"{BASE_URL}/assets/{asset_id}"
    response = requests.delete(url, headers=HEADERS)
    if response.status_code not in {200, 202, 204, 404}:
        raise RuntimeError(f"Error deleting asset: {response.text}")
    return response.status_code != 404
