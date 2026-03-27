# AI Highlight Reel Generator

## 1. Project Overview

### Project Name

- AI Highlight Reel Generator

### Purpose and Business Context

- This project turns a longer sports match video into a short, vertical highlight reel.
- It is designed for workflows where AI can suggest moments, but a human still wants review and control before export.
- The current implementation is focused on football/soccer-style highlights and player-centric clips.
- The product combines three ideas:
  - AI-assisted highlight retrieval through Twelve Labs.
  - Local face clustering to support player-specific search.
  - Human curation through manual tagging, jersey assignment, and accept/reject review.

### Key Features and Functionality

- CLI workflow for indexing, AI search, tag generation, and reel export.
- Streamlit UI for upload, tag review, manual highlight marking, and export.
- Text-based AI highlight search from natural-language prompts.
- Query expansion using player names and jersey numbers.
- Player entity workflow:
  - local face clustering from the uploaded video,
  - user selection of a face cluster,
  - creation of a Twelve Labs entity,
  - entity-aware highlight search.
- Local sidecar JSON persistence for tags.
- Manual highlight creation by timestamp.
- Manual jersey-number assignment to AI or manual tags.
- Export filters for:
  - all accepted tags,
  - manual-only tags,
  - selected tag IDs,
  - selected jersey numbers.
- Repair-first media processing with optional "continue without audio" fallback during export when AAC audio is corrupt.

## 2. Architecture & Tech Stack

### High-Level Architecture

```text
Input video
  -> CLI (main.py) or Streamlit UI (frontend/app.py)
    -> Shared workflow layer (utils/highlight_workflow.py)
      -> Twelve Labs API adapters (api/)
        -> video indexing
        -> semantic search
        -> entity collection/entity management
      -> Local CV layer (utils/face_clustering.py)
        -> frame sampling
        -> face detection + embeddings
        -> DBSCAN clustering
      -> Local tag/session persistence
        -> data/tags/*.tags.json
        -> data/player_entity_sessions/*.player_entity.json
        -> data/player_entity_faces/<video_name>/
      -> Local media pipeline (video_processing/)
        -> clip extraction
        -> clip merge
        -> vertical formatting
        -> optional silent fallback
      -> Final MP4 reel
```

### Technologies, Frameworks, and Libraries Used

| Area | Technology | Notes |
|---|---|---|
| Language | Python | Main implementation language |
| UI | Streamlit | Used in [frontend/app.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/frontend/app.py) |
| External AI/video API | Twelve Labs API v1.3 | Configured in [api/config.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/api/config.py) |
| HTTP client | `requests` | Used by all `api/` adapters |
| Env loading | `python-dotenv` | Loads `.env` automatically |
| Media probing and FFmpeg orchestration | `ffmpeg-python` | Used for clip extraction/compression and metadata probing |
| Video editing | MoviePy | Used for clip concatenation and vertical formatting |
| Computer vision | OpenCV | Frame sampling, blur checks, crop writes |
| Face embeddings | InsightFace | `FaceAnalysis` model for player clustering |
| Runtime backend | `onnxruntime` | Used by InsightFace |
| Clustering | scikit-learn | DBSCAN over face embeddings |
| Numerical ops | NumPy | Used in face clustering |
| Testing | `unittest` | Standard-library test suite |

### Folder Structure Explanation

| Path | Purpose |
|---|---|
| [api/](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/api) | Thin wrappers around Twelve Labs assets, indexes, search, and entity APIs |
| [frontend/](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/frontend) | Streamlit application |
| [utils/](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/utils) | Shared orchestration, tagging, sessions, helpers, and local CV |
| [video_processing/](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/video_processing) | Clip extraction, merge, formatting, and optional compression helpers |
| [tests/](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/tests) | Unit tests with mocked API and media dependencies |
| [docs/](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/docs) | Project documentation and release notes |
| `data/raw/` | Uploaded/source videos |
| `data/clips/` | Temporary extracted clips during export |
| `data/processed/` | Intermediate merged output |
| `data/tags/` | Tag sidecar JSON files |
| `data/player_entity_sessions/` | Per-video player-search session JSON files |
| `data/player_entity_faces/` | Saved face cluster images |

