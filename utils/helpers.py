import os
import uuid
from datetime import datetime

try:
    import ffmpeg
except ImportError:  # pragma: no cover - exercised only in minimal test environments
    ffmpeg = None


def ensure_directory(path):
    """
    Creates a directory if it does not already exist.
    """
    os.makedirs(path, exist_ok=True)


def generate_filename(prefix="clip", extension=".mp4"):
    """
    Generates a unique filename using timestamp and UUID.
    """
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    unique_id = str(uuid.uuid4())[:8]
    return f"{prefix}_{timestamp}_{unique_id}{extension}"


def get_video_duration(input_path):
    """
    Returns the duration of a video file in seconds.
    """
    if ffmpeg is None:
        raise RuntimeError("ffmpeg-python is required to read video duration.")
    metadata = ffmpeg.probe(input_path)
    return float(metadata["format"]["duration"])


def cleanup_temp_files(file_paths):
    """
    Removes temporary files.
    """
    for path in file_paths:
        if path and os.path.exists(path):
            try:
                os.remove(path)
                print(f"Removed temp file: {path}")
            except Exception as error:
                print(f"Error removing {path}: {error}")
