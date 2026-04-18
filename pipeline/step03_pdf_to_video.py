"""
Step 3 - Generate presentation videos from slide content.

Parses the cleaned explanation text into individual slides and renders them
with a dark gradient theme, modern typography, and crossfade transitions.

Each slide's duration is set to match its per-slide narration audio
(slide_narration_{idx}_page{N}.mp3), so the voiceover always maps to
what is on screen.  Falls back to reading-time pacing when no audio exists.

If a slide_timing_{idx}_page{N}.json file exists (produced by step 1c from
[ELEM:N] markers in the narration), the renderer uses those word-position
timestamps to precisely sync the highlight with what the narrator is saying.

After generating the video, concatenates the per-slide MP3s (with silence
padding to match each slide's display time) into a single combined
slide_narration_{idx}.mp3 for use in step 3b.
"""

import json
import os
import re
import math
import subprocess
import glob

import config as cfg
from pipeline.utils import reading_time_seconds, get_audio_duration
from pipeline.renderer import generate_slide_video, render_title_card, FPS

# Lines to strip from Marp-generated explanation text
_MARP_META = re.compile(
    r"^(marp:\s*true|paginate:\s*true|theme:\s*\w+|backgroundColor:\s*.+)$", re.I
)


def _load_highlight_timing(timing_path: str, audio_dur: float,
                           slide_dur_sec: int) -> list[int] | None:
    """Convert a slide_timing JSON into per-element frame counts.

    Returns a list of frame counts (one per highlightable element) or None
    if the timing file doesn't exist or is unusable.
    """
    if not os.path.exists(timing_path):
        return None
    try:
        with open(timing_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, KeyError):
        return None

    total_words = data.get("total_words", 0)
    markers = data.get("markers", {})
    if total_words <= 0 or len(markers) < 2:
        return None

    sorted_indices = sorted(markers.keys(), key=int)
    n_elems = len(sorted_indices)
    total_frames = slide_dur_sec * FPS

    per_elem: list[int] = []
    assigned = 0
    for i, idx_str in enumerate(sorted_indices):
        word_start = markers[idx_str]
        if i < n_elems - 1:
            word_end = markers[sorted_indices[i + 1]]
        else:
            word_end = total_words
        frac = (word_end - word_start) / total_words
        frames = int(frac * total_frames)
        per_elem.append(max(frames, 1))
        assigned += per_elem[-1]

    # Adjust last element so total frames add up exactly
    diff = total_frames - sum(per_elem)
    if diff != 0 and per_elem:
        per_elem[-1] = max(per_elem[-1] + diff, 1)

    return per_elem


def _parse_slides_from_text(text: str) -> list[str]:
    """Split Marp-style explanation into individual slide texts.

    Strips Marp metadata (marp:true, paginate, theme, etc.) and markdown
    fence lines so they don't render as visible content.
    """
    slides: list[str] = []
    current: list[str] = []
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped.startswith("---"):
            if current:
                slides.append("\n".join(current))
                current = []
            continue
        if stripped.startswith("```"):
            continue
        if _MARP_META.match(stripped):
            continue
        current.append(line)
    if current:
        content = "\n".join(current).strip()
        if content:
            slides.append(content)
    return [s for s in slides if s.strip()]


