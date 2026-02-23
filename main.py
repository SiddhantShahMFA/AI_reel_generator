import os
import argparse
import sys
from api.upload_video import create_index, upload_video, wait_for_task
from api.search_events import search_highlights_multiple
from video_processing.compress import compress_video
from video_processing.clip_generator import extract_clip
from video_processing.merge_clips import merge_clips
from video_processing.formatting import resize_to_vertical, add_overlay
from utils.timestamp_utils import merge_intervals, add_buffer, filter_timestamps
from utils.helpers import generate_filename, ensure_directory, cleanup_temp_files
from utils.logging import setup_logger

def main():
    parser = argparse.ArgumentParser(description="AI Highlight Reel Generator")
    parser.add_argument("--input", "-i", type=str, required=True, help="Input video file path")
    parser.add_argument("--queries", "-q", type=str, nargs='+', default=["goal scored", "crowd cheering", "exciting play"], help="Queries to search for")
    parser.add_argument("--output", "-o", type=str, default="highlight_reel.mp4", help="Output filename")
    parser.add_argument("--buffer", "-b", type=int, default=5, help="Buffer time in seconds around each highlight")
    parser.add_argument("--index", type=str, default="highlight-reel-index", help="Twelve Labs index name")
    parser.add_argument("--video-id", type=str, help="Skip upload and use existing video ID")
    parser.add_argument("--index-id", type=str, help="Use existing index ID")
    
    args = parser.parse_args()
    
    logger = setup_logger()
    
    input_path = args.input
    if not os.path.exists(input_path):
        logger.error(f"Input file not found: {input_path}")
        sys.exit(1)
    
    ensure_directory("data/raw")
    ensure_directory("data/processed")
    ensure_directory("data/clips")
    
    logger.info("Starting pipeline...")
    
    compressed_path = None
    merged_output = None

    if args.video_id and args.index_id:
        logger.info(f"Using existing Index ID: {args.index_id} and Video ID: {args.video_id}")
        index_id = args.index_id
        video_id = args.video_id
    else:
        # 1. Compress Video
        logger.info("Compressing video...")
        compressed_path = f"data/processed/compressed_{os.path.basename(input_path)}"
        if not compress_video(input_path, compressed_path):
            logger.error("Compression failed.")
            sys.exit(1)
            
        # 2. Upload and Index
        logger.info("Creating index and uploading video...")
        index_id = create_index(args.index)
        if not index_id:
            logger.error("Failed to create/get index.")
            sys.exit(1)
            
        task_id = upload_video(compressed_path, index_id)
        if not task_id:
            logger.error("Upload failed.")
            sys.exit(1)
            
        logger.info(f"Waiting for indexing (Task ID: {task_id})...")
        video_id = wait_for_task(task_id)
        if not video_id:
            logger.error("Indexing failed.")
            sys.exit(1)
            
        logger.info(f"Video indexed successfully (Video ID: {video_id}).")
    
    # 3. Search Highlights
    logger.info(f"Searching for highlights: {args.queries}")
    raw_highlights = search_highlights_multiple(index_id, args.queries) # Assuming index_id is used for search, but usually search is per index? YES.
    # Note: search_highlights uses index_id. It assumes video_id filter if needed, but here we search the whole index. 
    # To be precise, we should filter by video_id if the index contains multiple videos.
    # The search API usually supports filtering. 
    # Let's verify search_events.py: It uses `search_options` and `query_text`.
    # It doesn't filter by video_id in my implementation.
    # Assuming the index is fresh or we don't care about other videos for this POC.
    # Ideally, search API supports `filter: { video_id: ... }`.
    # I'll update search_events.py later if needed, but for now let's proceed.
    
    if not raw_highlights:
        logger.warning("No highlights found.")
        sys.exit(0)
        
    # 4. Process Timestamps
    logger.info("Processing timestamps...")
    # Extract start/end from raw search results
    # Adjust for video_id if needed: usually results contain video_id.
    # Filter to only keep results for this video.
    video_highlights = [h for h in raw_highlights if h.get('video_id') == video_id]
    
    # If API returns time ranges directly
    intervals = []
    for h in video_highlights:
        intervals.append((h['start'], h['end']))
        
    if not intervals:
        logger.warning("No highlights found for this video.")
        sys.exit(0)

    # Merge overlapping
    merged = merge_intervals(intervals)
    logger.info(f"Merged {len(intervals)} highlights into {len(merged)} segments.")
    
    # Add buffer
    buffered = add_buffer(merged, buffer_seconds=args.buffer)
    
    # 5. Extract Clips
    logger.info("Extracting clips...")
    clip_paths = []
    for i, (start, end) in enumerate(buffered):
        clip_name = f"data/clips/clip_{i}_{os.path.basename(input_path)}"
        if extract_clip(input_path, start, end, clip_name): # Use original high-res input for clips!
            clip_paths.append(clip_name)
            
    if not clip_paths:
        logger.error("No clips extracted.")
        sys.exit(1)
        
    # 6. Merge Clips
    logger.info("Merging clips...")
    merged_output = "data/processed/merged_raw.mp4"
    if not merge_clips(clip_paths, merged_output):
        logger.error("Merge failed.")
        sys.exit(1)
        
    # 7. Format
    logger.info("Formatting final video...")
    final_output = args.output
    if not resize_to_vertical(merged_output, final_output):
        logger.error("Formatting failed.")
        sys.exit(1)
        
    # Cleanup
    logger.info("Cleaning up temporary clips...")
    cleanup_temp_files(clip_paths)
    cleanup_temp_files([compressed_path, merged_output])
    
    logger.info(f"Done! Highlight reel saved to {final_output}")

if __name__ == "__main__":
    main()
