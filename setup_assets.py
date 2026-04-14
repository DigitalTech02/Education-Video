"""
One-time setup: Generate the static middle-slide and last-slide videos
from their Marp markdown sources.

Run this once before using the pipeline:
    python setup_assets.py
"""

import os
import shutil
from pipeline.utils import marp_md_to_pdf, pdf_to_video, reading_time_seconds
import config as cfg

ASSETS_DIR = str(cfg.ASSETS_DIR)


def create_slide_video(md_content: str, name: str, display_seconds: int):
    """Create a short static-slide video from Marp markdown content."""
    md_path = os.path.join(ASSETS_DIR, f"{name}.md")
    pdf_path = os.path.join(ASSETS_DIR, f"{name}.pdf")
    mp4_path = os.path.join(ASSETS_DIR, f"{name}.mp4")

    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md_content)

    marp_md_to_pdf(md_path, pdf_path)

    import fitz, cv2
    doc = fitz.open(pdf_path)
    page = doc.load_page(0)
    pix = page.get_pixmap()
    img_path = os.path.join(ASSETS_DIR, f"{name}_frame.png")
    pix.save(img_path)
    doc.close()

    img = cv2.imread(img_path)
    h, w, _ = img.shape
    fps = 1
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(mp4_path, fourcc, fps, (w, h))
    for _ in range(fps * display_seconds):
        writer.write(img)
    writer.release()

    os.remove(img_path)
    print(f"  Created: {mp4_path} ({display_seconds}s)")


MIDDLE_SLIDE_MD = """---
marp: true
theme: default
style: |
  h2 {
    text-align: left;
    font-size: 2.5em;
    margin-left: 10%;
  }
  section {
    background-color: #ADD8E6;
    display: flex;
    align-items: center;
    justify-content: flex-start;
    height: 100vh;
  }
---

## Let's Start Coding...
"""

LAST_SLIDE_MD = """---
marp: true
theme: default
style: |
  h2 {
    text-align: left;
    font-size: 2.5em;
    margin-left: 10%;
  }
  section {
    background-color: #ADD8E6;
    display: flex;
    align-items: center;
    justify-content: flex-start;
    height: 100vh;
  }
---

## Thanks for Watching!
## Like & Subscribe
"""


def main():
    os.makedirs(ASSETS_DIR, exist_ok=True)

    print("\nGenerating static slide videos...\n")
    create_slide_video(MIDDLE_SLIDE_MD, "middleslide_video_4seconds_optimized", display_seconds=4)
    create_slide_video(LAST_SLIDE_MD, "lastslide_video_5seconds", display_seconds=5)

    print("\nChecking all required assets...\n")
    required = [
        "maxresdefault.jpg",
        "overlay_image.png",
        "arial.ttf",
        "Quiet_Reflections.mp3",
        "client_secrets.json",
        "middleslide_video_4seconds_optimized.mp4",
        "lastslide_video_5seconds.mp4",
    ]
    all_ok = True
    for name in required:
        path = os.path.join(ASSETS_DIR, name)
        if os.path.exists(path):
            size = os.path.getsize(path)
            print(f"  OK  {name} ({size:,} bytes)")
        else:
            print(f"  MISSING  {name}")
            all_ok = False

    typing_sound = str(cfg.TYPING_SOUND)
    if os.path.exists(typing_sound):
        print(f"  OK  typing_sound.mp3 ({os.path.getsize(typing_sound):,} bytes)")
    else:
        print(f"  MISSING  typing_sound.mp3 (expected at {typing_sound})")
        all_ok = False

    if all_ok:
        print("\nAll assets ready! You can now run: python main.py --all")
    else:
        print("\nSome assets are missing. Please copy them to the assets/ folder.")


if __name__ == "__main__":
    main()
