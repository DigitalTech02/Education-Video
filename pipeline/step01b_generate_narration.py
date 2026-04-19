"""
Step 1b - Generate per-slide and per-code narration scripts via OpenAI.

Enriches slides with full-deck context (reduces repetition), narrates with the
same context, generates structured diagram JSON rendered to PNG, and writes an
outro narration script for the closing card.

Output:
  - enriched_slide_{idx}_page{N}.txt
  - slide_narration_{idx}_page{N}.txt  ([ELEM:N] markers when 2+ elements)
  - code_narration_{idx}.txt
  - diagram_{idx}_page{N}.json
  - infographic_{idx}_page{N}.png  (from Pillow renderer)
  - outro_narration_{idx}.txt
"""

import json
import os
import re
from typing import Optional

from openai import OpenAI

import config as cfg
from pipeline.renderer import render_structured_diagram_to_png
from pipeline.utils import typing_duration_from_file

NARRATOR_SYSTEM = (
    "You are a clear senior Python instructor recording voiceover — teaching-first, not storytelling. "
    "When multiple slides are provided, you must not repeat points that belong "
    "on other slides — add new value each time. You speak plainly for learners "
    "and interview prep; you never read bullet labels robotically. "
    "Never say aloud internal outline labels (Title, Hook, Intuition, Problem, Recap, slide roles, "
    "or ALL-CAPS section names); those exist only for authors, not for listeners."
)

DIAGRAM_SYSTEM = (
    "You output only valid JSON describing a simple diagram for a programming "
    "tutorial. Labels must be short (2-8 words). No code blocks in JSON values."
)


def _list_highlightable_elements(enriched_text: str) -> list[dict]:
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
    lines = []
    for i, elem in enumerate(elements):
        preview = elem["text"][:80] + ("..." if len(elem["text"]) > 80 else "")
        lines.append(f"  Element {i}: [{elem['type']}] \"{preview}\"")
    return "\n".join(lines)


def _ask_gpt(
    client: OpenAI,
    prompt: str,
    model: Optional[str] = None,
    system: str = NARRATOR_SYSTEM,
) -> str:
    resp = client.chat.completions.create(
        model=model or cfg.OPENAI_MODEL,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
    )
    return resp.choices[0].message.content.strip()


# Written for step 1 (slides/code); if pasted verbatim into narration prompts, models echo
# "Title", "Hook", "INTUITION", etc. — strip that block for TTS.
_OUTPUT_STRUCTURE_BLOCK = re.compile(
    r"(?ms)^\s*OUTPUT\s+STRUCTURE\s*(?:\([^)]*\))?\s*:.*?(?=^\s*---\s*$)",
    re.IGNORECASE,
)


def _channel_teaching_strategy_for_voiceover() -> str:
    """Pedagogy for the narrator only — never include author-facing outline headings."""
    raw = (getattr(cfg, "CHANNEL_NARRATION_STRATEGY", None) or "").strip()
    if raw:
        return raw
    s = (getattr(cfg, "CHANNEL_TEACHING_STRATEGY", "") or "").strip()
    if s:
        s = _OUTPUT_STRUCTURE_BLOCK.sub("", s).strip()
        s = re.sub(r"\n{3,}", "\n\n", s)
        return s
    return (
        "Teach clearly: motivation in one beat, then concepts and code; avoid long anecdotes or padding."
    )


def _ask_gpt_json(
    client: OpenAI,
    user: str,
    model: str,
    system: str = DIAGRAM_SYSTEM,
) -> dict:
    resp = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        response_format={"type": "json_object"},
    )
    return json.loads(resp.choices[0].message.content)


