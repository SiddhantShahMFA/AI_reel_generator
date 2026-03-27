# AI Highlight Reel Generator

AI-assisted football highlight generation with player-specific search, manual tagging, and jersey-based export filters.

Detailed architecture and implementation documentation lives in [`docs/project_documentation.md`](docs/project_documentation.md).

## What It Does

This project takes a full match video, sends it to Twelve Labs for semantic search, creates timestamped highlight candidates, lets you review or manually tag moments, and exports a vertical reel.

Current v1 capabilities:
- AI-generated highlight candidates from natural-language queries
- Player-aware query expansion using player names and jersey numbers
- Upload-triggered player entity preparation with face clustering and entity-specific highlight search
- Manual touch-friendly highlight tagging by timestamp
- Manual jersey-number tagging stored in a local sidecar JSON file
- Reel export from all accepted tags, manual-only tags, selected tags, or selected jerseys
- Repair-first handling for malformed AAC source audio, with explicit silent-fallback approval

Current v1 limits:
- Jersey numbers are not automatically detected from video frames
- Player identity is not tracked frame-by-frame
- Manual jersey tagging is the reliable source of player association

## Setup

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

2. Create a `.env` file in the project root:
   ```env
   TWELVE_LABS_API_KEY=your_api_key_here
   ```

3. Install FFmpeg and make sure it is available in your shell `PATH`.

Some downloaded MP4 files contain broken AAC tracks. The pipeline now tries to repair those audio streams first and will ask before exporting without audio if repair fails.

## CLI Usage

Basic usage:

```bash
python main.py --input path/to/video.mp4
```

Player-specific search:

```bash
python main.py \
  --input path/to/video.mp4 \
  --queries "goal scored" "key pass" \
  --player "Mbappe" \
  --jersey 7 \
  --output mbappe_highlights.mp4
```

Export only accepted manual tags for a jersey:

```bash
python main.py \
  --input path/to/video.mp4 \
  --manual-only \
  --filter-jersey 10 \
  --tag-file data/tags/match.tags.json \
  --output jersey10_manual_reel.mp4
```

### CLI Arguments

- `--input`, `-i`: Input video file path. Required unless both `--video-id` and `--index-id` are supplied.
- `--queries`, `-q`: Base search queries. Default: `"goal scored" "crowd cheering" "exciting play"`.
- `--output`, `-o`: Output reel filename. Default: `highlight_reel.mp4`.
- `--buffer`, `-b`: Seconds added around AI-detected highlight windows. Default: `5`.
- `--index`: Twelve Labs index name. Default: `highlight-reel-index`.
- `--video-id`: Reuse an existing Twelve Labs video ID.
- `--index-id`: Reuse an existing Twelve Labs index ID.
- `--player`: Expand search prompts with a player name.
- `--jersey`: Expand search prompts with one or more jersey numbers.
- `--tag-file`: Path to the sidecar JSON tag file. If omitted, one is generated under `data/tags/`.
- `--manual-only`: Export using accepted manual tags only.
- `--filter-jersey`: Export only accepted tags that match one or more jersey numbers.
- `--search-options`: Search modalities passed to Twelve Labs. Default: `transcription`.
- `--transcription-options`: Transcription modes passed to Twelve Labs. Default: `semantic lexical`.
- `--threshold`: Search confidence threshold. Choices: `low`, `medium`, `high`.
- `--page-limit`: Maximum search results per query. Default: `12`.

## Streamlit Workflow

Run the UI:

```bash
streamlit run frontend/app.py
```

Workflow in the app:
1. Upload a match video.
2. The app immediately starts indexing the upload and extracting face clusters for player search.
3. Choose a face cluster, optionally refine the auto-selected reference images, and name the player.
4. Generate entity-specific player highlights with editable default prompts such as `goal` and `audience excited`.
5. Optionally use the fallback text-only AI search with base highlight queries, player name, and jersey numbers.
6. Review saved tags in the sidecar JSON file.
7. Use `Mark Start` and `Mark End` to create manual highlights.
8. Assign jersey numbers to AI or manual tags.
9. Keep or reject tags.
10. If audio repair fails, choose whether to continue without audio.
11. Export a reel from all accepted tags, selected jerseys, or selected tags only.

## Tag Storage

Tags are stored locally in a sidecar JSON file, typically:

```text
data/tags/<video_name>.tags.json
```

Each tag stores:
- `start_sec`
- `end_sec`
- `source`
- `jersey_numbers`
- `label`
- `notes`
- `accepted`

Supported `source` values:
- `ai`
- `manual_touch`
- `manual_jersey`

Manual tag decisions are preserved when AI candidates are refreshed.

## Project Structure

- `main.py`: CLI entrypoint for search, tag generation, and reel export.
- `frontend/app.py`: Streamlit review and manual-tagging workflow.
- `api/`: Twelve Labs integration.
- `video_processing/`: FFmpeg and MoviePy clip extraction and formatting.
- `utils/tagging.py`: Tag schema, persistence, filtering, and export selection.
- `utils/highlight_workflow.py`: Shared workflow logic used by CLI and UI.
- `data/`: Raw videos, processed media, clips, and generated tag files.

## Validation

Validated locally with:

```bash
python3 -m py_compile main.py frontend/app.py api/search_events.py utils/helpers.py utils/highlight_workflow.py utils/media_processing.py utils/query_builder.py utils/tagging.py tests/test_tagging.py tests/test_media_processing.py
python3 -m unittest discover -s tests -v
```

## Notes

- The Twelve Labs search step is AI-assisted retrieval, not deterministic player identification.
- If you want true automatic jersey recognition or persistent player tracking, that needs a separate computer-vision pipeline.
- If an input MP4 has corrupt AAC audio, the CLI prompts in interactive terminals and the Streamlit app shows a `Continue Without Audio` choice before silent export.
