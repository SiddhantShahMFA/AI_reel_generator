from moviepy import VideoFileClip, TextClip, CompositeVideoClip, ImageClip
from moviepy.video.fx import Crop, Resize, Margin
import os

def resize_to_vertical(input_path, output_path, target_width=1080, target_height=1920):
    """
    Resizes and crops the video to a vertical 9:16 aspect ratio.
    Default is 1080x1920 (TikTok/Reels/Shorts format).
    """
    try:
        clip = VideoFileClip(input_path)
        
        # Calculate aspect ratio
        current_ratio = clip.w / clip.h
        target_ratio = 9 / 16

        if current_ratio > target_ratio:
            # Current is wider, crop width
            new_width = int(clip.h * target_ratio)
            x_center = clip.w / 2
            x1 = int(x_center - new_width / 2)
            x2 = int(x_center + new_width / 2)
            cropped_clip = clip.with_effects([Crop(x1=x1, y1=0, x2=x2, y2=clip.h)])
        else:
            # Current is taller, crop height (less likely for standard video)
            new_height = int(clip.w / target_ratio)
            y_center = clip.h / 2
            y1 = int(y_center - new_height / 2)
            y2 = int(y_center + new_height / 2)
            cropped_clip = clip.with_effects([Crop(x1=0, y1=y1, x2=clip.w, y2=y2)])
            
        final_clip = cropped_clip.with_effects([Resize(height=target_height)])
        final_clip.write_videofile(output_path, codec="libx264", audio_codec="aac")
        
        clip.close()
        final_clip.close()
        return output_path
    except Exception as e:
        print(f"Error formatting video: {e}")
        return None

def add_overlay(input_path, output_path, text=None, logo_path=None):
    """
    Adds a text or logo overlay to the video.
    """
    try:
        clip = VideoFileClip(input_path)
        clips = [clip]

        if logo_path and os.path.exists(logo_path):
            logo = (ImageClip(logo_path)
                    .with_duration(clip.duration)
                    .with_effects([
                        Resize(height=100),  # Example size
                        Margin(right=20, top=20, opacity=0)
                    ])
                    .with_position(("right", "top")))
            clips.append(logo)
            
        if text:
            # TextClip requires ImageMagick installed and configured.
            # For POC, let's skip complex TextClip unless requested or verify environment.
            # Using basic TextClip if possible, or skip to avoid setup issues in sandbox.
            # Let's skip text overlay for now to keep it simple, or wrap in try-except.
            try:
                # v2: First arg is font, so use keyword args for text!
                txt_clip = (TextClip(text=text, font_size=70, color='white', font='Arial-Bold')
                            .with_position('center')
                            .with_duration(5)) # Show for 5 seconds
                clips.append(txt_clip)
            except Exception as e:
                print(f"Text overlay failed (likely ImageMagick missing): {e}")

        final = CompositeVideoClip(clips)
        final.write_videofile(output_path, codec="libx264", audio_codec="aac")
        
        clip.close()
        final.close()
        return output_path
    except Exception as e:
        print(f"Error adding overlay: {e}")
        return None
