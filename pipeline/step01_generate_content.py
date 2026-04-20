"""
Step 1 – Generate content via OpenAI.

For each idea, this step produces:
  - lesson_outline_{idx}.json     (learning objectives, slide plan, recap bullets)
  - js_function_{idx}.txt          (raw code from GPT)
  - js_explanation_{idx}.txt       (raw slide deck from GPT)
  - cleaned_js_function_{idx}.txt
  - cleaned_js_explanation_{idx}.txt
  - presentation_{idx}.md / .pdf
  - code_animation_{idx}.html
  - expected_output_{idx}.txt
  - thumbnail_hook_{idx}.txt
"""

import json
import os
import re
from openai import OpenAI

import config as cfg
from pipeline.utils import strip_first_last_lines, escape_js_string, marp_md_to_pdf

EDUCATOR_SYSTEM = (
    "You are an expert Python educator and curriculum designer for YouTube. "
    "You create tight, non-repetitive lesson arcs: each segment adds new information — teaching-first, "
    "not storytelling padding. "
    "You optimize for interviews: tradeoffs, complexity, pitfalls, and how to explain ideas aloud. "
    "Always output exactly what the user asked for — no preamble or meta commentary."
)


def _extract_json_object(text: str) -> dict:
    """Parse JSON from model output (handles optional markdown fences)."""
    t = text.strip()
    if t.startswith("```"):
        t = re.sub(r"^```(?:json)?\s*", "", t)
        t = re.sub(r"\s*```\s*$", "", t)
    return json.loads(t)


def _chat(client: OpenAI, model: str, user: str, system: str = EDUCATOR_SYSTEM) -> str:
    resp = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    return resp.choices[0].message.content


def _chat_json(client: OpenAI, model: str, user: str, system: str = EDUCATOR_SYSTEM) -> dict:
    resp = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        response_format={"type": "json_object"},
    )
    return _extract_json_object(resp.choices[0].message.content)


def _channel_teaching_strategy() -> str:
    """Single strategy for all videos (see config.CHANNEL_TEACHING_STRATEGY)."""
    s = (getattr(cfg, "CHANNEL_TEACHING_STRATEGY", "") or "").strip()
    if s:
        return s
    return (
        "Teach clearly for beginners and interview prep: motivation, mental model, "
        "concrete example, contrast naive vs correct, pitfalls, and a short spoken explanation."
    )


def _build_lesson_outline(
    client: OpenAI, idea: str, teaching_strategy: str, slide_roles: list[str]
) -> dict:
    model = getattr(cfg, "OPENAI_LESSON_MODEL", cfg.OPENAI_MODEL)
    n_slides = len(slide_roles)
    roles = slide_roles
    roles_lines = "\n".join(f"  {i+1}. {r}" for i, r in enumerate(roles))
    interview_rule = (
        "- INTERVIEW_CORNER vs INTERVIEW_FOLLOWUP must differ: corner = how to frame the answer; "
        "follow-up = likely next question + hint.\n"
    )
    if "INTERVIEW_FOLLOWUP" not in roles:
        interview_rule = (
            "- Only INTERVIEW_CORNER is in this plan: put main framing plus 1–2 likely follow-up "
            "questions with short hints on that single slide.\n"
        )
    extra = ""
    if "PRACTICE_VARIATION" in roles:
        extra += (
            "- PRACTICE_VARIATION: a second small worked path (different input, tweak, or edge) that "
            "reuses the same core idea — not a new algorithm.\n"
        )
    user = f"""Topic for a {cfg.LANGUAGE} YouTube tutorial: {idea}

Channel teaching strategy (follow for examples, tone, and level of detail):
{teaching_strategy}

Return a single JSON object with these keys:
- "learning_objectives": array of 2-4 strings (what the viewer will know after watching)
- "slide_plan": array of exactly {n_slides} objects. For each index i (0-based), slide_plan[i]."role" MUST exactly match the i-th role in this numbered list:
{roles_lines}
  Each object also has:
    "focus": one sentence — what this slide covers ONLY (no overlap with others)
    "avoid_repeating": one sentence — what was already covered; never restate it here
- "code_strategy": 2-4 sentences: naive/wrong vs clean/right, what to print, interview talking points
- "interview_angles": array of 3-5 strings (angles, follow-ups, or signals interviewers watch for)
- "recap_takeaways": exactly 3 short strings (5-12 words each) for an on-screen recap card

Rules:
- slide_plan length must be exactly {n_slides}; each slide_plan[i].role must equal the i-th role from the numbered list above.
{interview_rule}{extra}- RECAP slide plan is synthesis only; no new topics.
- No duplicate "focus" ideas across slides.
"""
    return _chat_json(client, model, user)


