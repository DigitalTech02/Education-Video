"""
Step 5 – Generate eye-catching YouTube thumbnail images.

Uses Step 1 thumbnail copy: line 1 = clear topic headline, line 2 = short ALL CAPS punch.
Parses two lines (or "Topic | Punch") and falls back to the YouTube title from Step 4 when needed.

Design: dark gradient, white topic line + yellow/white punch, channel badge (config),
code-style panel on the right, optional overlay logo.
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


def _parse_thumbnail_lines(hook_raw: str, youtube_title: str) -> tuple[str, str]:
    """Split Step 1 hook into (topic_headline, punch_line). Punch may be empty."""
    text = (hook_raw or "").strip()
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) >= 2:
        return lines[0], lines[1]
    if len(lines) == 1:
        one = lines[0]
        for sep in (" | ", " — ", " – ", " - ", " • "):
            if sep in one:
                a, b = one.split(sep, 1)
                return a.strip(), b.strip()
        yt = (youtube_title or "").strip()
        if yt and len(one) <= 22 and yt.lower() != one.lower():
            return yt[:90], one
        return one, ""
    yt = (youtube_title or "").strip()
    return (yt[:90] if yt else "Tutorial", "")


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
    channel_badge = (getattr(cfg, "THUMBNAIL_CHANNEL_BADGE", "") or "").strip()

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

        topic_line, punch_line = _parse_thumbnail_lines(hook_text, title_text)

        img = _gradient_bg_fast(w=bw, h=bh, top=theme["top"], bot=theme["bot"])
        thumb = img.convert("RGBA")
        draw = ImageDraw.Draw(thumb)

        # Channel / language badge (top-left) — identifies series, not random "viral" tags
        if channel_badge:
            badge_font = _load_font(font_path, 24)
            badge_color = accent
            btw = badge_font.getlength(channel_badge) + 24
            draw.rounded_rectangle([30, 24, 30 + int(btw), 60], radius=6, fill=badge_color)
            draw.text((42, 28), channel_badge, fill=(255, 255, 255), font=badge_font)

        # Code preview panel (right side)
        _draw_code_preview(draw, bw - 380, bh // 2 - 80, 340, 200, accent)

        max_text_w = bw - 440
        topic_size = min(bw // 9, 56)
        punch_size = max(34, topic_size - 12)

        topic_font = _load_font(font_path, topic_size)
        topic_lines = _wrap_text(draw, topic_line, topic_font, max_text_w)
        while len(topic_lines) > 4 and topic_size > 36:
            topic_size -= 4
            topic_font = _load_font(font_path, topic_size)
            topic_lines = _wrap_text(draw, topic_line, topic_font, max_text_w)

        punch_font = _load_font(font_path, punch_size)
        punch_wrapped: list[str] = []
        if punch_line:
            punch_wrapped = _wrap_text(draw, punch_line, punch_font, max_text_w)
            while len(punch_wrapped) > 2 and punch_size > 28:
                punch_size -= 4
                punch_font = _load_font(font_path, punch_size)
                punch_wrapped = _wrap_text(draw, punch_line, punch_font, max_text_w)

        line_gap_topic = topic_size + 8
        line_gap_punch = punch_size + 6
        total_h = len(topic_lines) * line_gap_topic + (
            len(punch_wrapped) * line_gap_punch if punch_wrapped else 0
        )
        text_y = max(100, bh // 2 - total_h // 2)
        shadow_offset = 4
        ty = text_y

        for li, line in enumerate(topic_lines):
            draw.text((44 + shadow_offset, ty + shadow_offset), line,
                      font=topic_font, fill=(0, 0, 0))
            draw.text((44, ty), line, font=topic_font, fill=(255, 255, 255))
            ty += line_gap_topic

        for li, line in enumerate(punch_wrapped):
            draw.text((44 + shadow_offset, ty + shadow_offset), line,
                      font=punch_font, fill=(0, 0, 0))
            fill = (255, 230, 0) if li % 2 == 0 else (255, 255, 255)
            draw.text((44, ty), line, font=punch_font, fill=fill)
            ty += line_gap_punch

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
        preview = f"{topic_line[:36]} | {punch_line[:20]}" if punch_line else topic_line[:50]
        print(f"[Step 5] thumbnail_{i + 1}.png — {preview!r}")

    print(f"\n[Step 5] Complete. {len(titles)} thumbnails generated.")


if __name__ == "__main__":
    run()
