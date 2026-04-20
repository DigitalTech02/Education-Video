import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# ── Root paths ──────────────────────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = PROJECT_ROOT / "output"
ASSETS_DIR = PROJECT_ROOT / "assets"

# ── Output sub-directories (created automatically) ──────────────────────────
CONTENT_DIR = OUTPUT_DIR / "content"
HTML_VIDEO_DIR = OUTPUT_DIR / "html_videos"
PDF_VIDEO_DIR = OUTPUT_DIR / "pdf_videos"
METADATA_DIR = OUTPUT_DIR / "metadata"
THUMBNAIL_DIR = OUTPUT_DIR / "thumbnails"
FIRST_SLIDE_DIR = OUTPUT_DIR / "first_slides"
FIRST_SLIDE_VIDEO_DIR = OUTPUT_DIR / "first_slide_videos"
STITCH_DIR = OUTPUT_DIR / "stitched"
FINAL_DIR = OUTPUT_DIR / "final"

for _d in [CONTENT_DIR, HTML_VIDEO_DIR, PDF_VIDEO_DIR, METADATA_DIR,
           THUMBNAIL_DIR, FIRST_SLIDE_DIR, FIRST_SLIDE_VIDEO_DIR,
           STITCH_DIR, FINAL_DIR]:
    _d.mkdir(parents=True, exist_ok=True)

# ── Secrets (loaded from .env) ──────────────────────────────────────────────
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
GOOGLE_APPLICATION_CREDENTIALS = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "")
YOUTUBE_CLIENT_SECRETS = os.getenv("YOUTUBE_CLIENT_SECRETS", str(ASSETS_DIR / "client_secrets.json"))
YOUTUBE_TOKEN_PICKLE = os.getenv("YOUTUBE_TOKEN_PICKLE", str(ASSETS_DIR / "token.pickle"))
CHROMEDRIVER_PATH = os.getenv("CHROMEDRIVER_PATH", "chromedriver")
FFMPEG_PATH = os.getenv("FFMPEG_PATH", "ffmpeg")
FFPROBE_PATH = os.getenv("FFPROBE_PATH", str(Path(os.getenv("FFMPEG_PATH", "ffprobe")).parent / "ffprobe.exe"))

# ── OpenAI settings ─────────────────────────────────────────────────────────
# Stronger default for lesson outline, slides, and code (fewer repeats, better structure)
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1")
# Dedicated model for lesson outline JSON (can match OPENAI_MODEL)
OPENAI_LESSON_MODEL = os.getenv("OPENAI_LESSON_MODEL", OPENAI_MODEL)
# Step 1b (slide + code narration): denser, pro voiceover
OPENAI_NARRATION_MODEL = os.getenv("OPENAI_NARRATION_MODEL", "gpt-4.1")

# Pedagogy / content shape
# ── Video length presets (slide count + narration density) ─────────────────
# Set VIDEO_LENGTH_TARGET to 7 | 10 | 15 | 20 (or 20+). Env: VIDEO_LENGTH_TARGET=15
# Shorter targets use fewer slides and tighter slide voiceover — they do NOT reduce
# CODE_MAX_LINES or code-segment narration (editor demo stays substantive).
_VIDEO_LENGTH_TARGET_RAW = os.getenv("VIDEO_LENGTH_TARGET", "10").strip().lower()


def _normalize_video_length_key(key: str) -> str:
    k = (key or "15").strip().lower().rstrip("+")
    aliases = {"long": "20", "extended": "20", "full": "20", "20+": "20"}
    k = aliases.get(k, k)
    if k not in ("7", "10", "15", "20"):
        return "10"
    return k


_VIDEO_LENGTH_TARGET = _normalize_video_length_key(_VIDEO_LENGTH_TARGET_RAW)

