import argparse
import json
import os

from utils.face_clustering import detect_face_candidates


def parse_args():
    parser = argparse.ArgumentParser(description="Detect face clusters for a sports video.")
    parser.add_argument("--input", required=True, help="Path to the source video.")
    parser.add_argument(
        "--output-dir",
        default=os.path.join("data", "player_entity_faces", "manual_run"),
        help="Directory where representative face crops will be saved.",
    )
    return parser.parse_args()


def run_pipeline(video_path, output_dir):
    face_candidates = detect_face_candidates(video_path, output_dir)
    print(json.dumps(face_candidates, indent=2))
    return face_candidates


if __name__ == "__main__":
    arguments = parse_args()
    run_pipeline(arguments.input, arguments.output_dir)