### Legacy or Reference Files

- [ai_highlight_pipeline.md](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/ai_highlight_pipeline.md) is a concept/POC design note, not the current source of truth.
- [sports_highlight.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/sports_highlight.py) is a standalone prototype face-clustering script.
- [sports_highlight_pipeline.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/sports_highlight_pipeline.py) is a minimal manual runner for face clustering.

## 3. Setup & Installation

### Prerequisites

- Python 3 with `pip`
- FFmpeg installed and available in `PATH`
- A Twelve Labs API key
- Enough local disk space for raw videos, face crops, temporary clips, and exported reels
- OS-level compatibility for InsightFace/OpenCV/ONNX Runtime dependencies

### Step-by-Step Setup Instructions

1. Create and activate a virtual environment.

```bash
python3 -m venv venv
source venv/bin/activate
```

2. Install Python dependencies.

```bash
pip install -r requirements.txt
```

3. Create a `.env` file in the repository root.

```env
TWELVE_LABS_API_KEY=your_api_key_here
```

4. Confirm FFmpeg is installed.

```bash
ffmpeg -version
```

5. Run either the CLI or the Streamlit app.

```bash
python main.py --input path/to/video.mp4
```

```bash
streamlit run frontend/app.py
```

### Environment Variables

| Variable | Required | Used In | Purpose |
|---|---|---|---|
| `TWELVE_LABS_API_KEY` | Yes | [api/config.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/api/config.py) | Authenticates all requests to Twelve Labs |

Notes:

- No other user-supplied environment variables are required by the codebase.
- [utils/face_clustering.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/utils/face_clustering.py) sets `NO_ALBUMENTATIONS_UPDATE=1` internally to suppress an optional version check during InsightFace import.

### Build and Run Commands

CLI:

```bash
python main.py --input data/raw/match.mp4
```

CLI with player-aware query expansion:

```bash
python main.py \
  --input data/raw/match.mp4 \
  --queries "goal scored" "key pass" \
  --player "Mbappe" \
  --jersey 7 \
  --output mbappe_highlights.mp4
```

CLI manual-only export:

```bash
python main.py \
  --input data/raw/match.mp4 \
  --manual-only \
  --tag-file data/tags/match.tags.json \
  --output manual_reel.mp4
```

Streamlit:

```bash
streamlit run frontend/app.py
```

Tests:

```bash
python3 -m unittest discover -s tests -v
```

## 4. Code Structure & Key Components

### Major Modules, Services, or Components

#### Entrypoints

- [main.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/main.py)
  - CLI entrypoint.
  - Parses arguments, validates inputs, triggers search/tag workflows, and exports the reel.
- [frontend/app.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/frontend/app.py)
  - Streamlit UI.
  - Handles upload, player preparation, manual tagging, tag review, and export.

#### Shared Workflow Layer

- [utils/highlight_workflow.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/utils/highlight_workflow.py)
  - Shared orchestration used by CLI and UI.
  - Creates data directories.
  - Prepares Twelve Labs IDs.
  - Runs search and persists tags.
  - Exports reels from selected tags.

#### Tag and Session Persistence

- [utils/tagging.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/utils/tagging.py)
  - Defines the local tag model.
  - Generates stable tag IDs.
  - Saves/loads tag payload JSON.
  - Preserves manual edits when AI tags are refreshed.
  - Applies export filters and overlap rules.
- [utils/player_entity_session.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/utils/player_entity_session.py)
  - Defines the schema and persistence for player-search session state.
  - Tracks indexing, face extraction, entity creation, and search job status.

#### Player Entity Workflow

- [utils/player_entity_workflow.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/utils/player_entity_workflow.py)
  - Coordinates:
    - parallel video indexing and face clustering,
    - reference-image selection,
    - entity creation/replacement,
    - entity-based highlight search.

#### Computer Vision

- [utils/face_clustering.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/utils/face_clustering.py)
  - Samples sharp frames.
  - Detects faces using InsightFace.
  - Generates embeddings.
  - Clusters embeddings using DBSCAN.
  - Saves representative crops for user review.

