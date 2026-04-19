"""
DigiTach YouTube Video Pipeline - Main Orchestrator
====================================================

Automates the full workflow from idea -> YouTube upload:

  Step 1:  Generate code, explanations, presentations, and HTML animations (OpenAI)
  Step 1b: Generate narration scripts for slides and code (OpenAI)
  Step 1c: Convert narration scripts to audio (OpenAI TTS)
  Step 2:  Screen-record HTML typing animations -> MP4
  Step 3:  Convert presentation PDFs -> MP4 (synced to narration audio if available)
  Step 3b: Mix narration audio into slide and code videos
  Step 4:  Generate YouTube titles + descriptions (OpenAI)
  Step 5:  Generate YouTube thumbnail images
  Step 6:  Create first-slide title cards -> PDF -> MP4
  Step 7:  Stitch all video segments together
  Step 8:  Add background music (mixed under narration)
  Step 9:  Upload to YouTube

Usage:
  python main.py --all                       # Run the entire pipeline
  python main.py --step 1                    # Run only step 1
  python main.py --step 3 --start 51 --end 60   # Run step 3 for items 51-60
  python main.py --from-step 3               # Run from step 3 onwards
  python main.py --step 1 --step 4           # Run steps 1 and 4 only
"""

import argparse
import sys
import time

import config as cfg
from pipeline import (
    step01_generate_content,
    step01b_generate_narration,
    step01c_text_to_speech,
    step02_html_to_video,
    step03_pdf_to_video,
    step03b_mix_narration,
    step04_youtube_metadata,
    step05_thumbnails,
    step06_first_slide,
    step07_stitch_videos,
    step08_add_audio,
    step09_youtube_upload,
)

STEP_ORDER = [1, 1.1, 1.2, 2, 3, 3.1, 4, 5, 6, 7, 8, 9]

STEPS = {
    1:   ("Generate content (OpenAI -> code + slides)",      step01_generate_content),
    1.1: ("Generate narration scripts (OpenAI)",             step01b_generate_narration),
    1.2: ("Convert narration to audio (OpenAI TTS)",         step01c_text_to_speech),
    2:   ("Render code typing animations -> MP4",            step02_html_to_video),
    3:   ("Render presentation slides -> MP4",               step03_pdf_to_video),
    3.1: ("Mix narration audio into videos",                 step03b_mix_narration),
    4:   ("Generate YouTube titles & descriptions",          step04_youtube_metadata),
    5:   ("Generate YouTube thumbnails",                     step05_thumbnails),
    6:   ("Create title cards + transitions -> MP4",         step06_first_slide),
    7:   ("Stitch video segments together",                  step07_stitch_videos),
    8:   ("Add background music with ducking",               step08_add_audio),
    9:   ("Upload to YouTube",                               step09_youtube_upload),
}

STEPS_WITH_IDEAS = {1, 1.1, 4, 6}
STEPS_NO_RANGE = {5}


def run_step(step_num: float, start: int, end: int):
    label, module = STEPS[step_num]
    step_label = str(step_num) if step_num != int(step_num) else str(int(step_num))
    print(f"\n{'='*60}")
    print(f"  STEP {step_label}: {label}")
    print(f"  Range: {start} -> {end}")
    print(f"{'='*60}\n")

    t0 = time.time()

    if step_num in STEPS_NO_RANGE:
        module.run()
    elif step_num in STEPS_WITH_IDEAS:
        module.run(start=start, end=end, ideas=cfg.IDEAS)
    else:
        module.run(start=start, end=end)

    elapsed = time.time() - t0
    print(f"\n  Step {step_label} finished in {elapsed:.1f}s")


def parse_step(value: str) -> float:
    """Parse step values like '1', '1b', '1c', '3b' into numeric keys."""
    mapping = {"1b": 1.1, "1c": 1.2, "3b": 3.1}
    if value.lower() in mapping:
        return mapping[value.lower()]
    return float(value)


def main():
    parser = argparse.ArgumentParser(
        description="DigiTach YouTube Video Pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--step", type=str, action="append",
        help="Run specific step(s): 1, 1b, 1c, 2, 3, 3b, 4-9. Repeatable.",
    )
    parser.add_argument(
        "--from-step", type=str, metavar="N",
        help="Run from step N through step 9 (e.g. 3, 1b)",
    )
    parser.add_argument("--all", action="store_true", help="Run all 12 steps")
    parser.add_argument("--start", type=int, default=cfg.START_INDEX, help="Start index")
    parser.add_argument("--end", type=int, default=cfg.END_INDEX, help="End index")
    parser.add_argument(
        "--length",
        type=str,
        default=None,
        metavar="N",
        help="Video length preset for step 1 / 1b: 7, 10, 15, or 20 (20+). "
        "Overrides VIDEO_LENGTH_TARGET for this run; slide count and slide narration scale; "
        "CODE_MAX_LINES and code narration stay full.",
    )
    parser.add_argument("--list", action="store_true", help="List all steps and exit")

    args = parser.parse_args()

    if args.length is not None:
        cfg.set_video_length_target(args.length)

    if args.list:
        print("\nAvailable pipeline steps:\n")
        for num in STEP_ORDER:
            label, _ = STEPS[num]
            tag = str(num) if num != int(num) else str(int(num))
            suffix_map = {1.1: "1b", 1.2: "1c", 3.1: "3b"}
            tag = suffix_map.get(num, tag)
            print(f"  {tag:>3}. {label}")
        print(f"\nDefault range: {cfg.START_INDEX} -> {cfg.END_INDEX}")
        print(f"Ideas count:   {len(cfg.IDEAS)}")
        print(f"Video length:  {cfg.get_video_length_target()} (~{cfg.get_target_slide_count()} slides)")
        sys.exit(0)

    if not args.all and not args.step and args.from_step is None:
        parser.print_help()
        print("\nERROR: Specify --all, --step N, or --from-step N")
        sys.exit(1)

    if args.all:
        steps_to_run = list(STEP_ORDER)
    elif args.from_step:
        from_val = parse_step(args.from_step)
        steps_to_run = [s for s in STEP_ORDER if s >= from_val]
    else:
        steps_to_run = sorted(set(parse_step(s) for s in args.step))

    valid_steps = set(STEPS.keys())
    for s in steps_to_run:
        if s not in valid_steps:
            print(f"ERROR: Unknown step {s}. Use --list to see available steps.")
            sys.exit(1)

    step_labels = []
    suffix_map = {1.1: "1b", 1.2: "1c", 3.1: "3b"}
    for s in steps_to_run:
        step_labels.append(suffix_map.get(s, str(int(s))))

    print(f"\n  DigiTach Pipeline")
    print(f"  Steps: {step_labels}")
    print(f"  Range: {args.start} -> {args.end}")
    print(f"  Ideas: {len(cfg.IDEAS)}")
    print(
        f"  Length: {cfg.get_video_length_target()} (~{cfg.get_target_slide_count()} slides, "
        f"code budget {cfg.CODE_MAX_LINES} lines)\n"
    )

    total_t0 = time.time()
    for s in steps_to_run:
        run_step(s, args.start, args.end)
    total = time.time() - total_t0

    print(f"\n{'='*60}")
    print(f"  ALL DONE - {len(steps_to_run)} steps in {total:.1f}s")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    main()
