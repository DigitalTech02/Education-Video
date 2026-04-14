"""
Step 8 – Add background music to stitched videos.

Loops the background music MP3 over the full video duration.
Output goes to output/final/.
"""

import os
import subprocess
import config as cfg


def run(start: int = None, end: int = None):
    start = start or cfg.START_INDEX
    end = end or cfg.END_INDEX
    stitch_dir = str(cfg.STITCH_DIR)
    out_dir = str(cfg.FINAL_DIR)
    audio_file = cfg.BACKGROUND_MUSIC
    os.makedirs(out_dir, exist_ok=True)

    if not os.path.exists(audio_file):
        print(f"[Step 8] ERROR: background music not found: {audio_file}")
        return

    for idx in range(start, end + 1):
        video_name = f"stitched_video_set_{idx}.mp4"
        video_path = os.path.join(stitch_dir, video_name)
        output_path = os.path.join(out_dir, video_name)

        if not os.path.exists(video_path):
            print(f"[Step 8] Skipping {idx}: stitched video not found")
            continue

        print(f"\n[Step 8] {idx}/{end}: adding audio...")

        cmd = [
            cfg.FFMPEG_PATH, "-y",
            "-i", video_path,
            "-stream_loop", "-1",
            "-i", audio_file,
            "-shortest",
            "-c:v", "copy",
            "-c:a", "aac",
            "-b:a", "192k",
            output_path,
        ]
        subprocess.run(cmd, check=True)
        print(f"  Saved: {output_path}")

    print("\n[Step 8] Complete.")


if __name__ == "__main__":
    run()