def _build_html(code_file: str, html_file: str):
    """Read cleaned code and embed it in the typing-animation HTML template."""
    with open(code_file, "r", encoding="utf-8") as f:
        content = f.read()

    code_lines_js = ",\n            ".join(
        f'"{escape_js_string(line)}"' for line in content.splitlines()
    )

    html = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Code Typing Animation</title>
    <style>
        body {{
            font-family: "Courier New", Courier, monospace;
            background-color: #282c34;
            color: #61dafb;
            margin: 0;
            display: flex;
            justify-content: center;
            align-items: center;
            height: 100vh;
            overflow: hidden;
        }}
        #frame {{
            width: 80%;
            height: 80%;
            background-color: #1e1e1e;
            border: 2px solid #61dafb;
            padding: 10px;
            overflow-y: auto;
            box-shadow: 0 0 10px rgba(0, 0, 0, 0.5);
        }}
        #codeDisplay {{
            white-space: pre-wrap;
            font-size: 1.2rem;
            line-height: 1.5;
        }}
    </style>
</head>
<body>
    <div id="frame">
        <div id="codeDisplay"></div>
    </div>
    <audio id="typingSound" src="{typing_sound}"></audio>
    <script>
        const codeLines = [
            {code_lines}
        ];

        const display = document.getElementById("codeDisplay");
        const frame = document.getElementById("frame");

        let currentLine = 0;
        let currentChar = 0;

        const typeCode = () => {{
            if (currentLine < codeLines.length) {{
                const line = codeLines[currentLine];
                if (currentChar < line.length) {{
                    display.innerHTML += line[currentChar];
                    currentChar++;
                    frame.scrollTop = frame.scrollHeight;
                    setTimeout(typeCode, {typing_speed});
                }} else {{
                    display.innerHTML += "<br>";
                    currentLine++;
                    currentChar = 0;
                    setTimeout(typeCode, {line_pause});
                }}
            }}
        }};

        typeCode();
    </script>
</body>
</html>"""

    rendered = html.format(
        code_lines=code_lines_js,
        typing_sound=cfg.TYPING_SOUND.replace("\\", "/"),
        typing_speed=cfg.TYPING_SPEED_MS,
        line_pause=cfg.LINE_PAUSE_MS,
    )
    with open(html_file, "w", encoding="utf-8") as f:
        f.write(rendered)


def _text_to_marp_md(txt_file: str, md_file: str):
    """Convert a cleaned explanation .txt into Marp-compatible .md slides."""
    with open(txt_file, "r", encoding="utf-8") as f:
        lines = f.readlines()

    slides, slide = [], []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("---"):
            if slide:
                slides.append("\n".join(slide))
                slide = []
        else:
            slide.append(stripped)
    if slide:
        slides.append("\n".join(slide))

    with open(md_file, "w", encoding="utf-8") as f:
        for s in slides:
            f.write("---\n")
            f.write(s + "\n\n")


def run(start: int = None, end: int = None, ideas: list[str] = None):
    start = start or cfg.START_INDEX
    end = end or cfg.END_INDEX
    ideas = ideas or cfg.IDEAS
    out = str(cfg.CONTENT_DIR)
    os.makedirs(out, exist_ok=True)

    client = OpenAI(api_key=cfg.OPENAI_API_KEY)
    slide_roles = cfg.get_slide_roles()
    n_slides = len(slide_roles)
    max_lines = getattr(cfg, "CODE_MAX_LINES", 45)
    vlen = cfg.get_video_length_target()

    for offset, idea in enumerate(ideas):
        idx = start + offset
        if idx > end:
            break

        print(f"\n[Step 1] {idx}/{end}: {idea[:60]}...")
        print(f"  Video length preset: {vlen} (~{n_slides} slides); code line budget: {max_lines}")

        teaching_strategy = _channel_teaching_strategy()

        outline = _build_lesson_outline(client, idea, teaching_strategy, slide_roles)
        outline_path = os.path.join(out, f"lesson_outline_{idx}.json")
        with open(outline_path, "w", encoding="utf-8") as f:
            json.dump(outline, f, indent=2)
        print(f"  Saved lesson outline ({n_slides} planned slides)")

        outline_blob = json.dumps(outline, indent=2)

        code_prompt = f"""Write a single {cfg.LANGUAGE} file for this YouTube tutorial.

Topic: {idea}
Channel teaching strategy:
{teaching_strategy}

Lesson outline (follow code_strategy; align names and behavior with the lesson):
{outline_blob}

Requirements:
- Video length preset only reduces slide count and slide narration — NOT this file. Keep the demo
  substantive and interview-useful up to the line limit; do not shrink the editor example for shorter videos.
- Maximum {max_lines} lines total (including comments and blank lines).
- Start with a brief real-world mini-scenario in a comment.
- Include TWO implementations in one file:
  (1) A naive or incorrect function named with suffix `_naive` or `_wrong` (must be wrong or misleading in a realistic way).
  (2) A clean, correct function (no suffix like _wrong) that fixes the issue.
- Add comments with '# Time:' and '# Space:' Big-O for the clean solution for typical inputs.
- Add a '# Try it yourself:' comment with a concrete mini-challenge.
- Use descriptive variable names; valid Python with correct indentation throughout.
- End by printing a clear demo using the CORRECT function (output suitable for a terminal).
- Output ONLY the code — no markdown fences, no explanation outside comments.
"""

        challenge_line = (
            "- CHALLENGE slide: give a specific homework-style task.\n"
            if "CHALLENGE" in slide_roles
            else "- There is no CHALLENGE slide in this plan; weave a tiny \"try this\" hint into COMMON_PITFALL or RECAP if needed.\n"
        )
        expl_prompt = f"""Create a Marp-style slide deck (markdown) for a YouTube tutorial.

