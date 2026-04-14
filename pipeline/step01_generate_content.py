"""
Step 1 – Generate content via OpenAI.

For each idea, this step produces:
  - js_function_{idx}.txt          (raw code from GPT)
  - js_explanation_{idx}.txt       (raw explanation from GPT)
  - cleaned_js_function_{idx}.txt  (code with markdown fences stripped)
  - cleaned_js_explanation_{idx}.txt
  - presentation_{idx}.md          (Marp slide deck)
  - presentation_{idx}.pdf         (rendered by Marp CLI)
  - code_animation_{idx}.html      (typing-animation HTML page)
"""

import os
from openai import OpenAI

import config as cfg
from pipeline.utils import strip_first_last_lines, escape_js_string, marp_md_to_pdf


def _ask_gpt(client: OpenAI, prompt: str) -> str:
    resp = client.chat.completions.create(
        model=cfg.OPENAI_MODEL,
        messages=[{"role": "user", "content": prompt}],
    )
    return resp.choices[0].message.content


def _build_html(code_file: str, html_file: str):
    """Read cleaned code and embed it in the typing-animation HTML template."""
    with open(code_file, "r", encoding="utf-8") as f:
        content = f.read()

    code_lines_js = ",\n            ".join(
        f'"{escape_js_string(line)}"' for line in content.splitlines()
    )

    # {code_lines} is replaced; all other braces are doubled to survive .format()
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

    for offset, idea in enumerate(ideas):
        idx = start + offset
        if idx > end:
            break

        print(f"\n[Step 1] {idx}/{end}: {idea[:60]}...")

        code_prompt = (
            f"Create a Python concept or function for: {idea} "
            "Provide only code and example usage."
        )
        expl_prompt = (
            f"Explain the following idea, concept and logic in a beginner-friendly "
            f"presentation format: {idea} "
            "Include headings, bullet points, and relevant explanation. "
            "This file should be Marp framework presentation friendly style, "
            "do not include Questions slide, before every slide include ---"
        )

        raw_code = _ask_gpt(client, code_prompt)
        raw_expl = _ask_gpt(client, expl_prompt)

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

        print(f"  Created content files for idea #{idx}")

    print("\n[Step 1] Complete.")


if __name__ == "__main__":
    run()
