"""
Step 2 - Generate code typing animation videos.

Renders each code file as a VS Code-style editor with syntax highlighting,
line numbers, current-line highlight, and character-by-character typing.

After typing completes, shows the expected output in a terminal panel (if
the expected_output_{idx}.txt file exists from step 1).

No Chrome, Selenium, or screen recording needed -- frames are rendered
programmatically via Pillow and written to MP4 via OpenCV + ffmpeg.
"""

import os
import re

import config as cfg
from pipeline.renderer import generate_code_video


def _make_title(idea: str, idx: int) -> str:
    """Create a meaningful filename from the idea text."""
    if not idea:
        return f"example_{idx}.py"
    clean = re.sub(r"[^a-zA-Z0-9_ ]", "", idea.lower())
    slug = "_".join(clean.split()[:4])
    return f"{slug}.py" if slug else f"example_{idx}.py"


def run(start: int = None, end: int = None):
    start = start or cfg.START_INDEX
    end = end or cfg.END_INDEX
    content_dir = str(cfg.CONTENT_DIR)
    out_dir = str(cfg.HTML_VIDEO_DIR)
    os.makedirs(out_dir, exist_ok=True)

    ideas = cfg.IDEAS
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

        offset = idx - start
        idea = ideas[offset] if offset < len(ideas) else ""
        title = _make_title(idea, idx)

        expected_output = ""
        output_file = os.path.join(content_dir, f"expected_output_{idx}.txt")
        if os.path.exists(output_file):
            with open(output_file, "r", encoding="utf-8") as f:
                expected_output = f.read().strip()

        dur = generate_code_video(code, video_file, title=title,
                                  chars_per_sec=chars_per_sec,
                                  expected_output=expected_output)
        extra = " (with output panel)" if expected_output else ""
        print(f"  Saved: {video_file} ({dur:.0f}s){extra}")

    print("\n[Step 2] Complete.")


if __name__ == "__main__":
    run()
