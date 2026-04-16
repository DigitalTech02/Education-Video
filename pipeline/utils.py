"""Shared utilities used across multiple pipeline steps."""

import os
import math
import subprocess
import fitz  # PyMuPDF
import cv2

import config as cfg


# ── File helpers ────────────────────────────────────────────────────────────

def strip_first_last_lines(input_file: str, output_file: str, top: int = 1, bottom: int = 2):
    """Remove the first `top` and last `bottom` lines from a text file (strip markdown fences)."""
    with open(input_file, "r", encoding="utf-8") as f:
        lines = f.readlines()

    if len(lines) > top + bottom:
        lines = lines[top:-bottom]
    else:
        lines = []

    with open(output_file, "w", encoding="utf-8") as f:
        f.writelines(lines)


def escape_js_string(s: str) -> str:
    """Escape a string so it can be safely embedded inside a JS double-quoted string."""
    return (
        s.replace("\\", "\\\\")
         .replace('"', '\\"')
         .replace("'", "\\'")
         .replace("`", "\\`")
         .replace("\n", "\\n")
    )


# ── PDF → Video (reusable across presentation & first-slide steps) ──────────

def pdf_to_images_and_text(pdf_path: str, temp_folder: str) -> list[dict]:
    os.makedirs(temp_folder, exist_ok=True)
    doc = fitz.open(pdf_path)
    pages = []
    for i in range(len(doc)):
        page = doc.load_page(i)
        pix = page.get_pixmap()
        img_path = os.path.join(temp_folder, f"page_{i + 1}.png")
        pix.save(img_path)
        pages.append({"image_path": img_path, "text": page.get_text()})
    doc.close()
    return pages


def reading_time_seconds(text: str, wpm: int = None, minimum: int = None) -> int:
    wpm = wpm or cfg.WORDS_PER_MINUTE
    minimum = minimum or cfg.MIN_SLIDE_SECONDS
    words = len(text.split())
    seconds = math.ceil(words / (wpm / 60))
    return max(seconds, minimum)


def images_to_video(page_data: list[dict], output_path: str, fps: int = None):
    fps = fps or cfg.PDF_VIDEO_FPS
    first = cv2.imread(page_data[0]["image_path"])
    h, w, _ = first.shape
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(output_path, fourcc, fps, (w, h))
    for page in page_data:
        img = cv2.imread(page["image_path"])
        for _ in range(fps * page["display_time"]):
            writer.write(img)
    writer.release()


def pdf_to_video(pdf_path: str, output_video: str, temp_folder: str = "temp_images"):
    """Full pipeline: PDF → page images → video with per-slide reading time."""
    print(f"  [pdf->video] {pdf_path}")
    pages = pdf_to_images_and_text(pdf_path, temp_folder)
    for p in pages:
        p["display_time"] = reading_time_seconds(p["text"])
    images_to_video(pages, output_video)
    for f in os.listdir(temp_folder):
        os.remove(os.path.join(temp_folder, f))
    os.rmdir(temp_folder)
    print(f"  [pdf->video] saved {output_video}")


def pdf_to_video_synced(pdf_path: str, output_video: str, audio_duration: float,
                        temp_folder: str = "temp_images"):
    """PDF -> video with total duration matched to narration audio length."""
    print(f"  [pdf->video synced] {pdf_path} ({audio_duration:.1f}s audio)")
    pages = pdf_to_images_and_text(pdf_path, temp_folder)

    total_words = sum(len(p["text"].split()) for p in pages)
    for p in pages:
        words = len(p["text"].split())
        proportion = words / total_words if total_words > 0 else 1 / len(pages)
        p["display_time"] = max(int(audio_duration * proportion), 1)

    images_to_video(pages, output_video)
    for f_name in os.listdir(temp_folder):
        os.remove(os.path.join(temp_folder, f_name))
    os.rmdir(temp_folder)
    print(f"  [pdf->video synced] saved {output_video}")


# ── Marp helpers ────────────────────────────────────────────────────────────

def marp_md_to_pdf(md_path: str, pdf_path: str = None):
    pdf_path = pdf_path or md_path.replace(".md", ".pdf")
    cmd = ["marp", "--no-stdin", md_path, "--pdf", "-o", pdf_path]
    subprocess.run(cmd, check=True, shell=True)
    print(f"  [marp] {pdf_path}")


# ── Typing duration calculator ──────────────────────────────────────────────

def typing_duration_from_file(filepath: str) -> float:
    """Calculate how long the HTML typing animation will take for a given code file."""
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
    lines = [l for l in content.splitlines() if l.strip()]
    chars = sum(len(l) for l in lines)
    duration = (chars * cfg.TYPING_SPEED_SEC) + ((len(lines) - 1) * cfg.LINE_PAUSE_SEC) + 7
    return duration


# ── Audio helpers ───────────────────────────────────────────────────────────

def get_audio_duration(mp3_path: str) -> float:
    """Get the duration of an audio file in seconds using ffprobe."""
    cmd = [
        cfg.FFPROBE_PATH,
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        mp3_path,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    return float(result.stdout.strip())


def mix_audio_into_video(video_path: str, audio_path: str, output_path: str):
    """Overlay an audio track onto a video, replacing any existing audio.

    Pads narration with silence to video length and normalizes to stereo 44100Hz.
    """
    cmd = [
        cfg.FFMPEG_PATH, "-y",
        "-i", video_path,
        "-i", audio_path,
        "-filter_complex", "[1:a]apad,aresample=44100,pan=stereo|FL=c0|FR=c0[a]",
        "-map", "0:v:0",
        "-map", "[a]",
        "-c:v", "copy",
        "-c:a", "aac",
        "-b:a", "192k", "-ar", "44100", "-ac", "2",
        "-shortest",
        output_path,
    ]
    subprocess.run(cmd, check=True)


# ── FFmpeg helpers ──────────────────────────────────────────────────────────

def _has_audio_stream(video_path: str) -> bool:
    """Check whether a video file contains an audio stream."""
    cmd = [
        cfg.FFPROBE_PATH,
        "-v", "error",
        "-select_streams", "a",
        "-show_entries", "stream=codec_type",
        "-of", "csv=p=0",
        video_path,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    return "audio" in result.stdout


def reencode_video(input_video: str, output_video: str,
                   resolution: str = None, fps: int = None):
    resolution = resolution or cfg.STITCH_RESOLUTION
    fps = fps or cfg.STITCH_FPS
    has_audio = _has_audio_stream(input_video)

    cmd = [
        cfg.FFMPEG_PATH, "-y",
        "-i", input_video,
    ]

    if not has_audio:
        cmd += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"]

    cmd += [
        "-vf", f"scale={resolution}",
        "-r", str(fps),
        "-c:v", "libx264", "-crf", "23", "-preset", "medium",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
    ]

    if not has_audio:
        cmd += ["-map", "0:v:0", "-map", "1:a:0", "-shortest"]

    cmd.append(output_video)
    subprocess.run(cmd, check=True)
