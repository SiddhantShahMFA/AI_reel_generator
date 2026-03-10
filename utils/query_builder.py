from utils.tagging import normalize_jersey_numbers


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