Topic: {idea}
Channel teaching strategy:
{teaching_strategy}

Authoritative lesson outline — each slide must map to slide_plan[i] in order (exactly {n_slides} slides). Do not repeat ideas listed under avoid_repeating; each slide adds new information.
{outline_blob}

Structure:
- Separate EVERY slide with a line containing only --- (Marp slide breaks).
- Use ## for slide titles (one clear title per slide).
- 5-12 lines of content per slide (bullets, sub-bullets with two spaces before '- ', inline `code`).
- Include ```python fenced blocks ONLY on the CODE_WALKTHROUGH slide (and keep code consistent with the lesson; concise excerpts, not the entire long file unless necessary).
- Interview slides: if the outline includes both INTERVIEW_CORNER and INTERVIEW_FOLLOWUP, use two slides with '> ' blockquotes and at least one "Follow-up:" sub-bullet on INTERVIEW_FOLLOWUP. If only INTERVIEW_CORNER appears, combine main answer + follow-ups on that one slide.
- If the outline includes PRACTICE_VARIATION: one slide with a second tiny example or variation (same pattern, different input or twist).
- PERFORMANCE_COMPLEXITY slide: state Big-O plainly and when it matters.
{challenge_line}- RECAP slide: exactly the three recap_takeaways from the outline as bullets, plus one short closing line — no new topics.

Rules:
- No filler like "In this video we will..."
- No "Questions?" slide.
- First slide: the ## title must state the full instructional subject (area + specific concept +
  Python when relevant), e.g. "Sorting algorithms — Merge sort in Python"; put any hook or curiosity
  in the body, not instead of the subject line.
- Output ONLY the slide markdown — no JSON, no preamble.
"""

        raw_code = _chat(client, cfg.OPENAI_MODEL, code_prompt)
        raw_expl = _chat(client, cfg.OPENAI_MODEL, expl_prompt)

        raw_code_file = os.path.join(out, f"js_function_{idx}.txt")
        raw_expl_file = os.path.join(out, f"js_explanation_{idx}.txt")
        clean_code_file = os.path.join(out, f"cleaned_js_function_{idx}.txt")
        clean_expl_file = os.path.join(out, f"cleaned_js_explanation_{idx}.txt")
        md_file = os.path.join(out, f"presentation_{idx}.md")
        html_file = os.path.join(out, f"code_animation_{idx}.html")

        with open(raw_code_file, "w", encoding="utf-8") as f:
            f.write(raw_code + "\n")
        with open(raw_expl_file, "w", encoding="utf-8") as f:
            f.write(raw_expl + "\n")

        strip_first_last_lines(raw_code_file, clean_code_file)
        strip_first_last_lines(raw_expl_file, clean_expl_file)

        _text_to_marp_md(clean_expl_file, md_file)
        marp_md_to_pdf(md_file)

        _build_html(clean_code_file, html_file)

        output_prompt = (
            f"Given this {cfg.LANGUAGE} code:\n```\n{raw_code}\n```\n\n"
            f"Show ONLY the expected console output when this code runs. "
            f"No explanations, just the raw output lines. Keep it under 8 lines."
        )
        expected_output = _chat(client, cfg.OPENAI_MODEL, output_prompt)
        output_file = os.path.join(out, f"expected_output_{idx}.txt")
        with open(output_file, "w", encoding="utf-8") as f:
            f.write(expected_output.strip() + "\n")

        try:
            sp0 = (outline.get("slide_plan") or [{}])[0]
            open_focus = (sp0.get("focus") or "").strip()
        except (TypeError, IndexError, AttributeError):
            open_focus = ""
        hook_prompt = (
            f"YouTube thumbnail copy for a {cfg.LANGUAGE} tutorial.\n"
            f"Source topic / idea: {idea}\n"
            f"Lesson opening (must match this subject): {open_focus or idea}\n\n"
            f"Output EXACTLY two lines of plain text (no labels, no quotes, no numbering):\n"
            f"Line 1 — Topic headline: 4–12 words, Title Case. Must name the specific concept "
            f"(e.g. Merge Sort in Python, Thread-Safe Queues). No vague clickbait-only phrases "
            f"(avoid lines that could apply to any video).\n"
            f"Line 2 — Short punch: 2–5 words, ALL CAPS. Benefit, contrast, or curiosity "
            f"(e.g. HOW IT WORKS, O(N LOG N), INTERVIEW READY).\n"
            f"Nothing else — two lines only."
        )
        hook = _chat(client, cfg.OPENAI_MODEL, hook_prompt)
        hook_file = os.path.join(out, f"thumbnail_hook_{idx}.txt")
        with open(hook_file, "w", encoding="utf-8") as f:
            f.write(hook.strip() + "\n")

        print(f"  Created content files for idea #{idx}")

    print("\n[Step 1] Complete.")


if __name__ == "__main__":
    run()
