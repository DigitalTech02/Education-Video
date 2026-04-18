"""
Step 1b - Generate per-slide and per-code narration scripts via OpenAI.

For each idea, parses the explanation into individual slides, then asks GPT
to write a short spoken narration for EACH slide separately.  This ensures
the voiceover maps 1-to-1 with what is displayed on screen.

The narration includes [ELEM:N] markers that indicate when the narrator
transitions between on-screen elements, enabling precise highlight sync.

After narration, a GPT call generates an SVG infographic for each slide.
The SVG is converted to PNG via svglib+reportlab and saved alongside the content.

Output:
  - enriched_slide_{idx}_page{N}.txt   (richer on-screen visuals)
  - slide_narration_{idx}_page{N}.txt  (one per slide, with [ELEM:N] markers)
  - code_narration_{idx}.txt           (single script for code animation)
  - infographic_{idx}_page{N}.svg      (GPT-designed diagram)
  - infographic_{idx}_page{N}.png      (rasterised at 462x860 for compositing)
"""

import os
import re
from typing import Optional

from openai import OpenAI

import config as cfg
from pipeline.utils import typing_duration_from_file


def _list_highlightable_elements(enriched_text: str) -> list[dict]:
    """Parse enriched slide text into numbered non-code elements.

    Uses the same parsing logic as renderer._parse_slide_content so the
    element indices match exactly at render time.
    """
    elements: list[dict] = []
    in_code = False
    for line in enriched_text.split("\n"):
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        if stripped.startswith("# "):
            elements.append({"type": "h1", "text": stripped[2:]})
        elif stripped.startswith("## "):
            elements.append({"type": "h2", "text": stripped[3:]})
        elif stripped.startswith("### "):
            elements.append({"type": "h3", "text": stripped[4:]})
        elif stripped.startswith("> "):
            elements.append({"type": "blockquote", "text": stripped[2:]})
        elif re.match(r"^\s{2,}[-*]\s", line):
            elements.append({"type": "sub_bullet", "text": stripped.lstrip("-* ")})
        elif stripped.startswith("- ") or stripped.startswith("* "):
            elements.append({"type": "bullet", "text": stripped[2:]})
        else:
            elements.append({"type": "body", "text": stripped})
    return elements


def _build_element_list_text(elements: list[dict]) -> str:
    """Build a human-readable numbered list of elements for the GPT prompt."""
    lines = []
    for i, elem in enumerate(elements):
        preview = elem["text"][:80] + ("..." if len(elem["text"]) > 80 else "")
        lines.append(f"  Element {i}: [{elem['type']}] \"{preview}\"")
    return "\n".join(lines)


def _ask_gpt(client: OpenAI, prompt: str, model: Optional[str] = None) -> str:
    resp = client.chat.completions.create(
        model=model or cfg.OPENAI_MODEL,
        messages=[{"role": "user", "content": prompt}],
    )
    return resp.choices[0].message.content.strip()