#### External API Adapters

- [api/assets.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/api/assets.py)
  - Uploads, retrieves, waits for, and deletes Twelve Labs assets.
- [api/upload_video.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/api/upload_video.py)
  - Creates/reuses indexes and creates indexed assets.
- [api/search_events.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/api/search_events.py)
  - Runs text and entity search requests.
- [api/entities.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/api/entities.py)
  - Manages entity collections and entities.

#### Media Export Pipeline

- [video_processing/clip_generator.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/video_processing/clip_generator.py)
  - Extracts clips using FFmpeg.
  - Retries with re-encode/repair strategies before silent fallback.
- [video_processing/merge_clips.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/video_processing/merge_clips.py)
  - Concatenates clips with MoviePy.
- [video_processing/formatting.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/video_processing/formatting.py)
  - Crops/resizes the merged output to 9:16 vertical.
  - Includes an overlay helper not currently used by the main workflow.
- [video_processing/compress.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/video_processing/compress.py)
  - Contains a compression helper, but the current production workflow no longer uses it before upload.

### Important Functions and What They Do

| Function | File | Responsibility |
|---|---|---|
| `prepare_video_ids()` | [utils/highlight_workflow.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/utils/highlight_workflow.py) | Creates/reuses Twelve Labs index + indexed video IDs |
| `search_and_update_tags()` | [utils/highlight_workflow.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/utils/highlight_workflow.py) | Runs search, converts matches to AI tags, saves payload |
| `build_reel_from_tags()` | [utils/highlight_workflow.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/utils/highlight_workflow.py) | Applies export filters, extracts clips, merges, formats, and returns media result metadata |
| `create_tag()` | [utils/tagging.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/utils/tagging.py) | Builds a normalized tag record |
| `create_ai_tags_from_highlights()` | [utils/tagging.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/utils/tagging.py) | Converts search results into local AI tags |
| `upsert_tags()` | [utils/tagging.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/utils/tagging.py) | Refreshes AI tags while preserving manual edits |
| `select_export_tags()` | [utils/tagging.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/utils/tagging.py) | Chooses accepted/manual/jersey/selected tags and removes overlapping AI tags when manual tags exist |
| `prepare_player_entity_session()` | [utils/player_entity_workflow.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/utils/player_entity_workflow.py) | Runs indexing and face extraction in parallel |
| `create_or_replace_player_entity()` | [utils/player_entity_workflow.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/utils/player_entity_workflow.py) | Uploads selected face images and creates a Twelve Labs entity |
| `generate_player_highlights()` | [utils/player_entity_workflow.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/utils/player_entity_workflow.py) | Runs entity search, converts results to tags, and updates session state |
| `detect_face_candidates()` | [utils/face_clustering.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/utils/face_clustering.py) | End-to-end local face clustering |

### Data Flow Within the System

#### Text-Only AI Search Flow

1. User provides an input video and highlight queries.
2. The app creates or reuses a Twelve Labs index and uploads/indexes the video.
3. Queries are expanded with optional player and jersey hints.
4. Search results are converted into AI tags with buffered start/end times.
5. Tags are saved locally to `data/tags/<video>.tags.json`.
6. The user reviews, edits, accepts/rejects, or adds manual tags.
7. Export selects valid tags, merges overlapping intervals, extracts clips, merges them, and formats the output vertically.

#### Player Entity Search Flow

1. Uploaded video is saved locally.
2. The app starts two tasks in parallel:
   - Twelve Labs indexing.
   - Local face clustering.
3. Face candidate crops are stored under `data/player_entity_faces/<video_name>/`.
4. User chooses a face cluster and optional subset of reference images.
5. Selected images are uploaded as Twelve Labs assets.
6. A managed entity is created in the shared app collection.
7. Search prompts are transformed into entity queries like `<@entity_id> goal`.
8. Search results are converted into AI tags enriched with entity metadata.
9. Tags re-enter the normal review/export workflow.

#### Export Flow