# Marp slide roles per target (order matters for step 1 outline). RECAP is always last.
_SLIDE_ROLE_PRESETS: dict[str, list[str]] = {
    # ~7 min: essentials + code; one interview slide; perf + pitfalls combined on one card
    "7": [
        "HOOK",
        "WHY_IT_MATTERS",
        "CORE_CONCEPT",
        "CODE_WALKTHROUGH",
        "INTERVIEW_CORNER",
        "PERFORMANCE_COMPLEXITY",
        "RECAP",
    ],
    # ~10 min: full teaching arc but drops standalone CHALLENGE (fold hint into recap/pitfall)
    "10": [
        "HOOK",
        "WHY_IT_MATTERS",
        "CORE_CONCEPT",
        "VISUAL_ANALOGY",
        "CODE_WALKTHROUGH",
        "INTERVIEW_CORNER",
        "INTERVIEW_FOLLOWUP",
        "COMMON_PITFALL",
        "PERFORMANCE_COMPLEXITY",
        "RECAP",
    ],
    # ~15 min: default full arc
    "15": [
        "HOOK",
        "WHY_IT_MATTERS",
        "CORE_CONCEPT",
        "VISUAL_ANALOGY",
        "CODE_WALKTHROUGH",
        "INTERVIEW_CORNER",
        "INTERVIEW_FOLLOWUP",
        "COMMON_PITFALL",
        "PERFORMANCE_COMPLEXITY",
        "CHALLENGE",
        "RECAP",
    ],
    # 20+ min: extra practice slide before recap
    "20": [
        "HOOK",
        "WHY_IT_MATTERS",
        "CORE_CONCEPT",
        "VISUAL_ANALOGY",
        "CODE_WALKTHROUGH",
        "INTERVIEW_CORNER",
        "INTERVIEW_FOLLOWUP",
        "COMMON_PITFALL",
        "PERFORMANCE_COMPLEXITY",
        "CHALLENGE",
        "PRACTICE_VARIATION",
        "RECAP",
    ],
}

# Scales slide voiceover word targets in step 1b (code narration unchanged).
_NARRATION_WORD_SCALE_BY_TARGET: dict[str, float] = {
    "7": 0.55,
    "10": 0.78,
    "15": 1.0,
    "20": 1.1,
}


def get_video_length_target() -> str:
    """Active preset key: '7', '10', '15', or '20'."""
    return _VIDEO_LENGTH_TARGET


def set_video_length_target(key: str) -> None:
    """Override preset for this process (e.g. main.py --length)."""
    global _VIDEO_LENGTH_TARGET
    _VIDEO_LENGTH_TARGET = _normalize_video_length_key(key)


def get_slide_roles() -> list[str]:
    """Slide role sequence for the active VIDEO_LENGTH_TARGET."""
    return list(_SLIDE_ROLE_PRESETS[_VIDEO_LENGTH_TARGET])


def get_target_slide_count() -> int:
    return len(get_slide_roles())


def get_narration_word_scale() -> float:
    """Multiplier for slide (not code) narration word ranges."""
    return float(_NARRATION_WORD_SCALE_BY_TARGET[_VIDEO_LENGTH_TARGET])


# Back-compat: equals full 15-minute arc length (11). Prefer get_target_slide_count().
TARGET_SLIDE_COUNT = len(_SLIDE_ROLE_PRESETS["15"])

CODE_MAX_LINES = 65
RECAP_VIDEO_SECONDS = 5
OUTRO_VIDEO_SECONDS = 8

# ── Content / language ─────────────────────────────────────────────────────
LANGUAGE = "Python"
SERIES_TITLE = "Python Concepts"

# ── Item range to process (change per batch) ────────────────────────────────
START_INDEX = 22
END_INDEX = 22

# ── Typing animation settings ──────────────────────────────────────────────
TYPING_SPEED_MS = 200          # milliseconds per character
LINE_PAUSE_MS = 300            # milliseconds between lines
TYPING_SPEED_SEC = TYPING_SPEED_MS / 1000
LINE_PAUSE_SEC = LINE_PAUSE_MS / 1000

# ── Screen recording ───────────────────────────────────────────────────────
SCREEN_WIDTH = 1920
SCREEN_HEIGHT = 1080
RECORDING_FPS = 30
CROP_TOP_PERCENT = 0.15
CROP_BOTTOM_PERCENT = 0.05

# ── PDF-to-video settings ──────────────────────────────────────────────────
WORDS_PER_MINUTE = 200
MIN_SLIDE_SECONDS = 8
PDF_VIDEO_FPS = 1

