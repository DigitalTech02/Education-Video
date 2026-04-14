"""
Step 4 – Generate YouTube titles, descriptions, and thumbnail text.

For each idea, creates:
  - stitched_video_set_{idx}.txt   (Title + Description for YouTube upload)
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
            f"Generate a catchy YouTube video title for the following idea with hashtags: "
            f"{idea}. Please generate content less than 100 characters and in plain text."
        )
        desc_prompt = (
            f"Generate a detailed YouTube video description with hashtags for the following idea: "
            f"{idea}. Please generate content less than 5000 characters and in plain text "
            f"and also please do not include video chapters & timestamp section."
        )

        title = _ask_gpt(client, title_prompt)
        description = _ask_gpt(client, desc_prompt)

        metadata_file = os.path.join(out_dir, f"stitched_video_set_{idx}.txt")
        with open(metadata_file, "w", encoding="utf-8") as f:
            f.write(f"Idea: {idea}\n")
            f.write(f"Title: {title}\n")
            f.write(f"Description: {description}\n")

        clean_title = title.lstrip('"')
        if "!" in clean_title:
            clean_title = clean_title.split("!", 1)[0] + "!"
        all_titles.append(clean_title)

        print(f"  Title: {clean_title}")

    titles_file = os.path.join(out_dir, "extracted_titles.txt")
    with open(titles_file, "w", encoding="utf-8") as f:
        for t in all_titles:
            f.write(t + "\n")

    print(f"\n[Step 4] Complete. {len(all_titles)} titles -> {titles_file}")


if __name__ == "__main__":
    run()