def _generate_infographic(client: OpenAI, enriched_text: str,
                          accent_hex: str, theme_bg_hex: str,
                          svg_path: str, png_path: str) -> bool:
    """Ask GPT to design an SVG infographic and convert it to PNG.

    Returns True on success, False on failure (slide renders full-width).
    """
    if not getattr(cfg, "SHOW_SLIDE_INFOGRAPHIC", True):
        return False

    model = getattr(cfg, "INFOGRAPHIC_MODEL", cfg.OPENAI_MODEL)

    prompt = (
        "You are an infographic designer for a programming tutorial video. "
        "Your job is to create a CONCEPTUAL VISUAL DIAGRAM that captures "
        "the essence of what this slide teaches — like an illustration in "
        "a textbook, NOT a copy of the slide text.\n\n"
        "The slide teaches:\n"
        "---\n"
        f"{enriched_text}\n"
        "---\n\n"
        "WHAT TO DRAW — think like a visual educator:\n"
        "- Show the MENTAL MODEL a learner should have after reading this slide\n"
        "- If the concept involves data structures: draw colorful boxes, "
        "arrows showing how data moves, before/after states\n"
        "- If the concept involves a process: draw a flowchart with numbered "
        "steps, decision diamonds, colored arrows\n"
        "- If the concept involves comparison: draw side-by-side panels with "
        "contrasting colors (green for good, red for bad) and icons\n"
        "- If the concept involves performance: draw bar charts, size "
        "comparisons, speedometer-like gauges\n"
        "- If the concept involves memory/variables: draw memory cells, "
        "pointers, stack frames as colorful labeled boxes\n"
        "- Use ICONS and SYMBOLS (checkmarks, X marks, arrows, lightning "
        "bolts, gears, locks) drawn with simple SVG shapes\n"
        "- Add short LABELS (2-4 words max) — not paragraphs\n\n"
        "CRITICAL — DO NOT:\n"
        "- Do NOT repeat code from the slide — no code snippets at all\n"
        "- Do NOT copy bullet points or headings from the slide\n"
        "- Do NOT write long text — this is a VISUAL diagram, not a text panel\n"
        "- Do NOT just put a title and a single shape — make it rich and "
        "informative\n\n"
        "STYLE:\n"
        f"- SVG viewBox=\"0 0 462 860\", width=\"462\" height=\"860\"\n"
        f"- Background: {theme_bg_hex}\n"
        f"- Primary accent: {accent_hex}\n"
        "- Use a COLORFUL palette: the accent color plus 2-3 complementary "
        "colors (e.g. warm orange #FF8C42, soft green #6BCB77, light purple "
        "#A29BFE, coral #FF6B6B, gold #FFD93D) for different elements — "
        "make it visually appealing, not monochrome\n"
        "- To create depth, use different SHADES of each color (e.g. "
        "fill=\"#1a3a5c\" for dark, fill=\"#3a7cbd\" for medium, "
        "fill=\"#61dafb\" for bright) and opacity attributes\n"
        "- Text: white or #CCCCCC, font-family=\"sans-serif\", keep labels short\n"
        "- Use rounded rectangles (rx=\"8\") and subtle opacity for a modern look\n"
        "- Fill the 462x860 space well — spread elements vertically, use "
        "generous spacing\n"
        "- FORBIDDEN: Do NOT use <linearGradient>, <radialGradient>, <defs>, "
        "or fill=\"url(#...)\" — the renderer cannot handle gradient "
        "references. Use SOLID hex colors only (e.g. fill=\"#3a7cbd\")\n"
        "- Use only basic SVG: rect, circle, ellipse, line, text, path, "
        "polygon, polyline, g\n"
        "- No external fonts, images, links, or <use> with external refs\n"
        "- font-family=\"monospace\" ONLY for short values/numbers inside "
        "diagram boxes, font-family=\"sans-serif\" for all labels\n"
        "- Output ONLY valid SVG code starting with <svg and ending with "
        "</svg> — no markdown fences, no explanation"
    )

    try:
        svg_raw = _ask_gpt(client, prompt, model=model)

        svg_start = svg_raw.find("<svg")
        svg_end = svg_raw.rfind("</svg>")
        if svg_start == -1 or svg_end == -1:
            print("    [infographic] GPT did not return valid SVG, skipping")
            return False
        svg_code = svg_raw[svg_start:svg_end + len("</svg>")]

        with open(svg_path, "w", encoding="utf-8") as f:
            f.write(svg_code)

        from svglib.svglib import svg2rlg
        from reportlab.graphics import renderPM

        drawing = svg2rlg(svg_path)
        if drawing is None:
            print("    [infographic] svglib could not parse SVG, skipping")
            return False
        renderPM.drawToFile(drawing, png_path, fmt="PNG")
        return True

    except Exception as exc:
        print(f"    [infographic] Failed: {exc}")
        return False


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
                is_first = page_num == 1
                is_last = page_num == len(slides)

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

                hook_instruction = ""
                if is_first:
                    hook_instruction = (
                        "- This is the FIRST slide: open with a hook — a surprising fact, "
                        "a relatable problem, or a direct question to the viewer. "
                        "Do NOT start with 'Welcome' or 'Today we will learn'.\n"
                    )
                cta_instruction = ""
                if is_last:
                    cta_instruction = (
                        "- This is the LAST slide: end with a call-to-action like "
                        "'Try modifying this code yourself — pause the video and experiment!' "
                        "or 'Drop a comment if you knew this trick.'\n"
                    )

                hl_elements = _list_highlightable_elements(enriched)
                n_elems = len(hl_elements)
                elem_list_text = _build_element_list_text(hl_elements)

                if n_elems >= 2:
                    marker_instruction = (
                        f"\n\nElement-highlight markers:\n"
                        f"The slide has {n_elems} highlightable visual elements "
                        f"(code blocks excluded):\n{elem_list_text}\n\n"
                        f"Insert [ELEM:0] at the very START of your narration "
                        f"(before the first word about element 0), "
                        f"[ELEM:1] where you transition to element 1, and so on "
                        f"through [ELEM:{n_elems - 1}].\n"
                        f"Rules for markers:\n"
                        f"- Every marker must appear EXACTLY once, in ascending order\n"
                        f"- Place each marker inline, right before the first word about "
                        f"that element\n"
                        f"- You may group closely related sub-bullets under a single "
                        f"parent marker if the narration flows naturally that way — "
                        f"but still include every marker\n"
                        f"- The markers will be stripped before text-to-speech; "
                        f"they are invisible to the viewer\n"
                    )
                else:
                    marker_instruction = ""

                narration_prompt = (
                    f"You are a friendly, knowledgeable {cfg.LANGUAGE} developer recording a "
                    f"YouTube tutorial. The lesson theme is: {idea}.\n\n"
                    f"The viewer sees EXACTLY this slide text:\n"
                    f"---\n{enriched}\n---\n\n"
                    f"Write the spoken voiceover for this slide.\n\n"
                    f"Style and length:\n"
                    f"- Conversational and engaging — like explaining to a smart friend, "
                    f"not reading a textbook\n"
                    f"- Mix short punchy sentences with longer explanations. "
                    f"Never use more than 2 long sentences in a row.\n"
                    f"{hook_instruction}"
                    f"{cta_instruction}"
                    f"- Aim for {w_lo}–{w_hi} words (substantial, fills the slide duration)\n"
                    f"- Walk through the ideas on screen in order — spend more time on "
                    f"content-heavy bullets and less on short headings or labels\n"
                    f"- When there is code: explain purpose and design, "
                    f"do NOT read syntax character-by-character\n"
                    f"- Connect concepts to real-world use and common pitfalls\n"
                    f"- Insert [pause] where a brief dramatic pause would help pacing "
                    f"(use sparingly, max 2-3 per slide)\n"
                    f"- Do NOT say 'on this slide', 'as you can see', or 'bullet point'\n"
                    f"- Do NOT include stage directions, markdown, or slide numbers\n"
                    f"- Output ONLY the narration as plain spoken text"
                    f"{marker_instruction}"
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

                # ── GPT-designed SVG infographic ──────────────────────
                palette = getattr(cfg, "ACCENT_PALETTE", [(97, 218, 251)])
                accent_rgb = palette[page_num % len(palette)]
                accent_hex = "#{:02x}{:02x}{:02x}".format(*accent_rgb)

                themes = getattr(cfg, "SLIDE_THEMES",
                                 [{"top": (24, 24, 36), "bot": (40, 40, 60)}])
                theme = themes[idx % len(themes)]
                bg_rgb = theme["bot"]
                theme_bg_hex = "#{:02x}{:02x}{:02x}".format(*bg_rgb)

                svg_path = os.path.join(
                    content_dir, f"infographic_{idx}_page{page_num}.svg"
                )
                png_path = os.path.join(
                    content_dir, f"infographic_{idx}_page{page_num}.png"
                )
                ok = _generate_infographic(
                    client, enriched, accent_hex, theme_bg_hex,
                    svg_path, png_path,
                )
                if ok:
                    print(f"  Page {page_num} infographic: saved PNG")
                else:
                    print(f"  Page {page_num} infographic: skipped")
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
                f"You are a friendly {cfg.LANGUAGE} developer walking viewers through "
                f"a live coding demo on YouTube. Theme: {idea}.\n\n"
                f"Here is the code:\n```\n{code_text}\n```\n\n"
                f"Write the spoken voiceover.\n\n"
                f"Rules:\n"
                f"- The typing animation lasts about {code_duration} seconds; "
                f"aim for roughly {code_word_target}–{code_word_target + 80} words\n"
                f"- Start with a brief setup: 'Alright, let's build this...' or "
                f"'Now watch how we put this together...'\n"
                f"- Explain architecture, intent, and data flow — not a line-by-line syntax read\n"
                f"- Name what each logical block achieves and WHY it is structured that way\n"
                f"- Point out the gotcha or common mistake if visible in the code\n"
                f"- End with: 'Pause the video and try tweaking this yourself!' or similar CTA\n"
                f"- Use [pause] sparingly (1-2 times) for dramatic effect\n"
                f"- Conversational but clear; no filler words\n"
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
