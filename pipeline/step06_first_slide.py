"""
Step 6 - Create intro card, transition, and outro videos.

For each idea, generates:
  - title_{idx}.mp4          (single intro card: series + number + topic, 5s)
  - transition_{idx}.mp4     (mid-video transition card, 3s)

Also generates shared assets (once):
  - outro.mp4                (last-slide outro, 3s)

All rendered programmatically via the Pillow renderer -- no Marp or PDF needed.
"""

import os

import config as cfg
from pipeline.renderer import (
    generate_transition_video,
    VideoWriter,
    _fade,
    _font,
    _gradient_bg_fast,
    _get_theme,
    _get_accent,
    WIDTH, HEIGHT, FPS, UI_BOLD, UI_FONT, UI_LIGHT,
)
from PIL import Image, ImageDraw


def _wrap_text_center(draw, text, font, max_width):
    """Split text into centered lines that fit within max_width."""
    words = text.split()
    lines, line = [], ""
    for w in words:
        test = f"{line} {w}".strip()
        if font.getlength(test) > max_width and line:
            lines.append(line)
            line = w
        else:
            line = test
    if line:
        lines.append(line)
    return lines


def _generate_intro_video(idea: str, output_path: str,
                          video_idx: int = 0, duration: int = 5):
    """Single intro card: series branding + topic name."""
    theme = _get_theme(video_idx)
    accent = _get_accent(video_idx)
    dim_accent = tuple(c // 3 for c in accent)
    img = _gradient_bg_fast(top=theme["top"], bot=theme["bot"])
    draw = ImageDraw.Draw(img)

    # Top + bottom accent bars
    draw.rectangle([0, 0, WIDTH, 6], fill=accent)
    draw.rectangle([0, HEIGHT - 6, WIDTH, HEIGHT], fill=accent)

    # Side accent lines
    draw.rectangle([60, 80, 64, HEIGHT - 80], fill=dim_accent)
    draw.rectangle([WIDTH - 64, 80, WIDTH - 60, HEIGHT - 80], fill=dim_accent)

    # Corner decorative squares
    sq = 36
    for x, y in [(60, 80), (WIDTH - 60 - sq, 80),
                 (60, HEIGHT - 80 - sq), (WIDTH - 60 - sq, HEIGHT - 80 - sq)]:
        draw.rectangle([x, y, x + sq, y + sq], outline=dim_accent, width=2)

    cx = WIDTH // 2

    # ── Series label: "PYTHON CONCEPTS" ──
    series_font = _font(UI_LIGHT, 28)
    series_text = f"{cfg.LANGUAGE} Concepts".upper()
    sw = series_font.getlength(series_text)
    series_y = 260
    draw.text((cx - sw / 2, series_y), series_text,
              fill=accent, font=series_font)

    # Thin separator
    sep_w = 80
    sep_y = series_y + 46
    draw.rectangle([cx - sep_w, sep_y, cx + sep_w, sep_y + 2], fill=accent)

    # ── Topic name — large, bold, centered as the main focus ──
    topic = idea.split("(")[0].strip() if "(" in idea else idea
    topic = topic.strip()[:80]

    topic_font = _font(UI_BOLD, 64)
    max_w = WIDTH - 320
    lines = _wrap_text_center(draw, topic, topic_font, max_w)
    if len(lines) > 3:
        topic_font = _font(UI_BOLD, 52)
        lines = _wrap_text_center(draw, topic, topic_font, max_w)

    line_h = 80
    total_h = len(lines) * line_h
    topic_y = sep_y + 30
    for line in lines:
        lw = topic_font.getlength(line)
        draw.text((cx - lw / 2 + 3, topic_y + 3), line,
                  fill=(0, 0, 0), font=topic_font)
        draw.text((cx - lw / 2, topic_y), line,
                  fill=(255, 255, 255), font=topic_font)
        topic_y += line_h

    # Lower separator
    sep2_y = topic_y + 10
    draw.rectangle([cx - sep_w, sep2_y, cx + sep_w, sep2_y + 2], fill=accent)

    # ── Small tagline at bottom ──
    tag_font = _font(UI_FONT, 26)
    tag = "Let\u2019s break it down  \u25B6"
    tw = tag_font.getlength(tag)
    draw.text((cx - tw / 2, HEIGHT - 120), tag,
              fill=accent, font=tag_font)

    # Write video with fade in/out
    writer = VideoWriter(output_path)
    black = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))
    fade = FPS // 2
    for f in range(fade):
        writer.write_frame(_fade(black, img, (f + 1) / fade))
    writer.write_frames(img, duration * FPS - fade * 2)
    for f in range(fade):
        writer.write_frame(_fade(img, black, (f + 1) / fade))
    writer.close()


def run(start: int = None, end: int = None, ideas: list[str] = None):
    start = start or cfg.START_INDEX
    end = end or cfg.END_INDEX
    ideas = ideas or cfg.IDEAS
    video_dir = str(cfg.FIRST_SLIDE_VIDEO_DIR)
    os.makedirs(video_dir, exist_ok=True)

    for offset, idea in enumerate(ideas):
        idx = start + offset
        if idx > end:
            break

        print(f"\n[Step 6] {idx}/{end}: creating intro + transition...")

        title_path = os.path.join(video_dir, f"title_{idx}.mp4")
        _generate_intro_video(idea, title_path, video_idx=idx, duration=3)
        print(f"  Intro card: {title_path}")

        transition_path = os.path.join(video_dir, f"transition_{idx}.mp4")
        generate_transition_video("Now let's look at the code...",
                                  transition_path, duration=3, video_idx=idx)
        print(f"  Transition: {transition_path}")

    # Outro (shared, 3s with subscribe CTA)
    outro_path = os.path.join(video_dir, "outro.mp4")
    if not os.path.exists(outro_path):
        generate_transition_video(
            "Like & Subscribe for more!  Drop a comment below.",
            outro_path, duration=3)
        print(f"  Outro: {outro_path}")

    print("\n[Step 6] Complete.")


if __name__ == "__main__":
    run()
