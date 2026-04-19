"""
Step 4 – Generate YouTube titles, descriptions, tags, and thumbnail hooks.

For each idea, creates:
  - stitched_video_set_{idx}.txt   (Title + Description + Tags for YouTube upload)
  - extracted_titles.txt           (one title per line, for thumbnail generation)
"""

import json
import os
from openai import OpenAI

import config as cfg


def _ask_gpt(client: OpenAI, prompt: str) -> str:
    resp = client.chat.completions.create(
        model=cfg.OPENAI_MODEL,
        messages=[{"role": "user", "content": prompt}],
    )
    return resp.choices[0].message.content.strip()


def _lesson_context_snippet(idx: int) -> str:
    """Optional JSON slice from Step 1 outline for a richer, accurate description."""
    path = os.path.join(str(cfg.CONTENT_DIR), f"lesson_outline_{idx}.json")
    if not os.path.exists(path):
        return ""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError):
        return ""
    subset = {}
    for key in ("learning_objectives", "recap_takeaways", "interview_angles", "slide_plan"):
        if key in data:
            subset[key] = data[key]
    if not subset:
        return ""
    return "\nUse this lesson context for accuracy (do not invent topics not listed here):\n" + json.dumps(
        subset, indent=2
    )[:6000]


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

        lesson_ctx = _lesson_context_snippet(idx)

        desc_prompt = (
            f"Write a LONG, detailed YouTube video description for a {cfg.LANGUAGE} programming "
            f"tutorial video about: {idea}\n"
            f"{lesson_ctx}\n\n"
            f"Structure (use clear section headers in ALL CAPS or Title Case on their own line, "
            f"e.g. WHAT YOU WILL LEARN):\n\n"
            f"1. HOOK — 2-4 short lines: grab attention, state the problem or payoff.\n"
            f"2. ABOUT THIS VIDEO — 4-6 sentences: what we cover, how the lesson flows, "
            f"why it is useful for real projects and coding interviews.\n"
            f"3. WHAT YOU WILL LEARN — numbered list with 8-12 specific, concrete items "
            f"(skills, patterns, vocabulary, pitfalls). Each line should be scannable.\n"
            f"4. WHO THIS IS FOR — 2-3 sentences (beginners brushing up, self-taught devs, "
            f"interview prep, etc.).\n"
            f"5. KEY TAKEAWAYS — bullet lines starting with a checkmark emoji (✅), 5-8 bullets.\n"
            f"6. TOPICS & KEYWORDS — one line or short paragraph of comma-separated keywords "
            f"for search (not hashtags yet).\n"
            f"7. CALL TO ACTION — Like, Subscribe, notification bell, and invite a comment "
            f"(specific question related to the topic).\n"
            f"8. HASHTAGS — final section titled exactly: Hashtags\n"
            f"   On the next lines, output ONE LINE with many hashtags (single spaced): "
            f"include at least 35 hashtags, aim for 45-55 if you stay under the character limit. "
            f"Mix high-traffic tags (#python #coding #programming #learntocode #developer #tech "
            f"#softwareengineer #codinglife #computerscience) with topic-specific tags, "
            f"{cfg.LANGUAGE.lower()} ecosystem tags, tutorial/learning tags, and interview/career "
            f"tags (#codinginterview #interviewprep #pythondeveloper). "
            f"No spaces inside a tag; use #CamelCase or single words. "
            f"Do not repeat the exact same hashtag twice.\n\n"
            f"Rules:\n"
            f"- No video chapters or timestamps.\n"
            f"- Plain text only (no markdown ** or links unless you add a single placeholder "
            f"like 'Channel link in bio').\n"
            f"- Target 2500-4500 characters total; must stay under 5000 characters.\n"
            f"- Tone: professional, enthusiastic, clear — not spammy sentences, but the hashtag "
            f"line can be dense as is normal on YouTube.\n"
            f"- Output ONLY the description text, nothing else."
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