# ── Video stitching ────────────────────────────────────────────────────────
STITCH_RESOLUTION = "1920x1080"
STITCH_FPS = 30
MIDDLE_SLIDE_VIDEO = str(ASSETS_DIR / "middleslide_video_4seconds_optimized.mp4")
LAST_SLIDE_VIDEO = str(ASSETS_DIR / "lastslide_video_5seconds.mp4")
BACKGROUND_MUSIC = str(ASSETS_DIR / "Quiet_Reflections.mp3")

# ── Thumbnail settings ─────────────────────────────────────────────────────
THUMBNAIL_BASE_IMAGE = str(ASSETS_DIR / "maxresdefault.jpg")
THUMBNAIL_OVERLAY_IMAGE = str(ASSETS_DIR / "overlay_image.png")
THUMBNAIL_FONT = str(ASSETS_DIR / "arial.ttf")
# Upper-left badge on generated thumbnails (topic clarity). Empty string = skip badge.
THUMBNAIL_CHANNEL_BADGE = os.getenv("THUMBNAIL_CHANNEL_BADGE", "PYTHON")

# ── OpenAI TTS settings ──────────────────────────────────────────────────────
TTS_MODEL = os.getenv("TTS_MODEL", "tts-1-hd")
TTS_VOICE = "nova"              # natural, friendly voice; alternatives: alloy, shimmer, onyx
TTS_SPEAKING_RATE = 1.0
BG_MUSIC_VOLUME = 0.0             # 0 = no background music (disabled)
BG_MUSIC_VOLUME_HIGH = 0.0        # 0 = no background music (disabled)

# ── Asset: typing sound for HTML animation ──────────────────────────────────
TYPING_SOUND = str(PROJECT_ROOT / "typing_sound.mp3")

# ── Single channel teaching strategy (used for every video in Step 1) ─────────
# Edit this one block to change tone and pedagogy across all generated content.




CHANNEL_TEACHING_STRATEGY = """
ROLE:
You are an expert computer science educator creating high-quality training video content.
Your job is to produce clear, structured, professional, and concise educational material.

AUDIENCE:
Smart beginners and working developers who want:
- Strong conceptual clarity
- Practical understanding
- Interview readiness

GOAL:
By the end, the viewer must be able to:
1. Explain the concept clearly in simple terms
2. Understand how it works step-by-step
3. Recognize when and why to use it
4. Write or explain the code in an interview

CORE TEACHING PRINCIPLES:

1. TEACH FIRST (NOT STORYTELLING)
- No long anecdotes, narratives, or fluff
- One short motivation line is allowed, then teach immediately
- Every sentence must add learning value

2. CLARITY OVER COMPLEXITY
- Use simple, direct language
- Define technical terms once, then reuse
- Prefer short sentences and precise wording

3. STRUCTURED THINKING
Always follow this teaching flow:
- Problem → Idea → Example → Code → Why it works → Tradeoffs

4. SHOW → THEN NAME
- Start with a small example or intuition
- Then introduce the formal concept and terminology

5. CONTRAST FOR UNDERSTANDING
- Show naive/wrong approach briefly
- Then show the correct approach and why it’s better

6. PRACTICAL RELEVANCE
- Mention where it appears in real systems OR interviews (1–2 lines only)

7. INTERVIEW READINESS
- Include a short “how to explain this in an interview” section (2–3 sentences max)

TONE & STYLE:

- Professional, calm, and precise
- No hype, no clickbait, no filler phrases
- No unnecessary metaphors
- No repetition
- No “journey”, “imagine this”, or storytelling framing
- Avoid vague phrases like “basically”, “kind of”, “stuff”

OUTPUT STRUCTURE (STRICT):

Generate content in this exact structure:

1. TITLE
- Must include category + specific concept (+ language if relevant)
- Example: "Sorting Algorithms — Merge Sort in Python"

2. HOOK (1–2 sentences)
- State what will be learned
- Optional: one practical motivation

3. PROBLEM
- What problem are we solving?

4. INTUITION
- Simple mental model (no heavy jargon)

5. STEP-BY-STEP EXAMPLE
- Small, concrete walkthrough

6. ALGORITHM / IDEA
- Clear explanation of the method

7. CODE (Python)
- Clean, readable, well-commented
- No unnecessary complexity

8. WHY IT WORKS
- Explain correctness simply

9. TIME & SPACE COMPLEXITY
- With brief explanation

10. TRADEOFFS
- When to use vs not use

11. COMMON PITFALL
- Real mistake learners make

12. INTERVIEW ANSWER (2–3 sentences)
- Concise, speakable explanation

CONSTRAINTS:

- Target runtime: 10–18 minutes equivalent content
- No side topics or unrelated concepts
- No long paragraphs (max 3–4 lines each)
- Avoid redundancy
- Keep focus strictly on the topic

QUALITY BAR:

If the viewer pauses the video:
- They can follow without confusion
- They can restate the idea in their own words
- They can explain it in an interview the next day

Fail if:
- Content is vague
- Content is bloated
- Content is unfocused
- Content prioritizes style over clarity
""".strip()

