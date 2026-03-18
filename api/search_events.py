import requests
import json

from .config import BASE_URL, HEADERS

def search_highlights(
    index_id,
    query,
    search_options=None,
    transcription_options=None,
    threshold="low",
    page_limit=12,
    video_ids=None,
):
    """
    Searches for highlights based on a query within the index.

    Args:
        index_id: The Twelve Labs index ID to search.
        query: The natural-language query text.
        search_options: List of search modalities, e.g. ["transcription"].
        transcription_options: List of transcription sub-options, e.g. ["semantic", "lexical"].
        threshold: Confidence threshold – "low", "medium", or "high".
        page_limit: Maximum number of results to return.
    """
    if search_options is None:
        search_options = ["transcription"]
    if transcription_options is None:
        transcription_options = ["semantic", "lexical"]

    url = f"{BASE_URL}/search"

    # Build multipart/form-data fields
    files = [
        ("index_id", (None, index_id)),
        ("query_text", (None, query)),
    ]
    for opt in search_options:
        files.append(("search_options", (None, opt)))
    for topt in transcription_options:
        files.append(("transcription_options", (None, topt)))
    files.append(("threshold", (None, threshold)))
    files.append(("page_limit", (None, str(page_limit))))
    if video_ids:
        files.append(("filter", (None, json.dumps({"id": list(video_ids)}))))

    response = requests.post(url, headers=HEADERS, files=files)

    if response.status_code == 200:
        return response.json().get("data", [])
    else:
        print(f"Error searching for query '{query}': {response.text}")
        return []

def search_highlights_multiple(
    index_id,
    queries,
    search_options=None,
    transcription_options=None,
    threshold="low",
    page_limit=12,
    video_ids=None,
):
    """
    Searches for multiple queries and aggregates results.

    Passes search_options, transcription_options, threshold, and page_limit
    to each individual search call.
    """
    all_highlights = []
    for query in queries:
        print(f"Searching for: {query}")
        highlights = search_highlights(
            index_id,
            query,
            search_options=search_options,
            transcription_options=transcription_options,
            threshold=threshold,
            page_limit=page_limit,
            video_ids=video_ids,
        )
        for h in highlights:
            h["query"] = query  # Tag with the query that found it
        all_highlights.extend(highlights)

    return all_highlights


def search_entity_highlights_multiple(
    index_id,
    entity_id,
    prompts,
    search_options=None,
    transcription_options=None,
    threshold="low",
    page_limit=12,
    video_ids=None,
):
    queries = [f"<@{entity_id}> {prompt}".strip() for prompt in prompts if str(prompt).strip()]
    return search_highlights_multiple(
        index_id=index_id,
        queries=queries,
        search_options=search_options,
        transcription_options=transcription_options,
        threshold=threshold,
        page_limit=page_limit,
        video_ids=video_ids,
    )
