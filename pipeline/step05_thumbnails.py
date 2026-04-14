"""
Step 5 – Generate YouTube thumbnail images.

Reads titles from extracted_titles.txt and composites text + overlay onto a base
image for each video.
"""

import os
from PIL import Image, ImageDraw, ImageFont

import config as cfg


def run():
    base_img_path = cfg.THUMBNAIL_BASE_IMAGE
    overlay_img_path = cfg.THUMBNAIL_OVERLAY_IMAGE
    font_path = cfg.THUMBNAIL_FONT
    titles_path = os.path.join(str(cfg.METADATA_DIR), "extracted_titles.txt")
    out_dir = str(cfg.THUMBNAIL_DIR)
    os.makedirs(out_dir, exist_ok=True)

    if not os.path.exists(titles_path):
        print(f"[Step 5] ERROR: {titles_path} not found. Run Step 4 first.")
        return

    base_image = Image.open(base_img_path).convert("RGBA")
    bw, bh = base_image.size

    overlay = Image.open(overlay_img_path).convert("RGBA")
    ow = (bw // 4) // 2
    oh = int((ow / overlay.width) * overlay.height)
    overlay = overlay.resize((ow, oh))

    with open(titles_path, "r", encoding="utf-8") as f:
        titles = [line.strip() for line in f if line.strip()]

    for i, title_text in enumerate(titles):
        thumb = base_image.copy()
        draw = ImageDraw.Draw(thumb)

        thumb.paste(overlay, (bw - ow - 20, 20), overlay)

        font_size = bw // 10
        font = ImageFont.truetype(font_path, font_size)

        max_text_w = bw - 80
        wrapped = []
        current = ""
        for word in title_text.split():
            test = f"{current} {word}".strip()
            if draw.textbbox((0, 0), test, font=font)[2] <= max_text_w:
                current = test
            else:
                wrapped.append(current)
                current = word
        if current:
            wrapped.append(current)

        x, y = 40, bh // 4
        shadow = 3
        for li, line in enumerate(wrapped):
            ly = y + li * (font_size + 10)
            draw.text((x + shadow, ly + shadow), line, font=font, fill="white")
            draw.text((x, ly), line, font=font, fill="black")

        out_path = os.path.join(out_dir, f"thumbnail_{i + 1}.png")
        thumb.save(out_path, "PNG")
        print(f"[Step 5] thumbnail_{i + 1}.png")

    print(f"\n[Step 5] Complete. {len(titles)} thumbnails generated.")


if __name__ == "__main__":
    run()