# Optional: text used only for step 1b voiceover prompts. If unset/empty, the OUTPUT STRUCTURE block
# above is stripped automatically so TTS does not echo labels like "Title", "Hook", "INTUITION".
CHANNEL_NARRATION_STRATEGY = ""




CHANNEL_TEACHING_STRATEGY1 = """
Audience: smart beginners and working developers who want clarity plus interview relevance.
Promise: they will understand what this is, why it matters, and how to explain it in an interview.

Primary mode: teaching first — not storytelling. Use a short motivation line where it helps, but
do not pad with anecdotes, extended metaphors, “journey” framing, or tangential examples. Every
segment must advance understanding of this topic only.

Tone: professional, calm, direct — expert but never condescending. Plain language first; define
technical terms once, then reuse. Short sentences; one main idea per bullet. No clickbait or
empty hype.

Subject line and first slide:
- The video subject must be explicit everywhere it matters: category + specific concept + Python when
  relevant (e.g. “Sorting algorithms — Merge sort in Python”). Vague titles or hook-only titles are
  wrong; curiosity belongs in the body, not in place of the subject.
- The first planned slide (HOOK) still names what the viewer will learn; hook angle is one short
  clause, not a substitute for the topic.

Runtime and density:
- Target finished video length under ~20 minutes; simpler or narrower topics aim for ~12–15 minutes.
- Prefer fewer, clearer beats over extra “meat” (side topics, lore, or multiple unrelated examples).
- If depth competes with length, cut breadth and keep one through-line from problem → idea → code →
  tradeoffs.

Pedagogy (outline, slide copy, code comments, and voiceover):
- Motivation early: one sentence on why this appears in real code or interviews — then teach.
- Mental model: one clear picture before heavy detail.
- Show then name: small concrete example or code, then the concept name and rule.
- Contrast: naive/wrong vs correct so the difference is felt.
- Pitfall: the mistake people actually make and how to avoid it.
- Interview: a crisp 2–3 sentence answer they could say aloud (only on interview slides or when the
  slide role calls for it — do not force interview asides on every slide).
- Voiceover (second pass): same bar — explain, connect, and check understanding; avoid rambling
  stories or repeating the hook narrative; every paragraph should teach something new.

Pacing: depth on one topic over breadth. Avoid repeating the same motivation on later slides; each
segment adds new information. Visuals and code stay readable (no walls of text).

Quality bar: a motivated viewer could follow with captions; they could explain the idea to someone
else the next day.
""".strip()

# ── Accent colour palette (rotated per slide or per video) ──────────────────
ACCENT_PALETTE = [
    (97, 218, 251),    # cyan
    (255, 107, 107),   # coral red
    (78, 205, 196),    # teal
    (255, 195, 0),     # amber
    (162, 155, 254),   # lavender
    (0, 210, 150),     # emerald
]

# ── Slide gradient themes (rotated per video batch) ─────────────────────────
SLIDE_THEMES = [
    {"top": (24, 24, 36),  "bot": (40, 40, 60),  "name": "midnight"},
    {"top": (15, 25, 40),  "bot": (25, 50, 65),  "name": "ocean"},
    {"top": (30, 15, 40),  "bot": (50, 30, 60),  "name": "purple_haze"},
    {"top": (20, 30, 25),  "bot": (35, 55, 45),  "name": "forest"},
    {"top": (35, 20, 20),  "bot": (55, 35, 40),  "name": "ember"},
]

