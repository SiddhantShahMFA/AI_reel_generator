import os
import uuid
from datetime import datetime

def ensure_directory(path):
    os.makedirs(path, exist_ok=True)

def generate_filename(prefix="clip", extension=".mp4"):
    """
    Generates a unique filename using timestamp and UUID.
    """
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    unique_id = str(uuid.uuid4())[:8]
    return f"{prefix}_{timestamp}_{unique_id}{extension}"

def ensure_directory(path):
    """
    Creates directory if it doesn't exist.
    """
    if not os.path.exists(path):
        os.makedirs(path)

def cleanup_temp_files(file_paths):
    """
    Removes temporary files.
    """
    for path in file_paths:
        if path and os.path.exists(path):
            try:
                os.remove(path)
                print(f"Removed temp file: {path}")
            except Exception as e:
                print(f"Error removing {path}: {e}")
