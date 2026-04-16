"""
Step 1b - Generate per-slide and per-code narration scripts via OpenAI.

For each idea, parses the explanation into individual slides, then asks GPT
to write a short spoken narration for EACH slide separately.  This ensures
the voiceover maps 1-to-1 with what is displayed on screen.

Output:
  - slide_narration_{idx}_page{N}.txt  (one per slide)
  - code_narration_{idx}.txt           (single script for code animation)
"""

import os
import re
from openai import OpenAI

import config as cfg
from pipeline.utils import typing_duration_from_file


def _ask_gpt(client: OpenAI, prompt: str) -> str:
    resp = client.chat.completions.create(
        model=cfg.OPENAI_MODEL,
        messages=[{"role": "user", "content": prompt}],
    )
    return resp.choices[0].message.content.strip()


_MARP_META = re.compile(
    r"^(marp:\s*true|paginate:\s*true|theme:\s*\w+|backgroundColor:\s*.+)$", re.I
)


def _parse_slides(text: str) -> list[str]:
    """Split Marp-style text into individual slide content strings."""
    slides = []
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


def run(start: int = None, end: int = None, ideas: list[str] = None):
    start = start or cfg.START_INDEX
    end = end or cfg.END_INDEX
    ideas = ideas or cfg.IDEAS
    content_dir = str(cfg.CONTENT_DIR)

    client = OpenAI(api_key=cfg.OPENAI_API_KEY)

    for offset, idea in enumerate(ideas):
        idx = start + offset
        if idx > end:
            break

        print(f"\n[Step 1b] {idx}/{end}: generating narration scripts...")

        # ── Per-slide narration ──────────────────────────────────────────
        expl_file = os.path.join(content_dir, f"cleaned_js_explanation_{idx}.txt")
        if os.path.exists(expl_file):
            with open(expl_file, "r", encoding="utf-8") as f:
                expl_text = f.read()

            slides = _parse_slides(expl_text)
            print(f"  Parsed {len(slides)} slides")

            for page_num, slide_text in enumerate(slides, start=1):
                prompt = (
                    f"You are a friendly tech YouTuber narrating a tutorial video about: {idea}\n\n"
                    f"Write a SHORT spoken voiceover for this single slide:\n"
                    f"---\n{slide_text}\n---\n\n"
                    f"Rules:\n"
                    f"- 2 to 5 sentences, natural spoken English for beginners\n"
                    f"- Explain or expand on the bullet points shown\n"
                    f"- Do NOT say 'on this slide' or 'as you can see'\n"
                    f"- Do NOT include formatting, stage directions, or slide numbers\n"
                    f"- Output ONLY the narration text, nothing else"
                )
                narration = _ask_gpt(client, prompt)
                out_path = os.path.join(
                    content_dir, f"slide_narration_{idx}_page{page_num}.txt"
                )
                with open(out_path, "w", encoding="utf-8") as f:
                    f.write(narration)
                print(f"  Page {page_num}: {len(narration.split())} words")
        else:
            print(f"  Skipping slide narration: explanation file not found")

        # ── Code narration (single script, unchanged) ────────────────────
        code_file = os.path.join(content_dir, f"cleaned_js_function_{idx}.txt")
        if os.path.exists(code_file):
            with open(code_file, "r", encoding="utf-8") as f:
                code_text = f.read()
            code_duration = int(typing_duration_from_file(code_file))

            code_prompt = (
                f"You are a friendly tech YouTuber explaining code in a tutorial video.\n"
                f"Write a spoken voiceover script that explains this code:\n\n"
                f"```\n{code_text}\n```\n\n"
                f"Rules:\n"
                f"- The code typing animation lasts about {code_duration} seconds\n"
                f"- Write narration that fits within that time "
                f"(roughly {max(code_duration * 2 // 3, 30)} words at speaking pace)\n"
                f"- Explain what each part of the code does in simple terms\n"
                f"- Write it as natural spoken English for beginners\n"
                f"- Do NOT read the code character by character, explain the logic\n"
                f"- Output ONLY the narration text, nothing else"
            )
            code_narration = _ask_gpt(client, code_prompt)
            code_out = os.path.join(content_dir, f"code_narration_{idx}.txt")
            with open(code_out, "w", encoding="utf-8") as f:
                f.write(code_narration)
            print(f"  Code narration: {len(code_narration.split())} words (~{code_duration}s video)")
        else:
            print(f"  Skipping code narration: code file not found")

    print("\n[Step 1b] Complete.")


if __name__ == "__main__":
    run()
