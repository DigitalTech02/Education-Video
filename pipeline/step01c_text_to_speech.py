"""
Step 1c - Convert narration scripts to audio via OpenAI TTS.

Converts per-slide narration files (slide_narration_{idx}_page{N}.txt)
and the code narration file (code_narration_{idx}.txt) to MP3 audio.

OpenAI Speech API limits `input` to 4096 characters; long scripts are split
into chunks, synthesized, then concatenated with ffmpeg.

Output:
  - slide_narration_{idx}_page{N}.mp3  (one per slide)
  - code_narration_{idx}.mp3
"""

import os
import glob
import shutil
import subprocess
import tempfile
import time

from openai import APIConnectionError, APITimeoutError, OpenAI, RateLimitError

import config as cfg

# API hard limit is 4096; stay under for safety margin
TTS_MAX_INPUT_CHARS = 4000

# Transient DNS / network drops (e.g. getaddrinfo failed) — retry with backoff
TTS_MAX_RETRIES = 6
TTS_RETRY_BASE_SEC = 2.0


def _chunks_for_tts(text: str, max_chars: int = TTS_MAX_INPUT_CHARS) -> list[str]:
    """Split text into segments each under max_chars, preferring paragraph/sentence breaks."""
    text = text.strip()
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]
    chunks: list[str] = []
    remaining = text
    while remaining:
        if len(remaining) <= max_chars:
            chunks.append(remaining)
            break
        window = remaining[:max_chars]
        cut = window.rfind("\n\n")
        if cut < max_chars // 3:
            cut = window.rfind("\n")
        if cut < max_chars // 3:
            cut = window.rfind(". ")
        if cut < max_chars // 3:
            cut = window.rfind(" ")
        if cut <= 0:
            cut = max_chars
        piece = remaining[:cut].strip()
        remaining = remaining[cut:].strip()
        if piece:
            chunks.append(piece)
    return chunks


def _synthesize(client: OpenAI, text: str, output_file: str) -> None:
    """Convert plain text to MP3 via OpenAI TTS (single request; text must be short)."""
    last_err: Exception | None = None
    for attempt in range(TTS_MAX_RETRIES):
        try:
            response = client.audio.speech.create(
                model=cfg.TTS_MODEL,
                voice=cfg.TTS_VOICE,
                speed=cfg.TTS_SPEAKING_RATE,
                input=text,
            )
            response.stream_to_file(output_file)
            return
        except (APIConnectionError, APITimeoutError, RateLimitError) as e:
            last_err = e
            if attempt >= TTS_MAX_RETRIES - 1:
                break
            wait = TTS_RETRY_BASE_SEC * (2**attempt)
            print(
                f"  TTS transient error ({type(e).__name__}), "
                f"retry {attempt + 2}/{TTS_MAX_RETRIES} in {wait:.0f}s..."
            )
            time.sleep(wait)
    assert last_err is not None
    raise last_err


def _concat_mp3s(part_files: list[str], output_file: str) -> None:
    """Concatenate MP3 segments with ffmpeg (audio concat filter; re-encodes)."""
    n = len(part_files)
    if n == 0:
        return
    if n == 1:
        shutil.copy2(part_files[0], output_file)
        return
    cmd = [cfg.FFMPEG_PATH, "-y"]
    for p in part_files:
        cmd.extend(["-i", p])
    ins = "".join(f"[{i}:a]" for i in range(n))
    filt = f"{ins}concat=n={n}:v=0:a=1[aout]"
    cmd.extend(
        [
            "-filter_complex",
            filt,
            "-map",
            "[aout]",
            "-c:a",
            "libmp3lame",
            "-b:a",
            "128k",
            output_file,
        ]
    )
    subprocess.run(
        cmd,
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def synthesize_to_mp3(client: OpenAI, text: str, output_file: str) -> int:
    """TTS for arbitrary length: chunks if needed, then concatenates. Returns chunk count."""
    chunks = _chunks_for_tts(text)
    if not chunks:
        return 0
    if len(chunks) == 1:
        _synthesize(client, chunks[0], output_file)
        return 1
    tmpdir = tempfile.mkdtemp(prefix="tts_chunk_")
    try:
        part_paths = []
        for i, ch in enumerate(chunks):
            part = os.path.join(tmpdir, f"part{i:03d}.mp3")
            _synthesize(client, ch, part)
            part_paths.append(part)
        _concat_mp3s(part_paths, output_file)
        return len(chunks)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def run(start: int = None, end: int = None):
    start = start or cfg.START_INDEX
    end = end or cfg.END_INDEX
    content_dir = str(cfg.CONTENT_DIR)

    client = OpenAI(api_key=cfg.OPENAI_API_KEY)

    for idx in range(start, end + 1):
        print(f"\n[Step 1c] {idx}/{end}: converting narration to audio (OpenAI TTS)...")

        # Per-slide narration files
        page_pattern = os.path.join(content_dir, f"slide_narration_{idx}_page*.txt")
        page_files = sorted(glob.glob(page_pattern))

        for txt_file in page_files:
            mp3_file = txt_file.replace(".txt", ".mp3")
            with open(txt_file, "r", encoding="utf-8") as f:
                text = f.read().strip()
            if not text:
                print(f"  Skipping {os.path.basename(txt_file)}: empty")
                continue
            nchunks = synthesize_to_mp3(client, text, mp3_file)
            size_kb = os.path.getsize(mp3_file) / 1024
            extra = f" [{nchunks} TTS segments]" if nchunks > 1 else ""
            print(f"  {os.path.basename(mp3_file)} ({size_kb:.0f} KB){extra}")

        if not page_files:
            print(f"  No per-slide narration files found for {idx}")

        # Code narration (single file)
        code_txt = os.path.join(content_dir, f"code_narration_{idx}.txt")
        code_mp3 = os.path.join(content_dir, f"code_narration_{idx}.mp3")
        if os.path.exists(code_txt):
            with open(code_txt, "r", encoding="utf-8") as f:
                text = f.read().strip()
            if text:
                nchunks = synthesize_to_mp3(client, text, code_mp3)
                size_kb = os.path.getsize(code_mp3) / 1024
                extra = f" [{nchunks} TTS segments]" if nchunks > 1 else ""
                print(f"  code_narration_{idx}.mp3 ({size_kb:.0f} KB){extra}")

    print("\n[Step 1c] Complete.")


if __name__ == "__main__":
    run()
