import ffmpeg
import os

def compress_video(input_path, output_path):
    """
    Compresses the input video to 720p resolution.
    """
    try:
        (
            ffmpeg
            .input(input_path)
            .output(output_path, vf='scale=-1:720', crf=28, preset='fast', **{'c:v': 'libx264', 'c:a': 'aac', 'b:a': '128k'})
            .overwrite_output()
            .run(capture_stdout=True, capture_stderr=True)
        )
        print(f"Video compressed and saved to {output_path}")
        return output_path
    except ffmpeg.Error as e:
        print(f"Error compressing video: {e.stderr.decode('utf8')}")
        return None