def _generate_structured_diagram(
    client: OpenAI,
    enriched_text: str,
    idea: str,
    png_path: str,
    json_path: str,
    video_idx: int,
    page_num: int,
) -> bool:
    if not getattr(cfg, "SHOW_SLIDE_INFOGRAPHIC", True):
        return False

    model = getattr(cfg, "INFOGRAPHIC_MODEL", cfg.OPENAI_MODEL)
    user = f"""Topic: {idea}

Slide content to visualize (diagram must reinforce the mental model, not copy bullets verbatim):
---
{enriched_text}
---

Return one JSON object with:
- "type": one of "flowchart", "comparison", "memory_model", "performance"
- "title": short string (<= 8 words)

For type "flowchart":
  "steps": array of {{ "label": string, "subtitle": optional string }} max 6 steps

For type "comparison":
  "left_title", "right_title": strings
  "left_items" and "right_items": arrays of short strings (max 6 each)

For type "memory_model":
  "nodes": array of {{ "label": string, "sub": optional string }} max 5
  "links": array of {{ "from": int, "to": int, "label": optional string }} (indices into nodes)

For type "performance":
  "bars": array of {{ "label": string, "height_pct": number 5-100, "caption": optional string }} max 5
  "note": optional short string

Use only ASCII in strings. No markdown. If unsure, use flowchart with 3 steps."""

    try:
        diagram = _ask_gpt_json(client, user, model=model)
        with open(json_path, "w", encoding="utf-8") as jf:
            json.dump(diagram, jf, indent=2)
        ok = render_structured_diagram_to_png(diagram, png_path, video_idx, page_num)
        return ok
    except Exception as exc:
        print(f"    [diagram] Failed: {exc}")
        return False


