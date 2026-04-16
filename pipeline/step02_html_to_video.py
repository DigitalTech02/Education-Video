"""
Step 2 - Generate code typing animation videos.

Renders each code file as a VS Code-style editor with syntax highlighting,
line numbers, and character-by-character typing animation.

No Chrome, Selenium, or screen recording needed -- frames are rendered
programmatically via Pillow and written to MP4 via OpenCV + ffmpeg.
"""

import os

import config as cfg
from pipeline.renderer import generate_code_video


def run(start: int = None, end: int = None):
    start = start or cfg.START_INDEX
    end = end or cfg.END_INDEX
    content_dir = str(cfg.CONTENT_DIR)
    out_dir = str(cfg.HTML_VIDEO_DIR)
    os.makedirs(out_dir, exist_ok=True)

    chars_per_sec = 1.0 / cfg.TYPING_SPEED_SEC

    for idx in range(start, end + 1):
        code_file = os.path.join(content_dir, f"cleaned_js_function_{idx}.txt")
        video_file = os.path.join(out_dir, f"code_animation_{idx}_output.mp4")

        if not os.path.exists(code_file):
            print(f"[Step 2] Skipping {idx}: code file not found")
            continue

        print(f"\n[Step 2] {idx}/{end}: rendering code animation...")

        with open(code_file, "r", encoding="utf-8") as f:
            code = f.read()

        title = f"example_{idx}.py"
        dur = generate_code_video(code, video_file, title=title,
                                  chars_per_sec=chars_per_sec)
        print(f"  Saved: {video_file} ({dur:.0f}s)")

    print("\n[Step 2] Complete.")


if __name__ == "__main__":
    run()
