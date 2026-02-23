import streamlit as st
import os
import time
import sys

# Add parent directory to path to import modules
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from api.upload_video import create_index, upload_video, wait_for_task
from api.search_events import search_highlights_multiple
from video_processing.compress import compress_video
from video_processing.clip_generator import extract_clip
from video_processing.merge_clips import merge_clips
from video_processing.formatting import resize_to_vertical
from utils.timestamp_utils import merge_intervals, add_buffer
from utils.helpers import cleanup_temp_files, ensure_directory

st.title("AI Highlight Reel Generator")

uploaded_file = st.file_uploader("Upload a sports video", type=["mp4", "mov"])

if uploaded_file is not None:
    st.video(uploaded_file)
    
    queries_input = st.text_input("Search Queries (comma separated)", "goal scored, crowd cheering, exciting play")
    queries = [q.strip() for q in queries_input.split(",")]
    
    buffer_seconds = st.slider("Buffer (seconds)", 0, 10, 5)
    
    if st.button("Generate Highlight Reel"):
        progress_bar = st.progress(0)
        status_text = st.empty()
        
        # Save uploaded file
        ensure_directory("data/raw")
        input_path = os.path.join("data/raw", uploaded_file.name)
        with open(input_path, "wb") as f:
            f.write(uploaded_file.getbuffer())
            
        try:
            # 1. Compress
            status_text.text("Compressing video...")
            progress_bar.progress(10)
            ensure_directory("data/processed")
            compressed_path = os.path.join("data/processed", f"compressed_{uploaded_file.name}")
            compress_video(input_path, compressed_path)
            
            # 2. Upload & Index
            status_text.text("Uploading and indexing...")
            progress_bar.progress(30)
            index_id = create_index("highlight-reel-index")
            task_id = upload_video(compressed_path, index_id)
            video_id = wait_for_task(task_id) # This blocks, might need async for better UI but blocking is ok for POC
            
            if not video_id:
                st.error("Indexing failed.")
                st.stop()
                
            # 3. Search
            status_text.text("Searching highlights...")
            progress_bar.progress(50)
            raw_highlights = search_highlights_multiple(index_id, queries)
            
            # Filter for this video
            video_highlights = [h for h in raw_highlights if h.get('video_id') == video_id]
            
            intervals = [(h['start'], h['end']) for h in video_highlights]
            merged = merge_intervals(intervals)
            buffered = add_buffer(merged, buffer_seconds=buffer_seconds)
            
            if not buffered:
                st.warning("No highlights found.")
                st.stop()
                
            # 4. Extract
            status_text.text("Extracting clips...")
            progress_bar.progress(70)
            ensure_directory("data/clips")
            clip_paths = []
            for i, (start, end) in enumerate(buffered):
                clip_name = os.path.join("data/clips", f"clip_{i}_{uploaded_file.name}")
                if extract_clip(input_path, start, end, clip_name):
                    clip_paths.append(clip_name)
            
            # 5. Merge
            status_text.text("Merging clips...")
            progress_bar.progress(80)
            merged_output = os.path.join("data/processed", "merged_reel.mp4")
            merge_clips(clip_paths, merged_output)
            
            # 6. Format
            status_text.text("Formatting final video...")
            progress_bar.progress(90)
            final_output = "highlight_reel.mp4"
            resize_to_vertical(merged_output, final_output)
            
            progress_bar.progress(100)
            status_text.text("Done!")
            
            st.success("Highlight reel generated!")
            st.video(final_output)
            
            # Cleanup
            cleanup_temp_files(clip_paths + [compressed_path, merged_output])
            
        except Exception as e:
            st.error(f"An error occurred: {e}")
