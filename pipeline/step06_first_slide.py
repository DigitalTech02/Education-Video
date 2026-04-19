"""
Step 6 - Create intro card, transition, recap, and outro videos.

For each idea, generates:
  - title_{idx}.mp4          (intro card)
  - transition_{idx}.mp4     (bridge to code demo)
  - recap_{idx}.mp4          (silent quick recap — key takeaways)
  - outro_{idx}.mp4          (CTA card + outro_narration_{idx}.mp3 when present)

Rendered programmatically via the Pillow renderer.
"""

import json
import math
import os
import re

import config as cfg
from pipeline.renderer import (
    generate_transition_video,
    generate_recap_video,
    generate_outro_with_narration,
    VideoWriter,
    _fade,
    _font,
    _gradient_bg_fast,
    _get_theme,
    _get_accent,
    WIDTH,
    HEIGHT,
    FPS,
    UI_BOLD,
    UI_FONT,
    UI_LIGHT,
)
from pipeline.utils import get_audio_duration
from PIL import Image, ImageDraw

# Strip common lesson-intro fluff so the intro card shows the real subject (e.g. "Merge sort…").
_LEADING_TITLE_FLAIR = re.compile(
    r"^\s*(let'?s\s+learn|lets\s+learn|today\s*,?\s*we\s*(?:will|'ll)?|"
    r"in\s+this\s+video\s*,?\s*we\s*(?:will|'ll)?|learn)\s*[:\-\s,]*",
    re.IGNORECASE,
)


def _display_title_from_idea(idea: str) -> str:
    t = (idea or "").strip()
    t = _LEADING_TITLE_FLAIR.sub("", t).strip()
    if "(" in t:
        t = t.split("(")[0].strip()
    return t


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


def _load_recap_bullets(idx: int) -> list[str]:
    path = os.path.join(str(cfg.CONTENT_DIR), f"lesson_outline_{idx}.json")
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        raw = data.get("recap_takeaways") or []
        return [str(x) for x in raw][:5]
    except (json.JSONDecodeError, OSError):
        return []


def _generate_intro_video(idea: str, output_path: str,
                          video_idx: int = 0, duration: int = 5):
    """Single intro card: series branding + topic name."""
    theme = _get_theme(video_idx)
    accent = _get_accent(video_idx)
    dim_accent = tuple(c // 3 for c in accent)
    img = _gradient_bg_fast(top=theme["top"], bot=theme["bot"])
    draw = ImageDraw.Draw(img)

    draw.rectangle([0, 0, WIDTH, 6], fill=accent)
    draw.rectangle([0, HEIGHT - 6, WIDTH, HEIGHT], fill=accent)

    draw.rectangle([60, 80, 64, HEIGHT - 80], fill=dim_accent)
    draw.rectangle([WIDTH - 64, 80, WIDTH - 60, HEIGHT - 80], fill=dim_accent)

    sq = 36
    for x, y in [(60, 80), (WIDTH - 60 - sq, 80),
                 (60, HEIGHT - 80 - sq), (WIDTH - 60 - sq, HEIGHT - 80 - sq)]:
        draw.rectangle([x, y, x + sq, y + sq], outline=dim_accent, width=2)

    cx = WIDTH // 2

    series_font = _font(UI_LIGHT, 28)
    series_text = f"{cfg.LANGUAGE} Concepts".upper()
    sw = series_font.getlength(series_text)
    series_y = 260
    draw.text((cx - sw / 2, series_y), series_text,
              fill=accent, font=series_font)

    sep_w = 80
    sep_y = series_y + 46
    draw.rectangle([cx - sep_w, sep_y, cx + sep_w, sep_y + 2], fill=accent)

    topic = _display_title_from_idea(idea)
    topic = topic[:120]

    topic_font = _font(UI_BOLD, 64)
    max_w = WIDTH - 320
    lines = _wrap_text_center(draw, topic, topic_font, max_w)
    if len(lines) > 3:
        topic_font = _font(UI_BOLD, 52)
        lines = _wrap_text_center(draw, topic, topic_font, max_w)

    line_h = 80
    topic_y = sep_y + 30
    for line in lines:
        lw = topic_font.getlength(line)
        draw.text((cx - lw / 2 + 3, topic_y + 3), line,
                  fill=(0, 0, 0), font=topic_font)
        draw.text((cx - lw / 2, topic_y), line,
                  fill=(255, 255, 255), font=topic_font)
        topic_y += line_h

    sep2_y = topic_y + 10
    draw.rectangle([cx - sep_w, sep2_y, cx + sep_w, sep2_y + 2], fill=accent)

    tag_font = _font(UI_FONT, 26)
    tag = "Let\u2019s break it down  \u25B6"
    tw = tag_font.getlength(tag)
    draw.text((cx - tw / 2, HEIGHT - 120), tag,
              fill=accent, font=tag_font)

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
    recap_sec = int(getattr(cfg, "RECAP_VIDEO_SECONDS", 5))
    outro_base = int(getattr(cfg, "OUTRO_VIDEO_SECONDS", 8))

    for offset, idea in enumerate(ideas):
        idx = start + offset
        if idx > end:
            break

        print(f"\n[Step 6] {idx}/{end}: creating intro, transition, recap, outro...")

        title_path = os.path.join(video_dir, f"title_{idx}.mp4")
        _generate_intro_video(idea, title_path, video_idx=idx, duration=3)
        print(f"  Intro card: {title_path}")

        transition_path = os.path.join(video_dir, f"transition_{idx}.mp4")
        generate_transition_video(
            "Now let's look at the code...",
            transition_path, duration=3, video_idx=idx,
        )
        print(f"  Transition: {transition_path}")

        bullets = _load_recap_bullets(idx)
        if not bullets:
            bullets = [
                "Lock in the core concept",
                "Practice explaining it in one minute",
                "Try the mini-challenge from the video",
            ]
        topic_short = idea.split("(")[0].strip() if "(" in idea else idea
        recap_path = os.path.join(video_dir, f"recap_{idx}.mp4")
        generate_recap_video(
            recap_path, topic_short, bullets, video_idx=idx, duration_sec=recap_sec,
        )
        print(f"  Recap: {recap_path} ({recap_sec}s)")

        outro_mp3 = os.path.join(str(cfg.CONTENT_DIR), f"outro_narration_{idx}.mp3")
        if os.path.exists(outro_mp3):
            dur_audio = get_audio_duration(outro_mp3)
            outro_sec = max(outro_base, int(math.ceil(dur_audio)) + 1)
            audio_arg = outro_mp3
        else:
            outro_sec = outro_base
            audio_arg = None

        outro_path = os.path.join(video_dir, f"outro_{idx}.mp4")
        generate_outro_with_narration(
            outro_path,
            "Thanks for watching!",
            [
                "Like and subscribe for more",
                "Leave a comment — what should we cover next?",
                "Now go try the challenge in your editor",
            ],
            video_idx=idx,
            duration_sec=outro_sec,
            audio_path=audio_arg,
        )
        print(f"  Outro: {outro_path} (~{outro_sec}s, narrated={bool(audio_arg)})")

    print("\n[Step 6] Complete.")


if __name__ == "__main__":
    run()
