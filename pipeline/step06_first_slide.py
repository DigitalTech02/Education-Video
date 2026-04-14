"""
Step 6 – Create "first slide" title cards and convert them to short videos.

For each idea, generates:
  - JavaScript_Function_Idea_{idx}.md   (single Marp slide)
  - JavaScript_Function_Idea_{idx}.pdf  (rendered via Marp CLI)
  - JavaScript_Function_Idea_{idx}.mp4  (video from the PDF)
"""

import os
import config as cfg
from pipeline.utils import marp_md_to_pdf, pdf_to_video


def run(start: int = None, end: int = None, ideas: list[str] = None):
    start = start or cfg.START_INDEX
    end = end or cfg.END_INDEX
    ideas = ideas or cfg.IDEAS
    slide_dir = str(cfg.FIRST_SLIDE_DIR)
    video_dir = str(cfg.FIRST_SLIDE_VIDEO_DIR)
    os.makedirs(slide_dir, exist_ok=True)
    os.makedirs(video_dir, exist_ok=True)

    for offset, idea in enumerate(ideas):
        idx = start + offset
        if idx > end:
            break

        print(f"\n[Step 6] {idx}/{end}: creating first slide...")

        md_path = os.path.join(slide_dir, f"JavaScript_Function_Idea_{idx}.md")
        pdf_path = os.path.join(slide_dir, f"JavaScript_Function_Idea_{idx}.pdf")
        vid_path = os.path.join(video_dir, f"JavaScript_Function_Idea_{idx}.mp4")

        with open(md_path, "w", encoding="utf-8") as f:
            f.write("---\n")
            f.write("theme: default\n")
            f.write("paginate: true\n")
            f.write("backgroundColor: lightblue\n")
            f.write("---\n\n")
            f.write(f"# JavaScript Functions - Part {idx}\n\n")
            f.write(f"## {idea}\n\n")

        marp_md_to_pdf(md_path, pdf_path)
        pdf_to_video(pdf_path, vid_path)

    print("\n[Step 6] Complete.")


if __name__ == "__main__":
    run()
