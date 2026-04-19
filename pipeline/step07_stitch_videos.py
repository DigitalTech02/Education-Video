"""
Step 7 – Stitch all video segments into final videos.

Segment order:
  1. Presentation slides (with narration)
  2. Transition card (bridge to code)
  3. Code animation (with narration)
  4. Recap card (key takeaways)
  5. Outro (CTA + narrated wrap-up when audio exists)

All segments are re-encoded to a common resolution/fps before concatenation.
"""

import os
import subprocess

import config as cfg
from pipeline.utils import reencode_video


def run(start: int = None, end: int = None):
    start = start or cfg.START_INDEX
    end = end or cfg.END_INDEX
    out_dir = str(cfg.STITCH_DIR)
    os.makedirs(out_dir, exist_ok=True)

    for idx in range(start, end + 1):
        print(f"\n[Step 7] {idx}/{end}: stitching video segments...")

        vid_dir = str(cfg.FIRST_SLIDE_VIDEO_DIR)
        segments = [
            os.path.join(str(cfg.PDF_VIDEO_DIR), f"presentation_{idx}.mp4"),
            os.path.join(vid_dir, f"transition_{idx}.mp4"),
            os.path.join(str(cfg.HTML_VIDEO_DIR), f"code_animation_{idx}_output.mp4"),
            os.path.join(vid_dir, f"recap_{idx}.mp4"),
            os.path.join(vid_dir, f"outro_{idx}.mp4"),
        ]

        missing = [s for s in segments if not os.path.exists(s)]
        if missing:
            print(f"  Skipping {idx}: missing files:")
            for m in missing:
                print(f"    - {m}")
            continue

        file_list = os.path.join(out_dir, f"file_list_{idx}.txt")
        with open(file_list, "w") as f:
            for seg in segments:
                re_name = f"reencoded_{idx}_{os.path.basename(seg)}"
                re_path = os.path.join(out_dir, re_name)
                reencode_video(seg, re_path)
                f.write(f"file '{re_path}'\n")

        output_video = os.path.join(out_dir, f"stitched_video_set_{idx}.mp4")
        cmd = [
            cfg.FFMPEG_PATH, "-y",
            "-f", "concat", "-safe", "0",
            "-i", file_list,
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
            output_video,
        ]
        subprocess.run(cmd, check=True)
        print(f"  Saved: {output_video}")

    print("\n[Step 7] Complete.")


if __name__ == "__main__":
    run()