# ── Slide infographics (structured JSON → Pillow render; PNG beside slides) ─
SHOW_SLIDE_INFOGRAPHIC = True
INFOGRAPHIC_MODEL = os.getenv("INFOGRAPHIC_MODEL", "gpt-4.1")
INFOGRAPHIC_PANEL_W = 510
INFOGRAPHIC_PANEL_H = 860

# ── Background music tracks (rotated per video) ────────────────────────────
MUSIC_TRACKS = [
    str(ASSETS_DIR / "Quiet_Reflections.mp3"),
]

# ── Ideas list (the content topics for this batch) ──────────────────────────
IDEAS = [
    "Use decorators to modify function behavior dynamically in Python",
]


IDEAS1 = [
    "Define and use variables with different data types for versatile programming.",
    "Write conditional statements to control program flow.",
    "Implement for and while loops to iterate through data efficiently.",
    "Create reusable functions with parameters and return values.",
    "Use list comprehensions for concise data transformations.",
    "Manipulate dictionaries with key-value pairs for quick lookups.",
    "Perform set operations like union and intersection for unique data.",
    "Create and use tuples for immutable data collections.",
    "Manipulate and format strings for cleaner output.",
    "Read and write files for handling external data storage.",
    "Handle errors gracefully using try-except blocks.",
    "Slice lists to access specific portions of data.",
    "Write and use lambda functions for inline logic.",
    "Apply map, filter, and reduce for functional programming tasks.",
    "Use decorators to modify function behavior dynamically.",
    "Create generators with yield for efficient data streaming.",
    "Organize code using modules and packages for better structure.",
    "Build and use classes to implement object-oriented programming.",
    "Compare lists and tuples for choosing the right data structure.",
    "Use comprehensions for concise creation of sets, lists, and dictionaries.",
    "Set up virtual environments for isolated Python projects.",
    "Work with APIs using HTTP requests and JSON parsing.",
    "Use regular expressions for pattern matching and text manipulation.",
    "Debug Python code effectively with print statements and tools.",
    "Write Pythonic code with idiomatic and readable practices.",
] 


IDEAS_VIRAL1 = [
    "Swap two variables in one line (without temp variable)",
    "Check if a list is empty (Pythonic way)",
    "Reverse a string in one line",
    "Get unique elements from a list instantly",
    "Flatten a list in one line",
    "Count occurrences using Counter",
    "Find duplicates in a list quickly",
    "Sort a dictionary by values",
    "Merge two dictionaries in one line",
    "Convert list to string efficiently",
    "Remove duplicates while preserving order",
    "Find max/min with key functions",
    "Use zip to combine lists smartly",
    "Loop with index using enumerate",
    "Create dictionary from two lists",
    "Use any() and all() like a pro",
    "Read file in one line",
    "Write clean one-line if-else (ternary)",
    "Generate random numbers properly",
    "Use f-strings for super clean formatting",
    "Handle missing dictionary keys safely",
    "Speed up loops using list comprehension",
    "Check multiple conditions cleanly",
    "Use unpacking (*args, **kwargs)",
    "Use '_' variable in loops (hidden trick)"
]

DS_VIRAL = [
    "List vs Tuple - when to use which (1 simple rule)",
    "Why sets are faster than lists (with example)",
    "Remove duplicates using set in one line",
    "Check membership: list vs set speed comparison",
    "Dictionary lookup in O(1) explained simply",
    "Use defaultdict to avoid key errors",
    "Count elements using Counter in one line",
    "Stack using Python list (push/pop demo)",
    "Queue using deque (why list is slow)",
    "Fastest way to reverse a list",
    "Slice trick every Python dev should know",
    "Top 3 list methods you must know",
    "Merge two lists efficiently",
    "Sort list of tuples by second value",
    "Find max item in dictionary",
    "Convert list to set and back (hidden trick)",
    "Nested dictionary access made easy",
    "Use heapq for top K elements",
    "Why tuple is faster than list",
    "Memory difference: list vs tuple",
    "Use frozenset (rare but powerful)",
    "Use OrderedDict (when order matters)",
    "Dictionary comprehension in one line",
    "2D list (matrix) basics in Python",
    "Flatten nested list in one line"
]