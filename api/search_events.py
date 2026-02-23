import requests
from .config import BASE_URL, HEADERS

def search_highlights(index_id, query):
    """
    Searches for highlights based on a query within the index.
    """
    url = f"{BASE_URL}/search"
    
    # Prepare multipart/form-data
    # Using files parameter with tuples (None, value) allows sending form fields as multipart
    files = [
        ("index_id", (None, index_id)),
        ("query_text", (None, query)),
        ("search_options", (None, "visual")),
        ("search_options", (None, "audio")),
        ("search_options", (None, "transcription"))
    ]
    
    # Send as multipart/form-data
    response = requests.post(url, headers=HEADERS, files=files)
    
    if response.status_code == 200:
        return response.json().get("data", [])
    else:
        print(f"Error searching for query '{query}': {response.text}")
        return []

def search_highlights_multiple(index_id, queries):
    """
    Searches for multiple queries and aggregates results.
    """
    all_highlights = []
    for query in queries:
        print(f"Searching for: {query}")
        highlights = search_highlights(index_id, query)
        for h in highlights:
            h["query"] = query  # Tag with the query that found it
        all_highlights.extend(highlights)
        
    return all_highlights
