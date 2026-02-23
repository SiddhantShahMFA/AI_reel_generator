from moviepy import VideoFileClip, concatenate_videoclips
import os

def merge_clips(clip_paths, output_path):
    """
    Concatenates a list of video clips into a single video file.
    """
    try:
        clips = [VideoFileClip(path) for path in clip_paths]
        final_clip = concatenate_videoclips(clips, method="compose") # compose handles different sizes if needed
        final_clip.write_videofile(output_path, codec="libx264", audio_codec="aac")
        return output_path
    except Exception as e:
        print(f"Error merging clips: {e}")
        return None
    finally:
        # Close clips to release resources
        try:
            for clip in clips:
                clip.close()
            if 'final_clip' in locals():
                final_clip.close()
        except:
            pass
