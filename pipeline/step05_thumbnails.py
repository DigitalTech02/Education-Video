"""
Step 5 – Generate eye-catching YouTube thumbnail images.

Uses the GPT-generated thumbnail hook text (from step 1) for bold, short text.
Falls back to the extracted title if no hook file exists.

Design: dark gradient background, large bold hook text (yellow/white),
color-coded category badge, small code snippet preview on the right,
and an overlay logo.
"""

import os
from PIL import Image, ImageDraw, ImageFont

import config as cfg
from pipeline.renderer import _gradient_bg_fast, _get_theme, _get_accent


def _load_font(path: str, size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


def _wrap_text(draw: ImageDraw.Draw, text: str, font, max_width: int) -> list[str]:
    words = text.split()
    lines, current = [], ""
    for word in words:
        test = f"{current} {word}".strip()
        if draw.textbbox((0, 0), test, font=font)[2] <= max_width:
            current = test
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _draw_code_preview(draw: ImageDraw.Draw, x: int, y: int,
                       w: int, h: int, accent: tuple):
    """Draw a small fake code editor panel as visual element."""
    draw.rounded_rectangle([x, y, x + w, y + h], radius=12, fill=(30, 30, 30))
    draw.rectangle([x, y, x + w, y + 28], fill=(50, 50, 50))
    draw.ellipse([x + 10, y + 8, x + 20, y + 18], fill=(255, 95, 87))
    draw.ellipse([x + 26, y + 8, x + 36, y + 18], fill=(255, 189, 46))
    draw.ellipse([x + 42, y + 8, x + 52, y + 18], fill=(39, 201, 63))

    code_y = y + 38
    line_colors = [(198, 120, 221), (97, 175, 239), (152, 195, 121),
                   (209, 154, 102), accent]
    for i, color in enumerate(line_colors):
        lw = w - 40 - (i % 3) * 30
        draw.rounded_rectangle(
            [x + 16, code_y, x + 16 + lw, code_y + 10],
            radius=3, fill=color)
        code_y += 20


def run():
    font_path = cfg.THUMBNAIL_FONT
    out_dir = str(cfg.THUMBNAIL_DIR)
    content_dir = str(cfg.CONTENT_DIR)
    meta_dir = str(cfg.METADATA_DIR)
    os.makedirs(out_dir, exist_ok=True)

    titles_path = os.path.join(meta_dir, "extracted_titles.txt")
    if not os.path.exists(titles_path):
        print(f"[Step 5] ERROR: {titles_path} not found. Run Step 4 first.")
        return

    with open(titles_path, "r", encoding="utf-8") as f:
        titles = [line.strip() for line in f if line.strip()]

    overlay = None
    overlay_path = cfg.THUMBNAIL_OVERLAY_IMAGE
    if os.path.exists(overlay_path):
        overlay = Image.open(overlay_path).convert("RGBA")

    start = cfg.START_INDEX
    badge_labels = ["PRO TIP", "BEGINNER", "MUST KNOW", "VIRAL", "DEEP DIVE"]
    badge_colors = [(255, 60, 60), (0, 200, 120), (255, 195, 0),
                    (162, 100, 255), (0, 180, 220)]

    for i, title_text in enumerate(titles):
        idx = start + i
        theme = _get_theme(idx)
        accent = _get_accent(idx)
        bw, bh = 1280, 720

        # Try to load the punchy hook text from step 1
        hook_file = os.path.join(content_dir, f"thumbnail_hook_{idx}.txt")
        if os.path.exists(hook_file):
            with open(hook_file, "r", encoding="utf-8") as f:
                hook_text = f.read().strip()
            if not hook_text:
                hook_text = title_text
        else:
            hook_text = title_text

        img = _gradient_bg_fast(w=bw, h=bh, top=theme["top"], bot=theme["bot"])
        thumb = img.convert("RGBA")
        draw = ImageDraw.Draw(thumb)

        # Category badge (top-left)
        badge_text = badge_labels[idx % len(badge_labels)]
        badge_color = badge_colors[idx % len(badge_colors)]
        badge_font = _load_font(font_path, 24)
        btw = badge_font.getlength(badge_text) + 24
        draw.rounded_rectangle([30, 24, 30 + btw, 60], radius=6, fill=badge_color)
        draw.text((42, 28), badge_text, fill=(255, 255, 255), font=badge_font)

        # Code preview panel (right side)
        _draw_code_preview(draw, bw - 380, bh // 2 - 80, 340, 200, accent)

        # Main hook text (left side, large bold, yellow/white)
        hook_font_size = bw // 8
        hook_font = _load_font(font_path, hook_font_size)
        max_text_w = bw - 440
        lines = _wrap_text(draw, hook_text, hook_font, max_text_w)

        # Reduce font if too many lines
        while len(lines) > 3 and hook_font_size > 40:
            hook_font_size -= 10
            hook_font = _load_font(font_path, hook_font_size)
            lines = _wrap_text(draw, hook_text, hook_font, max_text_w)

        text_y = bh // 2 - len(lines) * (hook_font_size + 10) // 2
        text_colors = [(255, 230, 0), (255, 255, 255)]
        shadow_offset = 4
        for li, line in enumerate(lines):
            ly = text_y + li * (hook_font_size + 10)
            fill = text_colors[li % len(text_colors)]
            draw.text((44 + shadow_offset, ly + shadow_offset), line,
                      font=hook_font, fill=(0, 0, 0))
            draw.text((44, ly), line, font=hook_font, fill=fill)

        # Accent bar at bottom
        draw.rectangle([0, bh - 6, bw, bh], fill=accent)

        # Overlay logo (top-right, small)
        if overlay:
            ow = bw // 8
            oh = int((ow / overlay.width) * overlay.height)
            resized = overlay.resize((ow, oh))
            thumb.paste(resized, (bw - ow - 20, 20), resized)

        out_path = os.path.join(out_dir, f"thumbnail_{i + 1}.png")
        thumb.convert("RGB").save(out_path, "PNG")
        print(f"[Step 5] thumbnail_{i + 1}.png — '{hook_text[:40]}'")

    print(f"\n[Step 5] Complete. {len(titles)} thumbnails generated.")


if __name__ == "__main__":
    run()
