"""
Step 6 - Create title card and transition videos.

For each idea, generates:
  - title_{idx}.mp4          (title card with gradient background, 4s)
  - transition_{idx}.mp4     (mid-video transition card, 3s)

Also generates shared assets (once):
  - outro.mp4                (last-slide outro, 5s)

All rendered programmatically via the Pillow renderer -- no Marp or PDF needed.
"""

import os

import config as cfg
from pipeline.renderer import generate_title_video, generate_transition_video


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

        print(f"\n[Step 6] {idx}/{end}: creating title card + transition...")

        title_path = os.path.join(video_dir, f"title_{idx}.mp4")
        series_title = f"{cfg.LANGUAGE} Concepts - Part {idx}"
        subtitle = idea[:80]
        generate_title_video(series_title, subtitle, title_path, duration=4)
        print(f"  Title card: {title_path}")

        transition_path = os.path.join(video_dir, f"transition_{idx}.mp4")
        generate_transition_video("Now let's look at the code...",
                                  transition_path, duration=3)
        print(f"  Transition: {transition_path}")

    # Outro (shared)
    outro_path = os.path.join(video_dir, "outro.mp4")
    if not os.path.exists(outro_path):
        generate_transition_video("Thanks for watching!  Like & Subscribe",
                                  outro_path, duration=5)
        print(f"  Outro: {outro_path}")

    print("\n[Step 6] Complete.")


if __name__ == "__main__":
    run()
