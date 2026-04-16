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
OPENAI_MODEL = "gpt-4o-mini"

# ── Content / language ─────────────────────────────────────────────────────
LANGUAGE = "Python"
SERIES_TITLE = "Python Concepts"

# ── Item range to process (change per batch) ────────────────────────────────
START_INDEX = 1
END_INDEX = 5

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

# ── OpenAI TTS settings ──────────────────────────────────────────────────────
TTS_MODEL = "tts-1"
TTS_VOICE = "nova"              # natural, friendly voice; alternatives: alloy, shimmer, onyx
TTS_SPEAKING_RATE = 1.0
BG_MUSIC_VOLUME = 0.02          # background music volume during narration (3%)
BG_MUSIC_VOLUME_HIGH = 0.02     # background music volume during silent transitions (5% max)

# ── Asset: typing sound for HTML animation ──────────────────────────────────
TYPING_SOUND = str(PROJECT_ROOT / "typing_sound.mp3")

# ── Ideas list (the content topics for this batch) ──────────────────────────
IDEAS = [
    "List vs Tuple - when to use which (1 simple rule)",
    "Why sets are faster than lists (with example)",
     "Remove duplicates using set in one line",
    "Check membership: list vs set speed comparison",
    "Dictionary lookup in O(1) explained simply", 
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