1. Accepted tags are filtered by export mode.
2. Overlapping manual tags override overlapping AI tags.
3. Tag intervals are merged.
4. FFmpeg extracts each interval into `data/clips/`.
5. MoviePy concatenates clips into `data/processed/merged_raw.mp4`.
6. MoviePy crops/resizes to 1080x1920 output.
7. If audio decoding fails, the workflow can ask to continue without audio.

## 5. APIs & Integrations

### Internal APIs

- There is no internal HTTP API exposed by this repository.
- Internal integration happens through Python modules, mainly:
  - `api.*` for Twelve Labs communication,
  - `utils.*` for orchestration/state,
  - `video_processing.*` for local media processing.

### External API: Twelve Labs

- Base URL: `https://api.twelvelabs.io/v1.3`
- Auth header: `x-api-key: <TWELVE_LABS_API_KEY>`
- Config source: [api/config.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/api/config.py)

### Endpoints Used

| Endpoint | Method | Used For | Wrapper |
|---|---|---|---|
| `/indexes` | `GET` | List indexes when reusing by name | [api/upload_video.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/api/upload_video.py) |
| `/indexes` | `POST` | Create a Marengo 3.0 index | [api/upload_video.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/api/upload_video.py) |
| `/assets` | `POST` | Upload local video or image assets | [api/assets.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/api/assets.py) |
| `/assets/{asset_id}` | `GET` | Poll uploaded asset readiness | [api/assets.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/api/assets.py) |
| `/assets/{asset_id}` | `DELETE` | Delete old reference image assets | [api/assets.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/api/assets.py) |
| `/indexes/{index_id}/indexed-assets` | `POST` | Start indexing an uploaded asset | [api/upload_video.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/api/upload_video.py) |
| `/indexes/{index_id}/indexed-assets/{indexed_asset_id}` | `GET` | Poll indexed video readiness | [api/upload_video.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/api/upload_video.py) |
| `/search` | `POST` | Search for highlights using natural-language prompts | [api/search_events.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/api/search_events.py) |
| `/entity-collections` | `GET` | List collections | [api/entities.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/api/entities.py) |
| `/entity-collections` | `POST` | Create collection if not already present | [api/entities.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/api/entities.py) |
| `/entity-collections/{collection_id}/entities` | `GET` | List entities | [api/entities.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/api/entities.py) |
| `/entity-collections/{collection_id}/entities` | `POST` | Create a player entity from uploaded face images | [api/entities.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/api/entities.py) |
| `/entity-collections/{collection_id}/entities/{entity_id}` | `GET` | Poll entity readiness | [api/entities.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/api/entities.py) |
| `/entity-collections/{collection_id}/entities/{entity_id}` | `DELETE` | Delete old managed entities | [api/entities.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/api/entities.py) |

### Sample Requests and Responses

These are minimal samples based on fields the code actually sends or reads, not full vendor contracts.

#### Create Index

Request body:

```json
{
  "index_name": "highlight-reel-index",
  "models": [
    {
      "model_name": "marengo3.0",
      "model_options": ["visual", "audio"]
    }
  ]
}
```

Response fields consumed by the app:

```json
{
  "_id": "index_123"
}
```

#### Upload Asset

Multipart fields sent by the app:

```text
method=direct
filename=match.mp4
file=<binary>
metadata={"source":"ai-highlight-reel"}
```

Response fields consumed by the app:

```json
{
  "_id": "asset_123",
  "status": "processing"
}
```

#### Search Highlights

Multipart fields sent by the app:

```text
index_id=index_123
query_text=goal scored
search_options=transcription
transcription_options=semantic
transcription_options=lexical
threshold=low
page_limit=12
filter={"id":["video_123"]}
```

Representative result fields used by the app:

```json
{
  "data": [
    {
      "video_id": "video_123",
      "start": 10,
      "end": 20,
      "score": 0.9
    }
  ]
}
```

#### Create Entity

Request body:

```json
{
  "name": "Mbappe",
  "asset_ids": ["asset_face_1", "asset_face_2"],
  "metadata": {
    "managed_by": "ai-highlight-reel",
    "session_id": "match",
    "video_hash": "..."
  }
}
```

Representative result fields used by the app:

```json
{
  "_id": "entity_123",
  "status": "processing"
}
```

### Third-Party Services and How They Are Configured

