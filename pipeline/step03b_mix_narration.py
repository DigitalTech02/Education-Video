"""
Step 3b - Mix narration audio into the slide and code videos.

Overlays:
  - slide_narration_{idx}.mp3 onto presentation_{idx}.mp4
  - code_narration_{idx}.mp3 onto code_animation_{idx}_output.mp4

The original silent videos are preserved; narrated versions are saved
with a _narrated suffix, then renamed to replace the originals.
"""

import os
import shutil
import config as cfg
from pipeline.utils import mix_audio_into_video


def run(start: int = None, end: int = None):
    start = start or cfg.START_INDEX
    end = end or cfg.END_INDEX
    content_dir = str(cfg.CONTENT_DIR)
    pdf_video_dir = str(cfg.PDF_VIDEO_DIR)
    html_video_dir = str(cfg.HTML_VIDEO_DIR)

    for idx in range(start, end + 1):
        print(f"\n[Step 3b] {idx}/{end}: mixing narration audio...")

        # Mix slide narration into presentation video
        slide_audio = os.path.join(content_dir, f"slide_narration_{idx}.mp3")
        slide_video = os.path.join(pdf_video_dir, f"presentation_{idx}.mp4")
        slide_out = os.path.join(pdf_video_dir, f"presentation_{idx}_narrated.mp4")

        if os.path.exists(slide_audio) and os.path.exists(slide_video):
            mix_audio_into_video(slide_video, slide_audio, slide_out)
            os.replace(slide_out, slide_video)
            print(f"  Slide narration mixed into presentation_{idx}.mp4")
        else:
            print(f"  Skipping slide narration for {idx} (files missing)")

        # Mix code narration into HTML animation video
        code_audio = os.path.join(content_dir, f"code_narration_{idx}.mp3")
        code_video = os.path.join(html_video_dir, f"code_animation_{idx}_output.mp4")
        code_out = os.path.join(html_video_dir, f"code_animation_{idx}_output_narrated.mp4")

        if os.path.exists(code_audio) and os.path.exists(code_video):
            mix_audio_into_video(code_video, code_audio, code_out)
            os.replace(code_out, code_video)
            print(f"  Code narration mixed into code_animation_{idx}_output.mp4")
        else:
            print(f"  Skipping code narration for {idx} (files missing)")

    print("\n[Step 3b] Complete.")


if __name__ == "__main__":
    run()
