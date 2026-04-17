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
from typing import Optional

from openai import OpenAI

import config as cfg
from pipeline.utils import typing_duration_from_file


def _ask_gpt(client: OpenAI, prompt: str, model: Optional[str] = None) -> str:
    resp = client.chat.completions.create(
        model=model or cfg.OPENAI_MODEL,
        messages=[{"role": "user", "content": prompt}],
    )
    return resp.choices[0].message.content.strip()


def _target_word_range(enriched_text: str) -> tuple[int, int]:
    """Rough spoken length so the voiceover fills the slide (not a short blurb)."""
    words_on_slide = len(enriched_text.split())
    lines = len([ln for ln in enriched_text.splitlines() if ln.strip()])
    # More lines / words on screen -> longer narration
    lo = max(110, min(260, 45 + lines * 28 + words_on_slide // 4))
    hi = min(380, lo + 100)
    return lo, hi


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

        # ── Per-slide narration + enriched visuals ───────────────────────
        expl_file = os.path.join(content_dir, f"cleaned_js_explanation_{idx}.txt")
        if os.path.exists(expl_file):
            with open(expl_file, "r", encoding="utf-8") as f:
                expl_text = f.read()

            slides = _parse_slides(expl_text)
            print(f"  Parsed {len(slides)} slides")

            narr_model = getattr(cfg, "OPENAI_NARRATION_MODEL", cfg.OPENAI_MODEL)

            for page_num, slide_text in enumerate(slides, start=1):
                # 1) Enriched on-screen text first (so narration matches what viewers read)
                visual_prompt = (
                    f"You are creating on-screen text for a programming tutorial video slide.\n\n"
                    f"Topic / series angle: {idea}\n"
                    f"Programming language: {cfg.LANGUAGE}\n\n"
                    f"Original slide content:\n---\n{slide_text}\n---\n\n"
                    f"Rewrite the slide to be RICHER and visually informative for learners.\n\n"
                    f"Rules:\n"
                    f"- Keep the same heading style (# or ##) as the original\n"
                    f"- Expand brief bullets into more descriptive sub-points\n"
                    f"- Add key terms, definitions, or short examples that belong on the slide\n"
                    f"- Use markdown: '- ' for main points, '  - ' for sub-points\n"
                    f"- Include inline code in backticks and ```python fenced blocks for multi-line examples\n"
                    f"- Aim for 6-14 lines of content so the slide is not sparse\n"
                    f"- Do NOT add slide numbers, 'Slide N:', or meta-text\n"
                    f"- Do NOT use Marp metadata (marp:true, paginate, theme, etc.)\n"
                    f"- Output ONLY the enriched slide markdown, nothing else"
                )
                enriched = _ask_gpt(client, visual_prompt)
                enriched_path = os.path.join(
                    content_dir, f"enriched_slide_{idx}_page{page_num}.txt"
                )
                with open(enriched_path, "w", encoding="utf-8") as f:
                    f.write(enriched)
                print(
                    f"  Page {page_num} enriched: {len(enriched.splitlines())} lines"
                )

                w_lo, w_hi = _target_word_range(enriched)
                narration_prompt = (
                    f"You are an experienced software architect and educator recording a "
                    f"professional tutorial. The lesson theme is: {idea}. "
                    f"Language context: {cfg.LANGUAGE}.\n\n"
                    f"The viewer sees EXACTLY this slide text (headings, bullets, and code):\n"
                    f"---\n{enriched}\n---\n\n"
                    f"Write the spoken voiceover for this slide.\n\n"
                    f"Style and length:\n"
                    f"- Professional, clear, confident — not casual vlogger tone\n"
                    f"- Speak continuously for the whole time this slide is visible: "
                    f"aim for {w_lo}–{w_hi} words (substantial, not a short summary)\n"
                    f"- Walk through the ideas on the slide in order: mirror the structure viewers see\n"
                    f"- When there is code or syntax on screen: explain purpose, data flow, and design — "
                    f"do NOT read line-by-line or dictate punctuation like a syntax parser\n"
                    f"- Connect bullets to practice: when to use this, common pitfalls, mental model\n"
                    f"- Do NOT say 'on this slide', 'as you can see', or 'bullet point'\n"
                    f"- Do NOT include stage directions, markdown, or slide numbers\n"
                    f"- Output ONLY the narration as plain spoken text"
                )
                narration = _ask_gpt(
                    client, narration_prompt, model=narr_model
                )
                out_path = os.path.join(
                    content_dir, f"slide_narration_{idx}_page{page_num}.txt"
                )
                with open(out_path, "w", encoding="utf-8") as f:
                    f.write(narration)
                print(
                    f"  Page {page_num} narration: {len(narration.split())} words "
                    f"(model {narr_model})"
                )
        else:
            print(f"  Skipping slide narration: explanation file not found")

        # ── Code narration (single script, unchanged) ────────────────────
        code_file = os.path.join(content_dir, f"cleaned_js_function_{idx}.txt")
        if os.path.exists(code_file):
            with open(code_file, "r", encoding="utf-8") as f:
                code_text = f.read()
            code_duration = int(typing_duration_from_file(code_file))

            narr_model = getattr(cfg, "OPENAI_NARRATION_MODEL", cfg.OPENAI_MODEL)
            code_word_target = max(int(code_duration * 2.2), 45)
            code_prompt = (
                f"You are an experienced software architect explaining a live coding segment "
                f"in a professional tutorial. Theme: {idea}. Language: {cfg.LANGUAGE}.\n\n"
                f"Here is the code:\n```\n{code_text}\n```\n\n"
                f"Write the spoken voiceover.\n\n"
                f"Rules:\n"
                f"- The typing animation lasts about {code_duration} seconds; "
                f"aim for roughly {code_word_target}–{code_word_target + 80} words so you keep speaking "
                f"through most of that time at a calm pace\n"
                f"- Explain architecture, intent, and data flow — not a line-by-line syntax read\n"
                f"- Name what each logical block achieves; when you show a snippet, say why it is structured that way\n"
                f"- Professional, clear tone; avoid filler and 'you know' / streamer phrasing\n"
                f"- Do NOT read identifiers or punctuation character by character\n"
                f"- Output ONLY the narration text, nothing else"
            )
            code_narration = _ask_gpt(client, code_prompt, model=narr_model)
            code_out = os.path.join(content_dir, f"code_narration_{idx}.txt")
            with open(code_out, "w", encoding="utf-8") as f:
                f.write(code_narration)
            print(f"  Code narration: {len(code_narration.split())} words (~{code_duration}s video)")
        else:
            print(f"  Skipping code narration: code file not found")

    print("\n[Step 1b] Complete.")


if __name__ == "__main__":
    run()
