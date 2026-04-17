"""
Step 4 – Generate YouTube titles, descriptions, tags, and thumbnail hooks.

For each idea, creates:
  - stitched_video_set_{idx}.txt   (Title + Description + Tags for YouTube upload)
  - extracted_titles.txt           (one title per line, for thumbnail generation)
"""

import os
from openai import OpenAI

import config as cfg


def _ask_gpt(client: OpenAI, prompt: str) -> str:
    resp = client.chat.completions.create(
        model=cfg.OPENAI_MODEL,
        messages=[{"role": "user", "content": prompt}],
    )
    return resp.choices[0].message.content.strip()


def run(start: int = None, end: int = None, ideas: list[str] = None):
    start = start or cfg.START_INDEX
    end = end or cfg.END_INDEX
    ideas = ideas or cfg.IDEAS
    out_dir = str(cfg.METADATA_DIR)
    os.makedirs(out_dir, exist_ok=True)

    client = OpenAI(api_key=cfg.OPENAI_API_KEY)

    all_titles = []

    for offset, idea in enumerate(ideas):
        idx = start + offset
        if idx > end:
            break

        print(f"\n[Step 4] {idx}/{end}: generating YouTube metadata...")

        title_prompt = (
            f"Generate a YouTube video title for a {cfg.LANGUAGE} tutorial about: {idea}\n\n"
            f"Rules:\n"
            f"- Use this proven formula: [Keyword] [Benefit/Hook] | [Series Name]\n"
            f"- Front-load the main keyword in the first 40 characters\n"
            f"- Keep under 70 characters total (YouTube truncates longer titles in search)\n"
            f"- Make it curiosity-driven or benefit-driven\n"
            f"- Do NOT use hashtags in the title\n"
            f"- Do NOT wrap in quotes\n"
            f"- Examples of good titles:\n"
            f"  'Python Stacks in 3 Minutes | Push, Pop & Real Use Cases'\n"
            f"  'Why Python Lists Are SLOW for Queues | Use deque Instead'\n"
            f"  'Python Trick: Swap Variables in One Line'\n"
            f"- Output ONLY the title text, nothing else"
        )

        desc_prompt = (
            f"Generate a YouTube video description for a {cfg.LANGUAGE} tutorial about: {idea}\n\n"
            f"Structure:\n"
            f"1. Hook line (1 sentence that makes viewers want to watch)\n"
            f"2. Brief summary (2-3 sentences about what they will learn)\n"
            f"3. Key takeaways as bullet points (3-5 items with checkmark emoji)\n"
            f"4. Call to action: 'Like, Subscribe, and hit the bell!'\n"
            f"5. Hashtags at the very end (5-8 relevant hashtags)\n\n"
            f"Rules:\n"
            f"- Do NOT include video chapters or timestamps\n"
            f"- Keep under 3000 characters\n"
            f"- Plain text only, no markdown\n"
            f"- Output ONLY the description text"
        )

        tags_prompt = (
            f"Generate 10-15 YouTube tags for a {cfg.LANGUAGE} tutorial about: {idea}\n\n"
            f"Include: the specific topic, {cfg.LANGUAGE}, programming, tutorial, "
            f"beginner-friendly variations, and related concepts.\n"
            f"Output as a comma-separated list, nothing else."
        )

        title = _ask_gpt(client, title_prompt)
        description = _ask_gpt(client, desc_prompt)
        tags_raw = _ask_gpt(client, tags_prompt)

        tags_list = [t.strip().strip('"').strip("'")
                     for t in tags_raw.split(",") if t.strip()]

        metadata_file = os.path.join(out_dir, f"stitched_video_set_{idx}.txt")
        with open(metadata_file, "w", encoding="utf-8") as f:
            f.write(f"Idea: {idea}\n")
            f.write(f"Title: {title}\n")
            f.write(f"Tags: {','.join(tags_list)}\n")
            f.write(f"Description: {description}\n")

        clean_title = title.lstrip('"').rstrip('"')
        if "!" in clean_title:
            clean_title = clean_title.split("!", 1)[0] + "!"
        all_titles.append(clean_title)

        print(f"  Title: {clean_title}")
        print(f"  Tags: {len(tags_list)} tags generated")

    titles_file = os.path.join(out_dir, "extracted_titles.txt")
    with open(titles_file, "w", encoding="utf-8") as f:
        for t in all_titles:
            f.write(t + "\n")

    print(f"\n[Step 4] Complete. {len(all_titles)} titles -> {titles_file}")


if __name__ == "__main__":
    run()
