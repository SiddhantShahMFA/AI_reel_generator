# AI Football Highlight Reel Generator -- POC Pipeline

## Full Highlight-Reel Pipeline Diagram

    🎥 INPUT VIDEO (10 min football clip)
            │
            ▼
    Preprocessing (Local)
    • Compress to 720p (FFmpeg)
    • Normalize audio
    • Remove dead footage
            │
            ▼
    Video Understanding AI
    • Upload to Twelve Labs
    • Index video
    • Semantic highlight search:
      - goal scored
      - crowd cheering
      - exciting play
            │
            ▼
    Timestamp Aggregation
    • Merge overlapping segments
    • Add ±5–10 sec context
    • Rank by confidence
            │
            ▼
    Clip Generation (Local)
    • FFmpeg clip extraction
    • Batch processing
    • Temporary highlight clips
            │
            ▼
    Reel Creation Layer
    • Concatenate clips
    • Vertical formatting (9:16)
    • Add captions/logo/music
            │
            ▼
    Final Output
    • highlights.mp4
    • Social‑media ready reel

------------------------------------------------------------------------

## Recommended Repository Structure

    sports-highlight-ai/
    │
    ├── data/
    │   ├── raw/                # Original videos
    │   ├── processed/          # Compressed uploads
    │   └── clips/              # Extracted highlight clips
    │
    ├── api/
    │   ├── upload_video.py     # Twelve Labs upload/index
    │   ├── search_events.py    # Highlight search queries
    │   └── config.py           # API keys/settings
    │
    ├── video_processing/
    │   ├── compress.py         # Video preprocessing
    │   ├── clip_generator.py   # FFmpeg clipping logic
    │   ├── merge_clips.py      # Final reel generation
    │   └── formatting.py       # Vertical/social formatting
    │
    ├── utils/
    │   ├── timestamp_utils.py  # Merge/filter timestamps
    │   ├── logging.py
    │   └── helpers.py
    │
    ├── frontend/
    │   ├── app.py (Streamlit or React demo)
    │
    ├── .env
    ├── requirements.txt
    ├── README.md
    └── main.py

------------------------------------------------------------------------

## Core Module Responsibilities

### compress.py

-   Resize video to 720p
-   Reduce upload size
-   Prepare video for indexing

### upload_video.py

-   Upload video to Twelve Labs
-   Trigger indexing
-   Return video/index ID

### search_events.py

-   Query highlights using prompts
-   Extract timestamps

### timestamp_utils.py

-   Merge overlapping clips
-   Remove duplicates
-   Add context buffer

### clip_generator.py

-   Extract highlight clips via FFmpeg

### merge_clips.py

-   Combine clips into final reel

### formatting.py

-   Convert to vertical (9:16)
-   Add branding overlays

------------------------------------------------------------------------

## Orchestrator Flow Example (main.py)

    compress_video()
    upload_video()
    search_highlights()
    generate_clips()
    merge_clips()
    format_output()

One command → full highlight reel generation.

------------------------------------------------------------------------

## Recommended requirements.txt

    requests
    moviepy
    python-dotenv
    ffmpeg-python
    streamlit

Optional:

    openai-whisper
    opencv-python

------------------------------------------------------------------------

## Optional Enhancements

### Branding Overlay

-   Club logo
-   Scoreboard graphics

### Simple Demo UI

-   Upload video
-   Generate highlights
-   Preview output

------------------------------------------------------------------------

## Estimated Build Time

  Task                   Approx Time
  ---------------------- -------------
  Repo setup             \~1 hr
  Compression + upload   \~2 hrs
  Highlight search       \~2 hrs
  Clipping pipeline      \~3 hrs
  Reel generation        \~2 hrs
  UI demo                \~3 hrs

**Total: \~1--2 days for solid POC**
