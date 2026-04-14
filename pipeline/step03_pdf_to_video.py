"""
Step 3 – Convert presentation PDFs into videos.

Each presentation_{idx}.pdf becomes presentation_{idx}.mp4 with per-slide
display time based on text reading time.
"""

import os
import config as cfg
from pipeline.utils import pdf_to_video


def run(start: int = None, end: int = None):
    start = start or cfg.START_INDEX
    end = end or cfg.END_INDEX
    content_dir = str(cfg.CONTENT_DIR)
    out_dir = str(cfg.PDF_VIDEO_DIR)
    os.makedirs(out_dir, exist_ok=True)

    for idx in range(start, end + 1):
        pdf_file = os.path.join(content_dir, f"presentation_{idx}.pdf")
        video_file = os.path.join(out_dir, f"presentation_{idx}.mp4")

        if not os.path.exists(pdf_file):
            print(f"[Step 3] Skipping {idx}: PDF not found")
            continue

        print(f"\n[Step 3] {idx}/{end}: converting presentation PDF -> video")
        pdf_to_video(pdf_file, video_file)

    print("\n[Step 3] Complete.")


if __name__ == "__main__":
    run()