#### Twelve Labs

- Configured through `.env`.
- API base URL is hard-coded in [api/config.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/api/config.py).
- The app creates or reuses an index named `highlight-reel-index` by default.
- Player entities are stored in the collection `ai-highlight-player-entities`.

#### FFmpeg

- Must be installed on the host system.
- Used both directly via `ffmpeg-python` and indirectly through MoviePy.

#### InsightFace / ONNX Runtime

- Loaded on demand by [utils/face_clustering.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/utils/face_clustering.py).
- Uses `FaceAnalysis(name="buffalo_l")`.
- Prefers `CoreMLExecutionProvider` if available, otherwise CPU.

## 6. Database & Data Models

### Database Type and Structure

- There is no relational database or managed NoSQL database in this repository.
- The application uses local JSON files as its persistent data store.
- Remote system state also exists in Twelve Labs as:
  - indexes,
  - uploaded assets,
  - indexed assets,
  - entity collections,
  - entities.

### Key Local Data Files

| Path Pattern | Purpose |
|---|---|
| `data/tags/<video_name>.tags.json` | Persistent highlight tags for a video |
| `data/player_entity_sessions/<video_name>.player_entity.json` | Persistent state for player entity workflows |
| `data/player_entity_faces/<video_name>/group_*/ref_*.jpg` | Face crops shown to the user |

### Tag Payload Model

Top-level payload shape:

```json
{
  "video_path": "data/raw/match.mp4",
  "created_at": "2026-03-10T00:00:00+00:00",
  "updated_at": "2026-03-10T00:00:00+00:00",
  "tags": []
}
```

Per-tag shape:

```json
{
  "id": "abcd1234ef56",
  "start_sec": 12.0,
  "end_sec": 22.0,
  "source": "ai",
  "jersey_numbers": ["7"],
  "label": "Mbappe scores a goal",
  "notes": "AI candidate from query: Mbappe scores a goal",
  "accepted": true,
  "query": "Mbappe scores a goal",
  "score": 0.9,
  "search_origin": "entity",
  "entity_id": "entity_123",
  "entity_name": "Mbappe",
  "created_at": "2026-03-10T00:00:00+00:00",
  "updated_at": "2026-03-10T00:00:00+00:00"
}
```

Supported tag sources:

- `ai`
- `manual_touch`
- `manual_jersey`

Important behavior:

- Tag IDs are deterministic based on timing/source/query/label/jerseys.
- Refreshing AI candidates preserves prior manual accept/reject state, notes, and jersey assignments when the tag ID matches.
- Manual tags override overlapping AI tags during export selection.

### Player Entity Session Model

The player session file stores:

- session metadata:
  - `session_id`
  - `created_at`
  - `updated_at`
- video state:
  - `video_path`
  - `file_hash`
  - `asset_id`
  - `indexed_asset_id`
  - `index_id`
  - `video_id`
  - `status`
  - `last_error`
- entity collection metadata
- currently selected face-cluster ID
- created entities
- reference images and upload state
- face candidates
- search matches
- job status records for:
  - indexing
  - extracting faces
  - entity creation
  - entity search
  - highlight assembly

### Migration or Seeding Instructions

- No migration framework exists.
- No seed scripts exist.
- Required directories are created automatically by:
  - `ensure_data_directories()`
  - `ensure_directory()`
- The repository currently contains some local sample/generated artifacts under `data/` and a generated `highlight_reel.mp4`; these are development artifacts, not a formal seed dataset.

## 7. Deployment & DevOps

### Deployment Process

- No production deployment automation is present in the repository.
- The codebase is currently set up for local execution.
- A practical deployment today would be manual:
  1. Provision a machine with Python, FFmpeg, and the required native dependencies.
  2. Install Python packages from `requirements.txt`.
  3. Provide `TWELVE_LABS_API_KEY`.
  4. Start the Streamlit app or run the CLI directly.

### CI/CD Pipelines

- No CI/CD configuration was found.
- No GitHub Actions, Dockerfiles, Procfiles, or infrastructure-as-code files were present in the repository root.
- The only release tracking artifact is [docs/releases.md](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/docs/releases.md), which is maintained manually.

