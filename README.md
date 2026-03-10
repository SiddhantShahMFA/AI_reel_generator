# AI Highlight Reel Generator

An AI-powered pipeline to generate football highlight reels from full match videos.

## Setup

1.  **Install Dependencies:**
    ```bash
    pip install -r requirements.txt
    ```

2.  **Environment Variables:**
    Create a `.env` file in the root directory and add your Twelve Labs API key:
    ```
    TWELVE_LABS_API_KEY=your_api_key_here
    ```

3.  **Install FFmpeg:**
    Ensure FFmpeg is installed on your system and available in the PATH.

## Usage

### Command Line Interface (CLI)

Run the pipeline on a video file:

```bash
python main.py --input path/to/video.mp4 --queries "goal scored" "crowd cheering" --output my_highlight.mp4
```

Arguments:
- `--input`, `-i`: Path to the input video file.
- `--queries`, `-q`: List of search queries (default: "goal scored", "crowd cheering", "exciting play").
- `--output`, `-o`: Output filename (default: `highlight_reel.mp4`).
- `--buffer`, `-b`: Buffer time in seconds around each highlight (default: 5).
- `--player`: Expand AI search prompts with a player name.
- `--jersey`: Expand AI search prompts with one or more jersey numbers.
- `--tag-file`: Read/write sidecar JSON highlight tags.
- `--manual-only`: Build the reel from accepted manual tags only.
- `--filter-jersey`: Export only accepted tags that match one or more jersey numbers.

### Streamlit Frontend

Run the web interface:

```bash
streamlit run frontend/app.py
```

Upload a video, generate AI highlight candidates, review clips, add manual touch tags, assign jersey numbers, and export filtered reels.

## Project Structure

- `api/`: Twelve Labs API integration.
- `video_processing/`: FFmpeg/MoviePy video manipulation.
- `utils/`: Helper functions.
- `frontend/`: Streamlit application.
- `data/`: Directory for storing raw, processed, and clip files.
