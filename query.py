
# from twelvelabs import TwelveLabs

# client = TwelveLabs(api_key="tlk_0J1WJK431ZMJ9525RRKYV35QEBE2")

# response = client.search.query(
#     index_id="69aa613dcb8e2d4b8883cf01",
#     search_options=[
#         "visual",
#         "audio",
#         "transcription"
#     ],
#     transcription_options=[
#         "semantic",
#         "lexical"
#     ],
#     query_text="All goals scored by both teams",
#     threshold="high",
#     page_limit=15
# )
# print(response)

import json
import os
from dotenv import load_dotenv
from twelvelabs import TwelveLabs

load_dotenv()

api_key = os.getenv("TWELVELABS_API_KEY")
if not api_key:
    raise EnvironmentError("TWELVELABS_API_KEY is not set. Please add it to your .env file.")

client = TwelveLabs(api_key=api_key)


pager = client.search.query(
    index_id="69aa613dcb8e2d4b8883cf01",
    search_options=[
        "transcription"
    ],
    transcription_options=[
        "semantic",
        "lexical"
    ],
    query_text="",
    threshold="low",
    page_limit=12,
)

def to_dict(x):
    if hasattr(x, "model_dump"):   # pydantic v2
        return x.model_dump()
    if hasattr(x, "dict"):         # pydantic v1
        return x.dict()
    if hasattr(x, "__dict__"):
        return x.__dict__
    return str(x)

data = [to_dict(item) for item in getattr(pager, "items", list(pager))]

print(json.dumps({"data": data}, indent=2))