### Environments

- Development:
  - clearly supported.
  - local files under `data/` are used directly.
- Staging:
  - no staging-specific config found.
- Production:
  - no production-specific config found.

### Relevant Local Runtime Config

- [\.streamlit/config.toml](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/.streamlit/config.toml)
  - `maxUploadSize = 1024`
  - This allows uploads up to 1024 MB in the Streamlit UI.

## 8. Testing

### Testing Strategy

- The project uses standard-library `unittest`.
- Tests are primarily unit tests with mocks/stubs around:
  - HTTP requests,
  - media pipeline entrypoints,
  - session persistence.
- Coverage is strongest around:
  - tag logic,
  - Twelve Labs wrapper request construction,
  - player entity session behavior,
  - media error handling,
  - workflow orchestration branches.

### How to Run Tests

```bash
python3 -m unittest discover -s tests -v
```

### Current Test Status

- I ran the full suite locally on March 27, 2026.
- Result: 29 tests passed, 0 failed.

### Known Gaps in Testing

- No live integration tests against Twelve Labs.
- No end-to-end Streamlit UI tests.
- No tests that execute real FFmpeg/MoviePy output generation on sample media.
- No tests that validate real InsightFace model downloads/runtime behavior.
- No performance tests for large videos.
- No security tests.

## 9. Known Issues & Technical Debt

- Jersey detection is manual only.
  - The README and code both make this limitation explicit.
- The project does not do frame-by-frame player tracking.
- [video_processing/compress.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/video_processing/compress.py) exists, but the main upload workflow currently sends the raw input video directly to Twelve Labs.
  - This is confirmed by [tests/test_highlight_workflow.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/tests/test_highlight_workflow.py).
- `allow_audio_drop` is threaded through some pre-upload/player-preparation paths, but current `prepare_video_ids()` does not use compression, so those branches are effectively dormant today.
- Polling loops for assets, indexed assets, and entities have no timeout or backoff strategy.
  - A stalled external job could block indefinitely.
- Error handling for missing/invalid API credentials is passive.
  - `HEADERS` becomes `{}` when the env var is missing, so the app fails only after the first API request.
- Player entities are pruned from a shared app-managed collection to stay under a free-plan limit.
  - This can surprise operators if multiple sessions/users share the same Twelve Labs account.
- The Streamlit app assumes a trusted local/single-user environment.
  - It writes directly into shared local directories under `data/`.
- The repository includes local artifacts such as `.env`, raw/sample media, generated tags, and generated output video.
  - That is convenient for development, but not ideal for a clean handoff or production packaging.
- [sports_highlight.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/sports_highlight.py) and [ai_highlight_pipeline.md](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/ai_highlight_pipeline.md) are not aligned with the current production workflow and may confuse new contributors.
- `add_overlay()` in [video_processing/formatting.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/video_processing/formatting.py) is not part of the main export path and may require extra system dependencies for text rendering.

## 10. Security Considerations

### Authentication and Authorization

- There is no user authentication or authorization layer in this application.
- The CLI and Streamlit UI assume the operator already has trusted local access.
- External API authentication relies entirely on `TWELVE_LABS_API_KEY`.

### Sensitive Data Handling

- Uploaded match videos are stored locally under `data/raw/`.
- Face crops for player identification are stored locally under `data/player_entity_faces/`.
- Player session files store:
  - local video path,
  - file hash,
  - remote asset IDs,
  - remote entity IDs,
  - player names.
- Tag files can contain notes and jersey metadata.
- Reference images are uploaded to Twelve Labs when creating entities.

### Security Risks to Be Aware Of

- `.env` exists in the working tree, so secret hygiene should be checked before sharing or publishing the repo.
- No encryption-at-rest is implemented for local JSON, face crops, or raw videos.
- No retention/cleanup policy exists for videos, face crops, tags, or sessions.
- No tenant separation exists.
- No request timeouts are set on outbound `requests` calls.

## 11. Troubleshooting Guide

### Missing or Invalid Twelve Labs API Key

Symptoms:

- API calls fail with errors from `requests` wrappers.
- Index creation, upload, search, or entity creation does not proceed.