def _target_word_range(enriched_text: str) -> tuple[int, int]:
    """Slide narration only; code narration uses full targets (editor demo stays rich)."""
    scale = float(cfg.get_narration_word_scale())
    words_on_slide = len(enriched_text.split())
    lines = len([ln for ln in enriched_text.splitlines() if ln.strip()])
    base_lo = max(110, min(260, 45 + lines * 28 + words_on_slide // 4))
    base_hi = min(380, base_lo + 100)
    lo = max(60, int(round(base_lo * scale)))
    hi = max(lo + 35, int(round(base_hi * scale)))
    return lo, hi


_MARP_META = re.compile(
    r"^(marp:\s*true|paginate:\s*true|theme:\s*\w+|backgroundColor:\s*.+)$", re.I
)


def _parse_slides(text: str) -> list[str]:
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


def _load_recap_takeaways(content_dir: str, idx: int) -> list[str]:
    path = os.path.join(content_dir, f"lesson_outline_{idx}.json")
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        raw = data.get("recap_takeaways") or []
        return [str(x) for x in raw][:5]
    except (json.JSONDecodeError, OSError):
        return []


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

        expl_file = os.path.join(content_dir, f"cleaned_js_explanation_{idx}.txt")
        if not os.path.exists(expl_file):
            print("  Skipping slide narration: explanation file not found")
            continue

        with open(expl_file, "r", encoding="utf-8") as f:
            expl_text = f.read()

        slides = _parse_slides(expl_text)
        print(f"  Parsed {len(slides)} slides")

        narr_model = getattr(cfg, "OPENAI_NARRATION_MODEL", cfg.OPENAI_MODEL)

        deck_draft = "\n\n".join(
            f"=== Slide {i + 1} (draft) ===\n{s}" for i, s in enumerate(slides)
        )

        enriched_slides: list[str] = []
        for page_num, slide_text in enumerate(slides, start=1):
            visual_prompt = (
                f"You enrich ONE slide for a programming tutorial.\n\n"
                f"Topic: {idea}\n"
                f"Language: {cfg.LANGUAGE}\n\n"
                f"Full deck draft for context — do NOT duplicate points that belong "
                f"on other slides; deepen THIS slide only:\n{deck_draft}\n\n"
                f"Enrich ONLY slide {page_num}. Original:\n---\n{slide_text}\n---\n\n"
                f"Rules:\n"
                f"- Keep the same heading style (# or ##) as the original\n"
                f"- 5-12 lines total; prefer clarity over volume\n"
                f"- Use '- ' and '  - ' sub-bullets; inline `code`; ```python only if essential\n"
                f"- Add one engaging hook specific to this slide (question, contrast, or quick quiz) "
                f"when it fits — not on every slide\n"
                f"- Do NOT restate the hook slide's problem statement on later slides\n"
                f"- No slide numbers or meta phrases\n"
                f"- Output ONLY the enriched markdown for this slide"
            )
            enriched = _ask_gpt(client, visual_prompt, model=narr_model)
            enriched_path = os.path.join(
                content_dir, f"enriched_slide_{idx}_page{page_num}.txt"
            )
            with open(enriched_path, "w", encoding="utf-8") as f:
                f.write(enriched)
            enriched_slides.append(enriched)
            print(f"  Page {page_num} enriched: {len(enriched.splitlines())} lines")

        enriched_deck = "\n\n".join(
            f"=== Slide {i + 1} (final) ===\n{t}"
            for i, t in enumerate(enriched_slides)
        )

        for page_num, enriched in enumerate(enriched_slides, start=1):
            is_first = page_num == 1
            is_last = page_num == len(enriched_slides)
            prev_hint = (
                f"Previous slide covered: (see deck above — slide {page_num - 1})\n"
                if page_num > 1
                else ""
            )
            next_hint = (
                f"Next slide will cover: (see deck above — slide {page_num + 1})\n"
                if page_num < len(enriched_slides)
                else ""
            )

            w_lo, w_hi = _target_word_range(enriched)

            hook_instruction = ""
            if is_first:
                hook_instruction = (
                    "- Open with what they will learn (concrete outcome), then one line why it matters; "
                    "no long story, anecdote, or 'welcome to the channel'; never start with 'Welcome' or "
                    "'Today we will learn'.\n"
                )
            cta_instruction = ""
            if is_last:
                cta_instruction = (
                    "- This is the LAST content slide before a separate recap/outro: "
                    "end with energy and a clear micro-challenge or reflection — "
                    "do NOT give a long channel subscribe pitch here.\n"
                )

            hl_elements = _list_highlightable_elements(enriched)
            n_elems = len(hl_elements)
            elem_list_text = _build_element_list_text(hl_elements)

            if n_elems >= 2:
                marker_instruction = (
                    f"\n\nElement-highlight markers:\n"
                    f"The slide has {n_elems} highlightable visual elements "
                    f"(code blocks excluded):\n{elem_list_text}\n\n"
                    f"Insert [ELEM:0] at the very START of your narration, "
                    f"then [ELEM:1] … [ELEM:{n_elems - 1}] in order, each exactly once, "
                    f"inline before the first word about that element.\n"
                )
            else:
                marker_instruction = ""

            strategy_block = _channel_teaching_strategy_for_voiceover()
            narration_prompt = (
                f"Full enriched deck (for continuity — avoid repeating other slides):\n"
                f"{enriched_deck}\n\n"
                f"{prev_hint}{next_hint}"
                f"You record voiceover for slide {page_num} ONLY.\n"
                f"On-screen text for THIS slide:\n---\n{enriched}\n---\n\n"
                f"Channel teaching strategy (behavior only — do NOT speak these as headings or labels):\n"
                f"{strategy_block}\n\n"
                f"Style:\n"
                f"- Instructional and direct; at most one rhetorical question; no storytelling padding\n"
                f"- Never say words like Title, Hook, Intuition, Problem, Recap, or similar outline metadata; "
                f"paraphrase the ideas in natural speech only\n"
                f"{hook_instruction}"
                f"{cta_instruction}"
                f"- Target {w_lo}–{w_hi} words\n"
                f"- Connect to interviews only when this slide is interview-focused; "
                f"otherwise stay practical\n"
                f"- Explain code blocks by intent, not character-by-character\n"
                f"- [pause] max 2-3 times\n"
                f"- Forbidden phrases: 'on this slide', 'as you can see', 'bullet point'\n"
                f"- Plain spoken text only, no markdown\n"
                f"{marker_instruction}"
            )
            narration = _ask_gpt(client, narration_prompt, model=narr_model)
            out_path = os.path.join(
                content_dir, f"slide_narration_{idx}_page{page_num}.txt"
            )
            with open(out_path, "w", encoding="utf-8") as f:
                f.write(narration)
            print(
                f"  Page {page_num} narration: {len(narration.split())} words "
                f"(model {narr_model})"
            )

            json_path = os.path.join(
                content_dir, f"diagram_{idx}_page{page_num}.json"
            )
            png_path = os.path.join(
                content_dir, f"infographic_{idx}_page{page_num}.png"
            )
            ok = _generate_structured_diagram(
                client, enriched, idea, png_path, json_path, idx, page_num
            )
            print(f"  Page {page_num} diagram: {'saved PNG' if ok else 'skipped'}")

        code_file = os.path.join(content_dir, f"cleaned_js_function_{idx}.txt")
        if os.path.exists(code_file):
            with open(code_file, "r", encoding="utf-8") as f:
                code_text = f.read()
            code_duration = int(typing_duration_from_file(code_file))
            code_word_lo = max(int(code_duration * 2.8), 120)
            code_word_hi = code_word_lo + 120
            code_prompt = (
                f"You walk viewers through a live coding demo. Theme: {idea}.\n\n"
                f"Channel teaching strategy (behavior only — do not speak outline labels aloud):\n"
                f"{_channel_teaching_strategy_for_voiceover()}\n\n"
                f"Full lesson context (slides summary):\n{enriched_deck[:3500]}\n\n"
                f"Code:\n```\n{code_text}\n```\n\n"
                f"Rules:\n"
                f"- Never say Title, Hook, Intuition, or other lesson-outline headings; natural speech only.\n"
                f"- Shorter video presets do NOT shorten this walkthrough — cover the full file clearly.\n"
                f"- Aim for {code_word_lo}–{code_word_hi} words (deeper teaching than the "
                f"raw typing duration ~{code_duration}s — it is fine to be thoughtful)\n"
                f"- Start with a one-sentence roadmap of what the file demonstrates\n"
                f"- Contrast naive vs clean parts: why the bug/inefficiency matters\n"
                f"- Tie back to interviews: one sentence on how you'd explain it aloud\n"
                f"- End with a CTA to pause and modify the challenge\n"
                f"- [pause] at most twice; no reading punctuation character-by-character\n"
                f"- Output narration only"
            )
            code_narration = _ask_gpt(client, code_prompt, model=narr_model)
            code_out = os.path.join(content_dir, f"code_narration_{idx}.txt")
            with open(code_out, "w", encoding="utf-8") as f:
                f.write(code_narration)
            print(
                f"  Code narration: {len(code_narration.split())} words "
                f"(~{code_duration}s typing)"
            )
        else:
            print("  Skipping code narration: code file not found")

        recap = _load_recap_takeaways(content_dir, idx)
        if not recap:
            recap = [
                "Solidify the core idea in your own words",
                "Practice explaining tradeoffs out loud",
                "Try the mini-challenge from the lesson",
            ]
        outro_prompt = (
            f"Write a closing voiceover (45–90 words) for the END of a YouTube video.\n"
            f"Topic: {idea}\n"
            f"Recap bullets to hit (rephrase naturally, do not read as a list): {recap}\n\n"
            f"Include: quick thanks, one-sentence value reminder, subscribe/comment CTA, "
            f"and invite them to try the challenge. Warm and confident. "
            f"No markdown, no stage directions. Plain text only."
        )
        outro_text = _ask_gpt(client, outro_prompt, model=narr_model)
        outro_path = os.path.join(content_dir, f"outro_narration_{idx}.txt")
        with open(outro_path, "w", encoding="utf-8") as f:
            f.write(outro_text)
        print(f"  Outro narration: {len(outro_text.split())} words")

    print("\n[Step 1b] Complete.")


if __name__ == "__main__":
    run()
