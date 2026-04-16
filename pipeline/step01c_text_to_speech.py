"""
Step 1c - Convert narration scripts to audio via OpenAI TTS.

Converts per-slide narration files (slide_narration_{idx}_page{N}.txt)
and the code narration file (code_narration_{idx}.txt) to MP3 audio.

Output:
  - slide_narration_{idx}_page{N}.mp3  (one per slide)
  - code_narration_{idx}.mp3
"""

import os
import glob
from openai import OpenAI

import config as cfg


def _synthesize(client: OpenAI, text: str, output_file: str):
    """Convert plain text to MP3 via OpenAI TTS."""
    response = client.audio.speech.create(
        model=cfg.TTS_MODEL,
        voice=cfg.TTS_VOICE,
        speed=cfg.TTS_SPEAKING_RATE,
        input=text,
    )
    response.stream_to_file(output_file)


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
            _synthesize(client, text, mp3_file)
            size_kb = os.path.getsize(mp3_file) / 1024
            print(f"  {os.path.basename(mp3_file)} ({size_kb:.0f} KB)")

        if not page_files:
            print(f"  No per-slide narration files found for {idx}")

        # Code narration (single file)
        code_txt = os.path.join(content_dir, f"code_narration_{idx}.txt")
        code_mp3 = os.path.join(content_dir, f"code_narration_{idx}.mp3")
        if os.path.exists(code_txt):
            with open(code_txt, "r", encoding="utf-8") as f:
                text = f.read().strip()
            if text:
                _synthesize(client, text, code_mp3)
                size_kb = os.path.getsize(code_mp3) / 1024
                print(f"  code_narration_{idx}.mp3 ({size_kb:.0f} KB)")

    print("\n[Step 1c] Complete.")


if __name__ == "__main__":
    run()
