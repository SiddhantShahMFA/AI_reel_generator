from utils.tagging import normalize_jersey_numbers

DEFAULT_ENTITY_EVENT_PROMPTS = [
    "scores a goal",
    "takes a shot on target",
    "makes an assist",
    "celebrates after a play",
]


def build_search_queries(queries, player=None, jersey_numbers=None):
    expanded_queries = []
    normalized_jerseys = normalize_jersey_numbers(jersey_numbers)

    def add_query(query_text):
        cleaned = str(query_text).strip()
        if cleaned and cleaned not in expanded_queries:
            expanded_queries.append(cleaned)

    for query in queries or []:
        add_query(query)

        if player:
            add_query(f"{player} {query}")
            add_query(f"{player} involved in {query}")

        for jersey_number in normalized_jerseys:
            add_query(f"player wearing jersey {jersey_number} {query}")
            add_query(f"number {jersey_number} {query}")

    if player:
        add_query(f"{player} highlight")
        add_query(f"{player} best moments")

    for jersey_number in normalized_jerseys:
        add_query(f"jersey {jersey_number} highlight")
        add_query(f"number {jersey_number} involved in attack")

    return expanded_queries


def build_entity_search_queries(entity_id, prompts=None):
    query_entity_id = str(entity_id or "").strip()
    if not query_entity_id:
        return []

    cleaned_prompts = []
    for prompt in prompts or DEFAULT_ENTITY_EVENT_PROMPTS:
        cleaned = str(prompt).strip()
        if cleaned and cleaned not in cleaned_prompts:
            cleaned_prompts.append(cleaned)

    return [f"<@{query_entity_id}> {prompt}" for prompt in cleaned_prompts]
