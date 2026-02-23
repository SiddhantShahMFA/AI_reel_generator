import ffmpeg
import os

def extract_clip(input_path, start_time, end_time, output_path):
    """
    Extracts a clip from the input video based on start and end times.
    """
    duration = end_time - start_time
    try:
        (
            ffmpeg
            .input(input_path, ss=start_time, t=duration)
            .output(output_path, c='copy') # Using copy for speed, might need re-encoding if seeking issues occur
            .overwrite_output()
            .run(capture_stdout=True, capture_stderr=True)
        )
        print(f"Clip saved to {output_path}")
        return output_path
    except ffmpeg.Error as e:
        print(f"Error extracting clip: {e.stderr.decode('utf8')}")
        # Retry with re-encoding if copy fails or is inaccurate (often happens with keyframes)
        try:
             (
                ffmpeg
                .input(input_path, ss=start_time, t=duration)
                .output(output_path, vcodec='libx264', acodec='aac')
                .overwrite_output()
                .run(capture_stdout=True, capture_stderr=True)
            )
             print(f"Clip saved (re-encoded) to {output_path}")
             return output_path
        except ffmpeg.Error as e2:
            print(f"Error re-encoding clip: {e2.stderr.decode('utf8')}")
            return None
