"""
Step 6 - Create title card, hook clip, transition, and outro videos.

For each idea, generates:
  - hook_{idx}.mp4           (3s hook clip with a provocative question/fact)
  - title_{idx}.mp4          (title card with gradient background, 4s)
  - transition_{idx}.mp4     (mid-video transition card, 3s)

Also generates shared assets (once):
  - outro.mp4                (last-slide outro, 3s)

All rendered programmatically via the Pillow renderer -- no Marp or PDF needed.
"""

import os

import config as cfg
from pipeline.renderer import (
    generate_title_video,
    generate_transition_video,
    VideoWriter,
    _fade,
    _font,
    _gradient_bg_fast,
    _get_theme,
    _get_accent,
    WIDTH, HEIGHT, FPS, UI_BOLD, UI_FONT,
)
from PIL import Image, ImageDraw


def _generate_hook_video(idea: str, output_path: str, video_idx: int = 0):
    """Generate a 3-second 'hook' clip shown before the title card."""
    theme = _get_theme(video_idx)
    accent = _get_accent(video_idx)
    img = _gradient_bg_fast(top=theme["top"], bot=theme["bot"])
    draw = ImageDraw.Draw(img)

    draw.rectangle([0, 0, WIDTH, 5], fill=accent)

    hook = idea.split("(")[0].strip() if "(" in idea else idea
    hook = hook[:60]

    tf = _font(UI_BOLD, 48)
    tw = tf.getlength(hook)
    if tw > WIDTH - 200:
        tf = _font(UI_BOLD, 36)
        tw = tf.getlength(hook)
    tx = (WIDTH - tw) / 2
    ty = HEIGHT / 2 - 50
    draw.text((tx + 2, ty + 2), hook, fill=(0, 0, 0), font=tf)
    draw.text((tx, ty), hook, fill=accent, font=tf)

    qf = _font(UI_FONT, 28)
    qt = "Do you know this?"
    qw = qf.getlength(qt)
    draw.text(((WIDTH - qw) / 2, ty + 70), qt, fill=(180, 180, 200), font=qf)

    writer = VideoWriter(output_path)
    black = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))
    fade = FPS // 3
    for f in range(fade):
        writer.write_frame(_fade(black, img, (f + 1) / fade))
    writer.write_frames(img, 3 * FPS - fade * 2)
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

        print(f"\n[Step 6] {idx}/{end}: creating hook + title card + transition...")

        hook_path = os.path.join(video_dir, f"hook_{idx}.mp4")
        _generate_hook_video(idea, hook_path, video_idx=idx)
        print(f"  Hook clip: {hook_path}")

        title_path = os.path.join(video_dir, f"title_{idx}.mp4")
        series_title = f"{cfg.LANGUAGE} Concepts - Part {idx}"
        subtitle = idea[:80]
        generate_title_video(series_title, subtitle, title_path, duration=4,
                             video_idx=idx)
        print(f"  Title card: {title_path}")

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