def _concat_per_slide_audio(idx: int, slide_count: int,
                            durations: list[int], content_dir: str):
    """Concatenate per-slide MP3s into one combined file, padding each to its
    slide's display duration with silence so the audio stays in sync."""
    parts: list[str] = []
    concat_dir = os.path.join(content_dir, f"_tmp_concat_{idx}")
    os.makedirs(concat_dir, exist_ok=True)

    for page_num in range(1, slide_count + 1):
        page_mp3 = os.path.join(
            content_dir, f"slide_narration_{idx}_page{page_num}.mp3"
        )
        dur = durations[page_num - 1]
        padded = os.path.join(concat_dir, f"page{page_num}_padded.mp3")

        if os.path.exists(page_mp3):
            # Pad this clip to exactly `dur` seconds with silence
            cmd = [
                cfg.FFMPEG_PATH, "-y",
                "-i", page_mp3,
                "-af", f"apad=whole_dur={dur}",
                "-t", str(dur),
                "-c:a", "libmp3lame", "-b:a", "128k",
                "-ar", "44100", "-ac", "2",
                padded,
            ]
            subprocess.run(cmd, check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            # No audio for this slide -- generate silence
            cmd = [
                cfg.FFMPEG_PATH, "-y",
                "-f", "lavfi", "-i",
                f"anullsrc=channel_layout=stereo:sample_rate=44100",
                "-t", str(dur),
                "-c:a", "libmp3lame", "-b:a", "128k",
                padded,
            ]
            subprocess.run(cmd, check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        parts.append(padded)

    # Concatenate all padded parts
    list_file = os.path.join(concat_dir, "list.txt")
    with open(list_file, "w") as f:
        for p in parts:
            f.write(f"file '{p}'\n")

    combined = os.path.join(content_dir, f"slide_narration_{idx}.mp3")
    cmd = [
        cfg.FFMPEG_PATH, "-y",
        "-f", "concat", "-safe", "0",
        "-i", list_file,
        "-c:a", "libmp3lame", "-b:a", "128k",
        "-ar", "44100", "-ac", "2",
        combined,
    ]
    subprocess.run(cmd, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # Clean up temp files
    for p in parts:
        os.remove(p)
    os.remove(list_file)
    os.rmdir(concat_dir)

    print(f"  Combined narration: {combined}")


def run(start: int = None, end: int = None):
    start = start or cfg.START_INDEX
    end = end or cfg.END_INDEX
    content_dir = str(cfg.CONTENT_DIR)
    out_dir = str(cfg.PDF_VIDEO_DIR)
    os.makedirs(out_dir, exist_ok=True)

    for idx in range(start, end + 1):
        expl_file = os.path.join(content_dir, f"cleaned_js_explanation_{idx}.txt")
        video_file = os.path.join(out_dir, f"presentation_{idx}.mp4")

        if not os.path.exists(expl_file):
            print(f"[Step 3] Skipping {idx}: explanation file not found")
            continue

        print(f"\n[Step 3] {idx}/{end}: rendering presentation video...")

        with open(expl_file, "r", encoding="utf-8") as f:
            text = f.read()

        slides = _parse_slides_from_text(text)
        if not slides:
            print(f"  Skipping {idx}: no slides parsed")
            continue

        print(f"  {len(slides)} slides parsed")

        # Load enriched slide visuals (if available) for richer on-screen content
        render_slides: list[str] = []
        for page_num in range(1, len(slides) + 1):
            enriched_path = os.path.join(
                content_dir, f"enriched_slide_{idx}_page{page_num}.txt"
            )
            if os.path.exists(enriched_path):
                with open(enriched_path, "r", encoding="utf-8") as ef:
                    enriched_text = ef.read().strip()
                if enriched_text:
                    render_slides.append(enriched_text)
                else:
                    render_slides.append(slides[page_num - 1])
            else:
                render_slides.append(slides[page_num - 1])

        enriched_count = sum(
            1 for p in range(len(slides))
            if os.path.exists(os.path.join(content_dir, f"enriched_slide_{idx}_page{p+1}.txt"))
        )
        if enriched_count:
            print(f"  Using enriched visuals for {enriched_count}/{len(slides)} slides")

        # Determine per-slide durations from their individual narration MP3s
        durations: list[int] = []
        audio_durs: list[float] = []
        has_per_slide_audio = False

        for page_num in range(1, len(slides) + 1):
            page_mp3 = os.path.join(
                content_dir, f"slide_narration_{idx}_page{page_num}.mp3"
            )
            reading_dur = reading_time_seconds(render_slides[page_num - 1])

            if os.path.exists(page_mp3):
                audio_dur = get_audio_duration(page_mp3)
                dur = max(reading_dur, math.ceil(audio_dur) + 1)
                has_per_slide_audio = True
            else:
                audio_dur = 0.0
                dur = reading_dur

            durations.append(dur)
            audio_durs.append(audio_dur)

        total = sum(durations)
        if has_per_slide_audio:
            print(f"  Per-slide audio pacing: {total}s total")
        else:
            print(f"  Reading-time pacing: {total}s total")

        # Load per-element timing from [ELEM:N] markers if available
        highlight_timings: list[list[int] | None] = []
        timing_count = 0
        for page_num in range(1, len(slides) + 1):
            timing_path = os.path.join(
                content_dir, f"slide_timing_{idx}_page{page_num}.json"
            )
            ht = _load_highlight_timing(
                timing_path, audio_durs[page_num - 1],
                durations[page_num - 1]
            )
            highlight_timings.append(ht)
            if ht is not None:
                timing_count += 1

        if timing_count:
            print(f"  Element timing data for {timing_count}/{len(slides)} slides")

        # Build an intro title card from the first slide heading
        first_heading = ""
        for line in render_slides[0].split("\n"):
            stripped = line.strip()
            if stripped.startswith("# "):
                first_heading = stripped[2:].strip()
                break
            elif stripped.startswith("## "):
                first_heading = stripped[3:].strip()
                break
        if not first_heading:
            first_heading = render_slides[0].split("\n")[0].strip()[:60]

        intro_frame = render_title_card(first_heading, video_idx=idx)

        generate_slide_video(render_slides, video_file, durations=durations,
                             video_idx=idx,
                             highlight_timings=highlight_timings,
                             intro_frame=intro_frame, intro_seconds=3)
        print(f"  Saved: {video_file}")

        # Concatenate per-slide audio into one combined file for step 3b
        if has_per_slide_audio:
            _concat_per_slide_audio(idx, len(slides), durations, content_dir)

    print("\n[Step 3] Complete.")


if __name__ == "__main__":
    run()
