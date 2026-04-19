"""
Step 1c - Convert narration scripts to audio via OpenAI TTS.

Converts per-slide narration files (slide_narration_{idx}_page{N}.txt)
and the code narration file (code_narration_{idx}.txt) to MP3 audio.

Before TTS, [ELEM:N] markers are extracted to build a timing map that
maps each on-screen element to its word-position in the narration.  This
is saved as slide_timing_{idx}_page{N}.json for use at render time.

OpenAI Speech API limits `input` to 4096 characters; long scripts are split
into chunks, synthesized, then concatenated with ffmpeg.

Output:
  - slide_narration_{idx}_page{N}.mp3  (one per slide)
  - slide_timing_{idx}_page{N}.json    (element word-position map)
  - code_narration_{idx}.mp3
  - outro_narration_{idx}.mp3
"""

import json
import os
import glob
import re as _re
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


PAUSE_SILENCE_SEC = 0.5

_ELEM_RE = _re.compile(r"\[ELEM:(\d+)\]")


def _extract_elem_markers(text: str) -> tuple[str, dict]:
    """Extract [ELEM:N] markers and record their word-index positions.

    Returns (cleaned_text, timing_dict) where timing_dict is:
        {"total_words": int, "markers": {"0": word_idx, "1": word_idx, ...}}
    If no markers are found, timing_dict is empty.

    Word index is the 0-based count of whitespace-separated tokens BEFORE
    the marker in the cleaned (marker-free) text stream.
    """
    if not _ELEM_RE.search(text):
        return text, {}

    markers: dict[str, int] = {}
    tokens = text.split()
    cleaned_tokens: list[str] = []

    for tok in tokens:
        m = _ELEM_RE.search(tok)
        if m:
            elem_idx = m.group(1)
            markers[elem_idx] = len(cleaned_tokens)
            remainder = _ELEM_RE.sub("", tok).strip()
            if remainder:
                cleaned_tokens.append(remainder)
        else:
            cleaned_tokens.append(tok)

    cleaned_text = " ".join(cleaned_tokens)
    total_words = len(cleaned_tokens)

    timing = {"total_words": total_words, "markers": markers}
    return cleaned_text, timing


def _strip_pause_markers(text: str) -> tuple[str, list[int]]:
    """Remove [pause] markers from text and record their character positions.

    Returns (cleaned_text, list_of_char_offsets_where_pauses_were).
    The positions are approximate — they tell synthesize_with_pauses where
    to insert silence segments after TTS.
    """
    import re
    positions = []
    clean = ""
    for part in re.split(r"\[pause\]", text, flags=re.IGNORECASE):
        if clean:
            positions.append(len(clean))
        clean += part
    return clean.strip(), positions


def _insert_pauses(mp3_path: str, pause_count: int, pause_sec: float = PAUSE_SILENCE_SEC):
    """If there were [pause] markers, we approximate by adding silence at the end.

    A precise per-position insertion would require splitting the TTS output at
    exact timestamps — impractical without word-level alignment. Instead, the
    narration prompts use [pause] sparingly (2-3 per slide) and the TTS engine's
    natural pacing handles most of the rhythm. We add a brief overall silence pad
    proportional to pause count to compensate for the removed marker text.
    """
    if pause_count <= 0 or not os.path.exists(mp3_path):
        return
    total_pad = pause_sec * pause_count
    padded = mp3_path + ".padded.mp3"
    cmd = [
        cfg.FFMPEG_PATH, "-y",
        "-i", mp3_path,
        "-af", f"apad=pad_dur={total_pad}",
        "-c:a", "libmp3lame", "-b:a", "128k",
        padded,
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    os.replace(padded, mp3_path)


def run(start: int = None, end: int = None):
    start = start or cfg.START_INDEX
    end = end or cfg.END_INDEX
    content_dir = str(cfg.CONTENT_DIR)

    client = OpenAI(api_key=cfg.OPENAI_API_KEY)

    for idx in range(start, end + 1):
        print(f"\n[Step 1c] {idx}/{end}: converting narration to audio (OpenAI TTS)...")

        page_pattern = os.path.join(content_dir, f"slide_narration_{idx}_page*.txt")
        page_files = sorted(glob.glob(page_pattern))

        for txt_file in page_files:
            mp3_file = txt_file.replace(".txt", ".mp3")
            timing_file = txt_file.replace(
                "slide_narration_", "slide_timing_"
            ).replace(".txt", ".json")

            with open(txt_file, "r", encoding="utf-8") as f:
                text = f.read().strip()
            if not text:
                print(f"  Skipping {os.path.basename(txt_file)}: empty")
                continue

            text_after_elem, timing = _extract_elem_markers(text)
            if timing:
                with open(timing_file, "w", encoding="utf-8") as tf:
                    json.dump(timing, tf)

            clean_text, pauses = _strip_pause_markers(text_after_elem)
            nchunks = synthesize_to_mp3(client, clean_text, mp3_file)
            if pauses:
                _insert_pauses(mp3_file, len(pauses))
            size_kb = os.path.getsize(mp3_file) / 1024
            extra = f" [{nchunks} TTS segments]" if nchunks > 1 else ""
            if pauses:
                extra += f" [{len(pauses)} pauses]"
            if timing:
                extra += f" [{len(timing['markers'])} elem markers]"
            print(f"  {os.path.basename(mp3_file)} ({size_kb:.0f} KB){extra}")

        if not page_files:
            print(f"  No per-slide narration files found for {idx}")

        code_txt = os.path.join(content_dir, f"code_narration_{idx}.txt")
        code_mp3 = os.path.join(content_dir, f"code_narration_{idx}.mp3")
        if os.path.exists(code_txt):
            with open(code_txt, "r", encoding="utf-8") as f:
                text = f.read().strip()
            if text:
                clean_text, pauses = _strip_pause_markers(text)
                nchunks = synthesize_to_mp3(client, clean_text, code_mp3)
                if pauses:
                    _insert_pauses(code_mp3, len(pauses))
                size_kb = os.path.getsize(code_mp3) / 1024
                extra = f" [{nchunks} TTS segments]" if nchunks > 1 else ""
                print(f"  code_narration_{idx}.mp3 ({size_kb:.0f} KB){extra}")

        outro_txt = os.path.join(content_dir, f"outro_narration_{idx}.txt")
        outro_mp3 = os.path.join(content_dir, f"outro_narration_{idx}.mp3")
        if os.path.exists(outro_txt):
            with open(outro_txt, "r", encoding="utf-8") as f:
                text = f.read().strip()
            if text:
                clean_text, pauses = _strip_pause_markers(text)
                nchunks = synthesize_to_mp3(client, clean_text, outro_mp3)
                if pauses:
                    _insert_pauses(outro_mp3, len(pauses))
                size_kb = os.path.getsize(outro_mp3) / 1024
                extra = f" [{nchunks} TTS segments]" if nchunks > 1 else ""
                print(f"  outro_narration_{idx}.mp3 ({size_kb:.0f} KB){extra}")

    print("\n[Step 1c] Complete.")


if __name__ == "__main__":
    run()
