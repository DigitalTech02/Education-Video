"""
DigiTach YouTube Video Pipeline - Main Orchestrator
====================================================

Automates the full workflow from idea -> YouTube upload:

  Step 1: Generate code, explanations, presentations, and HTML animations (OpenAI)
  Step 2: Screen-record HTML typing animations -> MP4
  Step 3: Convert presentation PDFs -> MP4
  Step 4: Generate YouTube titles + descriptions (OpenAI)
  Step 5: Generate YouTube thumbnail images
  Step 6: Create first-slide title cards -> PDF -> MP4
  Step 7: Stitch all video segments together
  Step 8: Add background music
  Step 9: Upload to YouTube

Usage:
  python main.py --all                       # Run the entire pipeline
  python main.py --step 1                    # Run only step 1
  python main.py --step 3 --start 51 --end 60   # Run step 3 for items 51-60
  python main.py --from-step 3               # Run steps 3 through 9
  python main.py --step 1 --step 4           # Run steps 1 and 4 only
"""

import argparse
import sys
import time

import config as cfg
from pipeline import (
    step01_generate_content,
    step02_html_to_video,
    step03_pdf_to_video,
    step04_youtube_metadata,
    step05_thumbnails,
    step06_first_slide,
    step07_stitch_videos,
    step08_add_audio,
    step09_youtube_upload,
)

STEPS = {
    1: ("Generate content (OpenAI -> code, slides, HTML)", step01_generate_content),
    2: ("Record HTML animations -> MP4",                   step02_html_to_video),
    3: ("Convert presentation PDFs -> MP4",                step03_pdf_to_video),
    4: ("Generate YouTube titles & descriptions",          step04_youtube_metadata),
    5: ("Generate YouTube thumbnails",                     step05_thumbnails),
    6: ("Create first-slide title cards -> MP4",           step06_first_slide),
    7: ("Stitch video segments together",                  step07_stitch_videos),
    8: ("Add background music",                            step08_add_audio),
    9: ("Upload to YouTube",                               step09_youtube_upload),
}


def run_step(step_num: int, start: int, end: int):
    label, module = STEPS[step_num]
    print(f"\n{'='*60}")
    print(f"  STEP {step_num}: {label}")
    print(f"  Range: {start} -> {end}")
    print(f"{'='*60}\n")

    t0 = time.time()

    if step_num == 5:
        module.run()
    elif step_num in (1, 4, 6):
        module.run(start=start, end=end, ideas=cfg.IDEAS)
    else:
        module.run(start=start, end=end)

    elapsed = time.time() - t0
    print(f"\n  Step {step_num} finished in {elapsed:.1f}s")


def main():
    parser = argparse.ArgumentParser(
        description="DigiTach YouTube Video Pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--step", type=int, action="append", choices=range(1, 10),
        help="Run specific step(s). Can be repeated: --step 1 --step 4",
    )
    parser.add_argument(
        "--from-step", type=int, choices=range(1, 10), metavar="N",
        help="Run from step N through step 9",
    )
    parser.add_argument("--all", action="store_true", help="Run all 9 steps")
    parser.add_argument("--start", type=int, default=cfg.START_INDEX, help="Start index")
    parser.add_argument("--end", type=int, default=cfg.END_INDEX, help="End index")
    parser.add_argument("--list", action="store_true", help="List all steps and exit")

    args = parser.parse_args()

    if args.list:
        print("\nAvailable pipeline steps:\n")
        for num, (label, _) in STEPS.items():
            print(f"  {num}. {label}")
        print(f"\nDefault range: {cfg.START_INDEX} -> {cfg.END_INDEX}")
        print(f"Ideas count:   {len(cfg.IDEAS)}")
        sys.exit(0)

    if not args.all and not args.step and args.from_step is None:
        parser.print_help()
        print("\nERROR: Specify --all, --step N, or --from-step N")
        sys.exit(1)

    if args.all:
        steps_to_run = list(range(1, 10))
    elif args.from_step:
        steps_to_run = list(range(args.from_step, 10))
    else:
        steps_to_run = sorted(set(args.step))

    print(f"\n  DigiTach Pipeline")
    print(f"  Steps: {steps_to_run}")
    print(f"  Range: {args.start} -> {args.end}")
    print(f"  Ideas: {len(cfg.IDEAS)}\n")

    total_t0 = time.time()
    for s in steps_to_run:
        run_step(s, args.start, args.end)
    total = time.time() - total_t0

    print(f"\n{'='*60}")
    print(f"  ALL DONE - {len(steps_to_run)} steps in {total:.1f}s")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    main()