Resolution:

- Confirm `.env` exists and contains `TWELVE_LABS_API_KEY`.
- Restart the CLI or Streamlit process after changing `.env`.

### FFmpeg Not Installed

Symptoms:

- Media probing or export fails.
- Clip extraction/formatting does not run.

Resolution:

- Install FFmpeg and confirm `ffmpeg -version` works in the same shell/session used to run the app.

### Face Clustering Dependencies Missing

Symptoms:

- Player entity preparation fails with a message about face clustering dependencies.

Resolution:

- Reinstall packages from `requirements.txt`.
- Verify `insightface`, `onnxruntime`, `opencv-python-headless`, `numpy`, and `scikit-learn` are importable.

### No Face Clusters Found

Symptoms:

- Player preparation completes, but no usable clusters appear.

Resolution:

- Use the fallback text-only AI search panel.
- Try a clearer source video with larger player faces and less motion blur.

### No Tags Available for Export

Symptoms:

- Export warns that no matching tags were available.

Resolution:

- Generate AI candidates first, or create manual tags.
- Confirm tags are still marked `accepted=true`.
- Check export filters such as manual-only mode, selected IDs, or jersey filters.

### Audio Repair / Silent Fallback During Export

Symptoms:

- Export warns about corrupt AAC or audio decoding/filtering issues.

Resolution:

- Approve "continue without audio" when acceptable.
- If audio is required, preprocess or replace the source file externally before retrying.

### Manual-Only Export Fails Immediately

Symptoms:

- CLI exits with "Manual-only export requires an existing tag file."

Resolution:

- Provide `--tag-file` pointing to an existing sidecar JSON file, or generate tags first.

### Long Waits During Indexing or Entity Creation

Symptoms:

- App appears stuck while polling Twelve Labs status.

Resolution:

- Check network connectivity and vendor-side processing state.
- Be aware the current polling loops do not time out automatically.

## 12. Future Improvements

- Add automatic jersey OCR/detection instead of relying on manual jersey assignment.
- Add true player tracking across frames instead of search-time approximation.
- Either restore upload-time compression or remove dormant compression-related code paths to reduce confusion.
- Add request timeouts, retry/backoff, and clearer error categorization for all external API calls.
- Add integration tests against a controlled Twelve Labs test environment.
- Add end-to-end tests for the Streamlit flow and real media exports.
- Add packaging/containerization for repeatable deployment.
- Add authentication and multi-user storage isolation if the app is ever hosted.
- Add a real database/storage abstraction if shared or long-lived deployments are planned.
- Add ranking, deduplication, and richer clip scoring beyond current overlap merging and manual review.

## 13. Ownership & Notes

### Important Context Not Obvious From Code

- The current behavior favors manual correction over AI confidence.
  - If a manual tag overlaps an AI tag, the manual tag wins during export.
- AI tag refreshes are designed not to wipe out user edits.
- The app-managed entity collection name is fixed to `ai-highlight-player-entities`.
- The default index name is `highlight-reel-index`.
- Player session IDs are based on the video filename stem, while the session also stores a SHA-256 file hash.
- The Streamlit app automatically starts player preparation immediately after upload.
- The text-only search flow remains available as the fallback path even when player clustering is enabled.

### Assumptions and Inferences

- No internal REST API, database migrations, staging environment, or CI pipeline were documented because none were found in the repository.
- "Production deployment" is therefore an operational assumption rather than a supported, fully codified flow.
- Sample request/response bodies in this document are intentionally minimal and only include fields the code explicitly sends or reads.

### Recommended First Read for a New Maintainer

1. [README.md](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/README.md)
2. [main.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/main.py)
3. [frontend/app.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/frontend/app.py)
4. [utils/highlight_workflow.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/utils/highlight_workflow.py)
5. [utils/tagging.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/utils/tagging.py)
6. [utils/player_entity_workflow.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/utils/player_entity_workflow.py)
7. [utils/player_entity_session.py](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/utils/player_entity_session.py)
8. [tests/](/Users/siddhantshah/Desktop/Projects/AI_reel_generator/tests)
