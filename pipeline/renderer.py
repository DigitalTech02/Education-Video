"""
Programmatic video renderer using Pillow + ffmpeg pipe.

Renders pixel-perfect 1920x1080 frames for:
  - Code typing animations (VS Code-style editor with syntax highlighting)
  - Presentation slides (dark gradient with modern typography)
  - Title cards and transition cards
  - Fade transitions between frames/sections
  - Contextual infographics (right-side panel on presentation slides)

No Chrome, Selenium, or screen recording needed.
"""

import math
import os
import re as _re_module
import subprocess
from typing import Optional

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from pygments import lex
from pygments.lexers import PythonLexer
from pygments.token import Token

import config as cfg

# ── Resolution ───────────────────────────────────────────────────────────────
WIDTH = 1920
HEIGHT = 1080
FPS = 30

# ── One Dark Pro inspired colour palette ─────────────────────────────────────
BG_DARK = (30, 30, 30)          # editor background
BG_PANEL = (37, 37, 38)         # sidebar / gutter
BG_TITLEBAR = (50, 50, 50)      # title bar
BG_GRADIENT_TOP = (24, 24, 36)  # slide gradient top
BG_GRADIENT_BOT = (40, 40, 60)  # slide gradient bottom
TEXT_DEFAULT = (212, 212, 212)   # default text
TEXT_GUTTER = (100, 100, 100)   # line numbers
ACCENT = (97, 218, 251)         # cyan accent (default)
CURSOR_COLOR = (220, 220, 220)  # blinking cursor
BG_LINE_HIGHLIGHT = (40, 44, 52)  # current line highlight in editor
BG_OUTPUT_PANEL = (25, 25, 25)    # output/terminal panel background

# Pygments token -> RGB
TOKEN_COLORS = {
    Token.Keyword:              (198, 120, 221),  # purple
    Token.Keyword.Namespace:    (198, 120, 221),
    Token.Keyword.Constant:     (198, 120, 221),
    Token.Name.Function:        (97, 175, 239),   # blue
    Token.Name.Function.Magic:  (97, 175, 239),
    Token.Name.Class:           (229, 192, 123),   # yellow
    Token.Name.Decorator:       (229, 192, 123),
    Token.Name.Builtin:         (97, 175, 239),
    Token.Name.Builtin.Pseudo:  (224, 108, 117),   # red
    Token.Literal.String:       (152, 195, 121),   # green
    Token.Literal.String.Doc:   (152, 195, 121),
    Token.Literal.String.Affix: (198, 120, 221),
    Token.Literal.String.Interpol: (198, 120, 221),
    Token.Literal.Number:       (209, 154, 102),   # orange
    Token.Literal.Number.Integer: (209, 154, 102),
    Token.Literal.Number.Float: (209, 154, 102),
    Token.Comment:              (92, 99, 112),     # grey
    Token.Comment.Single:       (92, 99, 112),
    Token.Operator:             (86, 182, 194),    # teal
    Token.Operator.Word:        (198, 120, 221),
    Token.Punctuation:          (171, 178, 191),
    Token.Name:                 (224, 108, 117),
}

# ── Fonts (loaded lazily) ────────────────────────────────────────────────────
_font_cache: dict[str, ImageFont.FreeTypeFont] = {}

MONO_FONT = "C:/Windows/Fonts/consola.ttf"
MONO_BOLD = "C:/Windows/Fonts/consolab.ttf"
UI_FONT = "C:/Windows/Fonts/segoeui.ttf"
UI_BOLD = "C:/Windows/Fonts/segoeuib.ttf"
UI_LIGHT = "C:/Windows/Fonts/segoeuil.ttf"


def _font(path: str, size: int) -> ImageFont.FreeTypeFont:
    key = f"{path}:{size}"
    if key not in _font_cache:
        _font_cache[key] = ImageFont.truetype(path, size)
    return _font_cache[key]


# ── Low-level drawing helpers ────────────────────────────────────────────────

def _gradient_bg(w: int = WIDTH, h: int = HEIGHT,
                 top: tuple = BG_GRADIENT_TOP,
                 bot: tuple = BG_GRADIENT_BOT) -> Image.Image:
    """Create a vertical linear gradient background."""
    img = Image.new("RGB", (w, h))
    pixels = img.load()
    for y in range(h):
        ratio = y / h
        r = int(top[0] + (bot[0] - top[0]) * ratio)
        g = int(top[1] + (bot[1] - top[1]) * ratio)
        b = int(top[2] + (bot[2] - top[2]) * ratio)
        for x in range(w):
            pixels[x, y] = (r, g, b)
    return img


def _gradient_bg_fast(w: int = WIDTH, h: int = HEIGHT,
                      top: tuple = BG_GRADIENT_TOP,
                      bot: tuple = BG_GRADIENT_BOT) -> Image.Image:
    """Faster gradient via numpy."""
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    for c in range(3):
        arr[:, :, c] = np.linspace(top[c], bot[c], h, dtype=np.uint8)[:, None]
    return Image.fromarray(arr)


def _color_for_token(ttype) -> tuple:
    while ttype:
        if ttype in TOKEN_COLORS:
            return TOKEN_COLORS[ttype]
        ttype = ttype.parent
    return TEXT_DEFAULT


def _fade(img_a: Image.Image, img_b: Image.Image, alpha: float) -> Image.Image:
    """Blend two images: alpha=0 is img_a, alpha=1 is img_b."""
    return Image.blend(img_a, img_b, alpha)


# ── ffmpeg pipe writer ───────────────────────────────────────────────────────

class VideoWriter:
    """Writes frames via OpenCV (fast), then muxes audio via ffmpeg if needed."""

    def __init__(self, output_path: str, w: int = WIDTH, h: int = HEIGHT,
                 fps: int = FPS, audio_path: Optional[str] = None):
        self.final_path = output_path
        self.audio_path = audio_path
        self.w = w
        self.h = h
        self.fps = fps

        if audio_path:
            self._tmp_path = output_path + ".tmp.mp4"
        else:
            self._tmp_path = output_path

        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        self._writer = cv2.VideoWriter(self._tmp_path, fourcc, fps, (w, h))

    def write_frame(self, img: Image.Image):
        arr = np.array(img)
        self._writer.write(cv2.cvtColor(arr, cv2.COLOR_RGB2BGR))

    def write_frames(self, img: Image.Image, count: int):
        arr = np.array(img)
        bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
        for _ in range(count):
            self._writer.write(bgr)

    def close(self) -> int:
        self._writer.release()

        if self.audio_path:
            cmd = [
                cfg.FFMPEG_PATH, "-y",
                "-i", self._tmp_path,
                "-i", self.audio_path,
                "-c:v", "libx264", "-preset", "fast", "-crf", "20",
                "-pix_fmt", "yuv420p",
                "-filter_complex", "[1:a]apad,aresample=44100[a]",
                "-map", "0:v:0", "-map", "[a]",
                "-c:a", "aac", "-b:a", "192k", "-ac", "2",
                "-movflags", "+faststart",
                "-shortest",
                self.final_path,
            ]
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)
            import os
            os.remove(self._tmp_path)
        else:
            self._reencode_h264()
        return 0

    def _reencode_h264(self):
        """Re-encode from mp4v to H.264 for broad player compatibility."""
        if self._tmp_path == self.final_path:
            tmp = self.final_path + ".tmp_cv.mp4"
            import os
            # Windows: rename fails if tmp already exists (e.g. interrupted prior run).
            if os.path.exists(tmp):
                os.remove(tmp)
            os.rename(self.final_path, tmp)
            cmd = [
                cfg.FFMPEG_PATH, "-y", "-i", tmp,
                "-c:v", "libx264", "-preset", "fast", "-crf", "20",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                "-an", self.final_path,
            ]
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)
            os.remove(tmp)


# ── Code editor renderer ────────────────────────────────────────────────────

GUTTER_W = 80
TITLEBAR_H = 40
CODE_FONT_SIZE = 22
LINE_HEIGHT = 32
CODE_PAD_LEFT = 20
CODE_PAD_TOP = 16
MAX_VISIBLE_LINES = (HEIGHT - TITLEBAR_H - CODE_PAD_TOP) // LINE_HEIGHT


def _tokenize_code(code: str) -> list[list[tuple]]:
    """Tokenize Python code into per-line lists of (token_type, text)."""
    lexer = PythonLexer()
    lines: list[list[tuple]] = [[]]
    for ttype, value in lex(code, lexer):
        parts = value.split("\n")
        for i, part in enumerate(parts):
            if i > 0:
                lines.append([])
            if part:
                lines[-1].append((ttype, part))
    return lines


def render_editor_frame(tokenized_lines: list[list[tuple]],
                        visible_chars: int,
                        title: str = "code.py",
                        show_cursor: bool = True,
                        output_text: str = "",
                        show_output: bool = False) -> Image.Image:
    """Render a single frame of the code editor with `visible_chars` characters typed.

    When show_output is True, an output panel is drawn at the bottom.
    """
    editor_h = HEIGHT if not show_output else HEIGHT - 160
    img = Image.new("RGB", (WIDTH, HEIGHT), BG_DARK)
    draw = ImageDraw.Draw(img)

    # Title bar
    draw.rectangle([0, 0, WIDTH, TITLEBAR_H], fill=BG_TITLEBAR)
    tf = _font(UI_FONT, 14)
    draw.ellipse([14, 12, 26, 24], fill=(255, 95, 87))
    draw.ellipse([34, 12, 46, 24], fill=(255, 189, 46))
    draw.ellipse([54, 12, 66, 24], fill=(39, 201, 63))
    draw.text((90, 10), title, fill=TEXT_DEFAULT, font=tf)

    # Gutter background
    draw.rectangle([0, TITLEBAR_H, GUTTER_W, editor_h], fill=BG_PANEL)

    mono = _font(MONO_FONT, CODE_FONT_SIZE)
    mono_bold = _font(MONO_BOLD, CODE_FONT_SIZE)
    gutter_font = _font(MONO_FONT, CODE_FONT_SIZE - 4)

    max_vis = (editor_h - TITLEBAR_H - CODE_PAD_TOP) // LINE_HEIGHT
    chars_left = visible_chars
    cursor_x, cursor_y = None, None
    first_visible = 0
    current_typing_line = -1

    total_typed_lines = 0
    temp_chars = visible_chars
    for line_tokens in tokenized_lines:
        line_len = sum(len(t[1]) for t in line_tokens)
        if temp_chars <= 0:
            break
        total_typed_lines += 1
        temp_chars -= line_len + 1
    current_typing_line = total_typed_lines - 1

    if total_typed_lines > max_vis:
        first_visible = total_typed_lines - max_vis

    for line_idx, line_tokens in enumerate(tokenized_lines):
        line_len = sum(len(t[1]) for t in line_tokens)

        if chars_left <= 0:
            break

        display_idx = line_idx - first_visible
        y = TITLEBAR_H + CODE_PAD_TOP + display_idx * LINE_HEIGHT

        # Current-line highlight
        if display_idx >= 0 and line_idx == current_typing_line:
            draw.rectangle([GUTTER_W, y, WIDTH, y + LINE_HEIGHT],
                           fill=BG_LINE_HIGHLIGHT)

        if display_idx >= 0:
            ln_text = str(line_idx + 1)
            ln_w = gutter_font.getlength(ln_text)
            ln_fill = TEXT_DEFAULT if line_idx == current_typing_line else TEXT_GUTTER
            draw.text((GUTTER_W - ln_w - 12, y + 2), ln_text,
                      fill=ln_fill, font=gutter_font)

        x = GUTTER_W + CODE_PAD_LEFT

        for ttype, text in line_tokens:
            available = min(len(text), chars_left)
            visible_text = text[:available]
            color = _color_for_token(ttype)

            if display_idx >= 0:
                is_kw = ttype in Token.Keyword
                f = mono_bold if is_kw else mono
                draw.text((x, y), visible_text, fill=color, font=f)
                x += f.getlength(visible_text)

            chars_left -= available
            if chars_left <= 0:
                cursor_x, cursor_y = x, y
                break

        if chars_left > 0:
            chars_left -= 1
            if chars_left == 0:
                if display_idx >= 0:
                    cursor_x = GUTTER_W + CODE_PAD_LEFT
                    cursor_y = y + LINE_HEIGHT

    if show_cursor and cursor_x is not None and cursor_y is not None:
        if 0 <= cursor_y < editor_h - 4:
            draw.rectangle([cursor_x, cursor_y, cursor_x + 2, cursor_y + LINE_HEIGHT - 4],
                           fill=CURSOR_COLOR)

    # Output panel at the bottom
    if show_output and output_text:
        panel_y = editor_h
        draw.rectangle([0, panel_y, WIDTH, HEIGHT], fill=BG_OUTPUT_PANEL)
        draw.rectangle([0, panel_y, WIDTH, panel_y + 1], fill=(60, 60, 60))
        label_font = _font(UI_FONT, 13)
        draw.text((12, panel_y + 6), "OUTPUT", fill=(100, 100, 100), font=label_font)
        out_font = _font(MONO_FONT, 18)
        out_y = panel_y + 28
        for line in output_text.strip().splitlines()[:5]:
            draw.text((16, out_y), line[:120], fill=(0, 200, 120), font=out_font)
            out_y += 24

    return img


def total_chars(code: str) -> int:
    """Total characters including newlines (for animation progress)."""
    lines = code.split("\n")
    return sum(len(l) for l in lines) + len(lines) - 1


# ── Slide renderer ───────────────────────────────────────────────────────────

SLIDE_MARGIN_X = 160
SLIDE_MARGIN_TOP = 140
SLIDE_LINE_SPACING = 14


def _parse_slide_content(text: str) -> list[dict]:
    """Parse Marp-style text into a list of content elements.

    Recognises sub-bullets (lines that start with whitespace + '- ') and
    preserves inline code (backtick) and bold (**) markers for the renderer.
    """
    import re as _re
    elements = []
    for line in text.split("\n"):
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("# "):
            elements.append({"type": "h1", "text": stripped[2:]})
        elif stripped.startswith("## "):
            elements.append({"type": "h2", "text": stripped[3:]})
        elif stripped.startswith("### "):
            elements.append({"type": "h3", "text": stripped[4:]})
        elif stripped.startswith("```"):
            elements.append({"type": "code_fence", "text": stripped})
        elif stripped.startswith("> "):
            elements.append({"type": "blockquote", "text": stripped[2:]})
        elif _re.match(r"^\s{2,}[-*]\s", line):
            elements.append({"type": "sub_bullet", "text": stripped.lstrip("-* ")})
        elif stripped.startswith("- ") or stripped.startswith("* "):
            elements.append({"type": "bullet", "text": stripped[2:]})
        else:
            elements.append({"type": "body", "text": stripped})
    return elements


def _estimate_slide_height(elements: list[dict], scale: float = 1.0) -> int:
    """Rough estimate of total rendered height for content-fitting."""
    y = SLIDE_MARGIN_TOP
    lh = int(38 * scale)
    sp = int(SLIDE_LINE_SPACING * scale)
    in_code = False
    for elem in elements:
        if elem["type"] == "code_fence":
            in_code = not in_code
            continue
        if in_code:
            y += int(36 * scale)
            continue
        if elem["type"] == "h1":
            y += int(102 * scale)
        elif elem["type"] == "h2":
            y += int(56 * scale)
        elif elem["type"] == "h3":
            y += int(46 * scale)
        elif elem["type"] == "sub_bullet":
            y += lh + sp
        else:
            words = elem["text"].split()
            est_lines = max(1, len(words) // 10)
            y += lh * est_lines + sp
    return y


def _draw_rich_text(draw: ImageDraw.Draw, text: str, x: int, y: int,
                    body_font, bold_font, code_font, fill: tuple,
                    max_width: int) -> int:
    """Draw text with inline `code` and **bold** spans. Returns lines used."""
    import re as _re
    segments = _re.split(r"(`[^`]+`|\*\*[^*]+\*\*)", text)
    line = ""
    cx, cy = x, y
    lines = 1
    line_height = 38

    for seg in segments:
        if not seg:
            continue
        if seg.startswith("`") and seg.endswith("`"):
            word_text = seg[1:-1]
            word_font = code_font
            word_fill = (152, 195, 121)
            is_code = True
        elif seg.startswith("**") and seg.endswith("**"):
            word_text = seg[2:-2]
            word_font = bold_font
            word_fill = (255, 255, 255)
            is_code = False
        else:
            word_text = seg
            word_font = body_font
            word_fill = fill
            is_code = False

        words = word_text.split()
        for w in words:
            ww = word_font.getlength(w + " ")
            if cx + ww > x + max_width and cx > x:
                cy += line_height
                cx = x
                lines += 1
            if is_code:
                pad = 4
                tw = word_font.getlength(w)
                badge_top = cy + 2
                badge_bot = cy + line_height - 6
                draw.rounded_rectangle(
                    [cx - pad, badge_top, cx + tw + pad, badge_bot],
                    radius=4, fill=(45, 45, 55)
                )
                text_y = badge_top + (badge_bot - badge_top - word_font.size) // 2
                draw.text((cx, text_y), w, fill=word_fill, font=word_font)
            else:
                draw.text((cx, cy), w, fill=word_fill, font=word_font)
            cx += word_font.getlength(w + " ")

    return lines


def _get_accent(slide_num: int = 0) -> tuple:
    palette = getattr(cfg, "ACCENT_PALETTE", [ACCENT])
    return palette[slide_num % len(palette)]


def _get_theme(video_idx: int = 0) -> dict:
    themes = getattr(cfg, "SLIDE_THEMES", [{"top": BG_GRADIENT_TOP, "bot": BG_GRADIENT_BOT}])
    return themes[video_idx % len(themes)]


def _draw_decorations(draw: ImageDraw.Draw, accent: tuple, slide_num: int):
    """Subtle geometric decorations to add visual interest."""
    alpha_color = tuple(max(0, c - 140) for c in accent)
    if slide_num % 3 == 0:
        draw.ellipse([WIDTH - 180, HEIGHT - 180, WIDTH - 20, HEIGHT - 20],
                     outline=alpha_color, width=2)
    elif slide_num % 3 == 1:
        draw.line([WIDTH - 160, 60, WIDTH - 60, 60], fill=alpha_color, width=2)
        draw.line([WIDTH - 110, 40, WIDTH - 110, 80], fill=alpha_color, width=2)
    else:
        for i in range(3):
            x = WIDTH - 140 + i * 30
            draw.rectangle([x, HEIGHT - 80, x + 16, HEIGHT - 64],
                           outline=alpha_color, width=1)


def _draw_progress_bar(draw: ImageDraw.Draw, slide_num: int,
                       total_slides: int, accent: tuple):
    """Thin progress bar at the bottom of the slide."""
    if total_slides <= 0:
        return
    bar_h = 4
    bar_y = HEIGHT - bar_h
    bg_color = tuple(c // 4 for c in accent)
    draw.rectangle([0, bar_y, WIDTH, HEIGHT], fill=bg_color)
    progress_w = int(WIDTH * slide_num / total_slides)
    draw.rectangle([0, bar_y, progress_w, HEIGHT], fill=accent)


def _dim_color(color: tuple, factor: float = 0.45) -> tuple:
    """Dim a colour toward the background for not-yet-narrated elements."""
    return tuple(int(c * factor) for c in color)


HIGHLIGHT_BG = (50, 55, 70)  # subtle light panel behind the active element


def _highlightable_weights(text: str) -> list[int]:
    """Return word-count weights for each non-code element on a slide.

    Headings get a minimum weight so the narrator's brief intro still
    has visible highlight time.  Longer bullets get proportionally more
    time because the narrator explains them at length.
    """
    elements = _parse_slide_content(text)
    weights: list[int] = []
    in_code = False
    for elem in elements:
        if elem["type"] == "code_fence":
            in_code = not in_code
            continue
        if in_code:
            continue
        wc = len(elem["text"].split())
        if elem["type"] in ("h1", "h2", "h3"):
            wc = max(wc, 6)
        else:
            wc = max(wc, 3)
        weights.append(wc)
    return weights


# ── Infographic system ────────────────────────────────────────────────────────

INFOGRAPHIC_X = 1250
INFOGRAPHIC_W = 510
INFOGRAPHIC_PAD = 24
TEXT_X_WITH_INFO = 120
TEXT_W_WITH_INFO = 1080

_COMPLEXITY_PATTERNS = [
    _re_module.compile(r"O\(\s*1\s*\)", _re_module.I),
    _re_module.compile(r"O\(\s*log\s*n\s*\)", _re_module.I),
    _re_module.compile(r"O\(\s*n\s*\)", _re_module.I),
    _re_module.compile(r"O\(\s*n\s*log\s*n\s*\)", _re_module.I),
    _re_module.compile(r"O\(\s*n\s*[\^*]\s*2\s*\)|O\(\s*n²\s*\)", _re_module.I),
]
_COMPLEXITY_LABELS = ["O(1)", "O(log n)", "O(n)", "O(n log n)", "O(n²)"]
_COMPLEXITY_WIDTHS = [0.10, 0.25, 0.45, 0.65, 0.90]

_INFO_KEYWORDS = {
    "COMPLEXITY": [r"O\(n", r"O\(1\)", r"complexity", r"big\s*o",
                   r"time\s*complexity"],
    "STACK": [r"\bstack\b", r"\bpush\b", r"\bpop\b", r"\bLIFO\b"],
    "QUEUE": [r"\bqueue\b", r"\benqueue\b", r"\bdequeue\b", r"\bFIFO\b"],
    "LIST_INDEX": [r"\bindex\b", r"list\[", r"\bslic(?:e|ing)\b",
                   r"my_list\["],
    "FLOW": [r"\bsteps?\b", r"how\s.*work", r"\bprocess\b",
             r"basic\s*steps", r"\boperation\b"],
    "COMPARE": [r"\bvs\.?\b", r"\bcompar", r"\bdifference\b",
                r"better\s*way", r"inefficien"],
    "API_NET": [r"\bAPI\b", r"\bHTTP\b", r"\brequest\b",
                r"\bresponse\b", r"\bendpoint\b", r"\bfetch\b"],
    "KEY_METRIC": [r"key\s*term", r"key\s*takeaway", r"\bremember\b",
                   r"\bsummary\b", r"\brecap\b"],
}

_INFO_PRIORITY = ["COMPLEXITY", "STACK", "QUEUE", "LIST_INDEX",
                   "FLOW", "COMPARE", "API_NET", "KEY_METRIC"]

_INFO_LABELS = {
    "COMPLEXITY": "COMPLEXITY",
    "STACK": "DATA STRUCTURE",
    "QUEUE": "DATA STRUCTURE",
    "LIST_INDEX": "DATA STRUCTURE",
    "FLOW": "PROCESS FLOW",
    "COMPARE": "COMPARISON",
    "API_NET": "ARCHITECTURE",
    "KEY_METRIC": "KEY INSIGHT",
}


def _detect_infographic_type(slide_text: str) -> str | None:
    """Detect which infographic type fits this slide, or None."""
    if not getattr(cfg, "SHOW_SLIDE_INFOGRAPHIC", True):
        return None
    low = slide_text.lower()
    for info_type in _INFO_PRIORITY:
        for pattern in _INFO_KEYWORDS[info_type]:
            if _re_module.search(pattern, low):
                return info_type
    return None


def _extract_big_o(text: str) -> list[tuple[str, float]]:
    """Extract O() notations found in text and return (label, bar_frac) pairs."""
    found = []
    for pat, label, w in zip(_COMPLEXITY_PATTERNS, _COMPLEXITY_LABELS,
                             _COMPLEXITY_WIDTHS):
        if pat.search(text):
            found.append((label, w))
    if not found:
        found = [("O(1)", 0.10), ("O(n)", 0.45), ("O(n²)", 0.90)]
    return found


def _extract_stack_values(text: str) -> list[str]:
    """Extract values pushed onto a stack from code examples."""
    vals = _re_module.findall(r"append\((\w+)\)", text)
    if not vals:
        vals = _re_module.findall(r"push\((\w+)\)", text)
    return vals[:5] if vals else ["1", "2", "3"]


def _extract_list_values(text: str) -> list[str]:
    """Extract list literal values for index diagrams."""
    m = _re_module.search(r"\[([0-9,\s]+)\]", text)
    if m:
        items = [v.strip() for v in m.group(1).split(",") if v.strip()]
        return items[:7]
    return ["10", "20", "30", "40", "50"]


def _extract_flow_steps(text: str) -> list[str]:
    """Extract 3-4 step labels from bold text or numbered items."""
    bold = _re_module.findall(r"\*\*([^*]{3,30})\*\*", text)
    if len(bold) >= 3:
        return bold[:4]
    numbered = _re_module.findall(r"(?:^|\n)\s*\d+\.\s*(.{3,40})", text)
    if len(numbered) >= 3:
        return numbered[:4]
    bullets = _re_module.findall(r"(?:^|\n)\s*[-*]\s+\*?\*?([^*\n]{3,35})", text)
    return bullets[:4] if len(bullets) >= 3 else ["Step 1", "Step 2", "Step 3"]


def _extract_heading(text: str) -> str:
    """Extract the first heading text from a slide."""
    m = _re_module.search(r"^#+\s+(.+)", text, _re_module.M)
    return m.group(1).strip()[:50] if m else "Key Concept"


# ── Individual infographic drawing functions ──────────────────────────────────

def _info_font(size: int, bold: bool = False):
    return _font(UI_BOLD if bold else UI_FONT, size)


def _info_mono(size: int):
    return _font(MONO_FONT, size)


def _draw_complexity_chart(draw: ImageDraw.Draw, text: str,
                           accent: tuple, theme: dict,
                           x: int, y: int, w: int, h: int):
    """Horizontal bar chart comparing Big-O complexities."""
    bars = _extract_big_o(text)
    bar_area_w = w - INFOGRAPHIC_PAD * 2
    bar_h = min(32, (h - 40) // max(len(bars), 1) - 12)
    label_font = _info_font(18, bold=True)
    val_font = _info_mono(16)

    cy = y + 10
    for label, frac in bars:
        bar_w = max(int(bar_area_w * frac), 20)
        r, g, b = accent
        intensity = 0.3 + 0.7 * frac
        bar_color = (int(r * intensity), int(g * intensity), int(b * intensity))

        draw.text((x, cy + 2), label, fill=(180, 180, 200), font=label_font)
        bx = x + 90
        draw.rounded_rectangle([bx, cy, bx + bar_w, cy + bar_h],
                               radius=4, fill=bar_color)

        speed = "Fast" if frac <= 0.15 else "Slow" if frac >= 0.8 else ""
        if speed:
            draw.text((bx + bar_w + 8, cy + 2), speed,
                      fill=(140, 140, 160), font=val_font)
        cy += bar_h + 14


def _draw_stack_diagram(draw: ImageDraw.Draw, text: str,
                        accent: tuple, theme: dict,
                        x: int, y: int, w: int, h: int):
    """Vertical stack of colored blocks with push/pop arrows."""
    vals = _extract_stack_values(text)
    block_w = min(160, w - 100)
    block_h = min(36, (h - 80) // max(len(vals), 1) - 6)
    bx = x + (w - block_w) // 2
    val_font = _info_mono(20)
    label_font = _info_font(15)
    arrow_font = _info_font(20, bold=True)

    draw.text((bx + block_w + 14, y), "push", fill=accent, font=label_font)
    draw.text((bx - 8, y), "v", fill=accent, font=arrow_font)

    cy = y + 28
    for i, val in enumerate(reversed(vals)):
        r, g, b = accent
        dim = 0.5 + 0.5 * (i / max(len(vals) - 1, 1))
        fill = (int(r * dim * 0.4), int(g * dim * 0.4), int(b * dim * 0.4))
        border = (int(r * dim), int(g * dim), int(b * dim))

        draw.rounded_rectangle([bx, cy, bx + block_w, cy + block_h],
                               radius=6, fill=fill, outline=border, width=2)
        tw = val_font.getlength(str(val))
        draw.text((bx + (block_w - tw) / 2, cy + (block_h - 20) / 2),
                  str(val), fill=(220, 220, 240), font=val_font)

        if i == 0:
            draw.text((bx + block_w + 14, cy + 4), "top",
                      fill=(140, 140, 160), font=label_font)
        cy += block_h + 6

    draw.text((bx - 8, cy + 4), "^", fill=(200, 120, 120), font=arrow_font)
    draw.text((bx + 18, cy + 4), "pop", fill=(200, 120, 120), font=label_font)


def _draw_queue_diagram(draw: ImageDraw.Draw, text: str,
                        accent: tuple, theme: dict,
                        x: int, y: int, w: int, h: int):
    """Horizontal queue of blocks with enqueue/dequeue arrows."""
    vals = _extract_stack_values(text)
    n = len(vals)
    block_size = min(55, (w - 100) // max(n, 1))
    total_w = block_size * n + (n - 1) * 4
    bx = x + (w - total_w) // 2
    cy = y + h // 3
    val_font = _info_mono(18)
    label_font = _info_font(14)

    draw.text((bx - 50, cy + block_size // 2 - 8), "<<",
              fill=(200, 120, 120), font=_info_font(20, bold=True))
    draw.text((bx - 50, cy + block_size + 6), "dequeue",
              fill=(200, 120, 120), font=label_font)

    for i, val in enumerate(vals):
        cx = bx + i * (block_size + 4)
        dim = 0.4 + 0.6 * (i / max(n - 1, 1))
        r, g, b = accent
        fill = (int(r * dim * 0.35), int(g * dim * 0.35), int(b * dim * 0.35))
        border = (int(r * dim), int(g * dim), int(b * dim))
        draw.rounded_rectangle([cx, cy, cx + block_size, cy + block_size],
                               radius=6, fill=fill, outline=border, width=2)
        tw = val_font.getlength(str(val))
        draw.text((cx + (block_size - tw) / 2, cy + (block_size - 18) / 2),
                  str(val), fill=(220, 220, 240), font=val_font)

    ex = bx + total_w + 8
    draw.text((ex, cy + block_size // 2 - 8), ">>",
              fill=accent, font=_info_font(20, bold=True))
    draw.text((ex, cy + block_size + 6), "enqueue",
              fill=accent, font=label_font)


def _draw_list_index(draw: ImageDraw.Draw, text: str,
                     accent: tuple, theme: dict,
                     x: int, y: int, w: int, h: int):
    """Row of indexed boxes showing list elements."""
    vals = _extract_list_values(text)
    n = len(vals)
    box_w = min(58, (w - 40) // max(n, 1))
    total = box_w * n + (n - 1) * 3
    bx = x + (w - total) // 2
    cy = y + h // 3
    val_font = _info_mono(18)
    idx_font = _info_font(14)

    for i, val in enumerate(vals):
        cx = bx + i * (box_w + 3)
        r, g, b = accent
        fill = (r // 6, g // 6, b // 6)
        draw.rounded_rectangle([cx, cy, cx + box_w, cy + box_w],
                               radius=4, fill=fill, outline=accent, width=1)
        tw = val_font.getlength(str(val))
        draw.text((cx + (box_w - tw) / 2, cy + (box_w - 18) / 2),
                  str(val), fill=(220, 220, 240), font=val_font)
        iw = idx_font.getlength(str(i))
        draw.text((cx + (box_w - iw) / 2, cy + box_w + 6),
                  str(i), fill=(120, 120, 140), font=idx_font)

    draw.text((bx, cy - 28), "index:", fill=(140, 140, 160), font=idx_font)


def _draw_flow_diagram(draw: ImageDraw.Draw, text: str,
                       accent: tuple, theme: dict,
                       x: int, y: int, w: int, h: int):
    """Vertical flowchart with boxes connected by arrows."""
    steps = _extract_flow_steps(text)
    box_w = w - 60
    box_h = min(38, (h - 20) // max(len(steps), 1) - 24)
    bx = x + (w - box_w) // 2
    step_font = _info_font(16, bold=True)
    arrow_font = _info_font(16)

    cy = y + 4
    for i, step in enumerate(steps):
        r, g, b = accent
        fill = (r // 6, g // 6, b // 6)
        draw.rounded_rectangle([bx, cy, bx + box_w, cy + box_h],
                               radius=8, fill=fill, outline=accent, width=1)
        label = step.strip().rstrip(":.")[:28]
        tw = step_font.getlength(label)
        draw.text((bx + (box_w - tw) / 2, cy + (box_h - 16) / 2),
                  label, fill=(210, 210, 230), font=step_font)
        cy += box_h

        if i < len(steps) - 1:
            mid_x = bx + box_w // 2
            draw.line([mid_x, cy, mid_x, cy + 16], fill=accent, width=2)
            draw.polygon([(mid_x - 5, cy + 12), (mid_x + 5, cy + 12),
                          (mid_x, cy + 20)], fill=accent)
            cy += 24


def _draw_compare_diagram(draw: ImageDraw.Draw, text: str,
                          accent: tuple, theme: dict,
                          x: int, y: int, w: int, h: int):
    """Two-column comparison with checkmark/X icons."""
    col_w = (w - 30) // 2
    good_x = x
    bad_x = x + col_w + 30
    header_font = _info_font(17, bold=True)
    item_font = _info_font(15)
    dim_accent = _dim_color(accent, 0.5)

    draw.text((good_x + 20, y), "Better", fill=accent, font=header_font)
    draw.rectangle([good_x, y + 24, good_x + col_w, y + 26], fill=accent)

    draw.text((bad_x + 20, y), "Worse", fill=(180, 100, 100), font=header_font)
    draw.rectangle([bad_x, y + 24, bad_x + col_w, y + 26],
                   fill=(180, 100, 100))

    good_items = _re_module.findall(
        r"(?:efficien|better|fast|clean|simple|optim|built-in|O\(n\)|O\(1\))"
        r"[^.\n]{0,30}", text, _re_module.I)
    bad_items = _re_module.findall(
        r"(?:inefficien|slow|bad|complex|O\(n.?2\)|O\(n²\)|overhead|manual)"
        r"[^.\n]{0,30}", text, _re_module.I)

    cy = y + 36
    for item in (good_items or ["Efficient", "Clean"])[:4]:
        label = item.strip()[:22]
        draw.text((good_x, cy), ">>", fill=accent, font=item_font)
        draw.text((good_x + 22, cy), label, fill=(180, 200, 180), font=item_font)
        cy += 26

    cy = y + 36
    for item in (bad_items or ["Inefficient", "Slow"])[:4]:
        label = item.strip()[:22]
        draw.text((bad_x, cy), "x", fill=(180, 100, 100), font=item_font)
        draw.text((bad_x + 16, cy), label, fill=(160, 140, 140), font=item_font)
        cy += 26


def _draw_api_diagram(draw: ImageDraw.Draw, text: str,
                      accent: tuple, theme: dict,
                      x: int, y: int, w: int, h: int):
    """Client-server request/response flow diagram."""
    box_w = 100
    box_h = 50
    label_font = _info_font(16, bold=True)
    arrow_font = _info_font(13)

    cx = x + 30
    sy = y + h // 2 - box_h // 2

    r, g, b = accent
    client_fill = (r // 6, g // 6, b // 6)
    draw.rounded_rectangle([cx, sy, cx + box_w, sy + box_h],
                           radius=8, fill=client_fill, outline=accent, width=2)
    cw = label_font.getlength("Client")
    draw.text((cx + (box_w - cw) / 2, sy + 14), "Client",
              fill=(220, 220, 240), font=label_font)

    sx = x + w - box_w - 30
    server_fill = (r // 8, g // 8, b // 8)
    draw.rounded_rectangle([sx, sy, sx + box_w, sy + box_h],
                           radius=8, fill=server_fill, outline=accent, width=2)
    sw = label_font.getlength("Server")
    draw.text((sx + (box_w - sw) / 2, sy + 14), "Server",
              fill=(220, 220, 240), font=label_font)

    arrow_y1 = sy + 12
    arrow_y2 = sy + box_h - 12
    ax1 = cx + box_w + 8
    ax2 = sx - 8

    draw.line([ax1, arrow_y1, ax2, arrow_y1], fill=accent, width=2)
    draw.polygon([(ax2 - 8, arrow_y1 - 5), (ax2 - 8, arrow_y1 + 5),
                  (ax2, arrow_y1)], fill=accent)
    rw = arrow_font.getlength("Request")
    draw.text(((ax1 + ax2 - rw) / 2, arrow_y1 - 18), "Request",
              fill=accent, font=arrow_font)

    draw.line([ax2, arrow_y2, ax1, arrow_y2],
              fill=(120, 200, 120), width=2)
    draw.polygon([(ax1 + 8, arrow_y2 - 5), (ax1 + 8, arrow_y2 + 5),
                  (ax1, arrow_y2)], fill=(120, 200, 120))
    rw2 = arrow_font.getlength("Response")
    draw.text(((ax1 + ax2 - rw2) / 2, arrow_y2 + 6), "Response",
              fill=(120, 200, 120), font=arrow_font)


def _draw_key_metric(draw: ImageDraw.Draw, text: str,
                     accent: tuple, theme: dict,
                     x: int, y: int, w: int, h: int):
    """Styled callout panel with the heading as a key insight."""
    heading = _extract_heading(text)
    quote_font = _info_font(28, bold=True)
    body_font_sm = _info_font(16)

    draw.text((x + 4, y), '"', fill=accent,
              font=_info_font(48, bold=True))

    qy = y + 40
    words = heading.split()
    line = ""
    max_w = w - 20
    for word in words:
        test = f"{line} {word}".strip()
        if quote_font.getlength(test) > max_w and line:
            draw.text((x + 10, qy), line, fill=(220, 220, 240),
                      font=quote_font)
            qy += 34
            line = word
        else:
            line = test
    if line:
        draw.text((x + 10, qy), line, fill=(220, 220, 240),
                  font=quote_font)
        qy += 40

    draw.rectangle([x + 10, qy, x + 60, qy + 3], fill=accent)


_INFOGRAPHIC_DRAWERS = {
    "COMPLEXITY": _draw_complexity_chart,
    "STACK": _draw_stack_diagram,
    "QUEUE": _draw_queue_diagram,
    "LIST_INDEX": _draw_list_index,
    "FLOW": _draw_flow_diagram,
    "COMPARE": _draw_compare_diagram,
    "API_NET": _draw_api_diagram,
    "KEY_METRIC": _draw_key_metric,
}


def _draw_infographic_panel(draw: ImageDraw.Draw, slide_text: str,
                            info_type: str, accent: tuple, theme: dict,
                            x: int, y: int, w: int, h: int):
    """Draw the infographic panel background, label, and content."""
    bg = tuple(min(255, c + 12) for c in theme["bot"])
    draw.rounded_rectangle([x, y, x + w, y + h], radius=12, fill=bg)
    draw.rectangle([x, y, x + w, y + 3], fill=accent)

    label = _INFO_LABELS.get(info_type, "INSIGHT")
    label_font = _info_font(13, bold=True)
    draw.text((x + INFOGRAPHIC_PAD, y + 12), label,
              fill=accent, font=label_font)

    content_y = y + 38
    content_h = h - 50
    drawer = _INFOGRAPHIC_DRAWERS.get(info_type)
    if drawer:
        drawer(draw, slide_text, accent, theme,
               x + INFOGRAPHIC_PAD, content_y,
               w - INFOGRAPHIC_PAD * 2, content_h)


def render_slide(text: str, slide_num: int = 0,
                 total_slides: int = 0,
                 video_idx: int = 0,
                 highlight_index: int = -1) -> Image.Image:
    """Render a presentation slide with progressive narration highlighting.

    highlight_index controls which non-code element is currently being narrated:
      -1  = no highlighting (all elements shown normally)
      0+  = element at this index gets a light background highlight;
             elements after it are dimmed; code blocks are never dimmed.
    """
    theme = _get_theme(video_idx)
    accent = _get_accent(slide_num)
    img = _gradient_bg_fast(top=theme["top"], bot=theme["bot"])
    draw = ImageDraw.Draw(img)

    draw.rectangle([0, 0, WIDTH, 4], fill=accent)

    _draw_decorations(draw, accent, slide_num)

    # Detect infographic and set split layout
    info_type = _detect_infographic_type(text)
    if info_type:
        margin_x = TEXT_X_WITH_INFO
        avail_w = TEXT_W_WITH_INFO
        info_panel_h = HEIGHT - SLIDE_MARGIN_TOP - 80
        _draw_infographic_panel(draw, text, info_type, accent, theme,
                                INFOGRAPHIC_X, SLIDE_MARGIN_TOP,
                                INFOGRAPHIC_W, info_panel_h)
    else:
        margin_x = SLIDE_MARGIN_X
        avail_w = WIDTH - SLIDE_MARGIN_X * 2

    elements = _parse_slide_content(text)

    usable_height = HEIGHT - SLIDE_MARGIN_TOP - 60
    est = _estimate_slide_height(elements)
    scale = min(1.0, usable_height / max(est, 1))
    scale = max(scale, 0.65)

    h1_size = int(52 * scale)
    h2_size = int(40 * scale)
    h3_size = int(32 * scale)
    body_size = int(28 * scale)
    code_size = int(22 * scale)
    line_height = int(38 * scale)
    spacing = int(SLIDE_LINE_SPACING * scale)

    h1_font = _font(UI_BOLD, h1_size)
    h2_font = _font(UI_BOLD, h2_size)
    h3_font = _font(UI_BOLD, h3_size)
    body_font = _font(UI_FONT, body_size)
    bold_font = _font(UI_BOLD, body_size)
    code_font = _font(MONO_FONT, code_size)

    SUB_INDENT = 48
    y = SLIDE_MARGIN_TOP
    in_code_block = False
    hl_elem_idx = 0  # tracks index among highlightable (non-code) elements

    for elem in elements:
        if y > HEIGHT - 50:
            break

        if elem["type"] == "code_fence":
            in_code_block = not in_code_block
            continue

        # Code blocks: always full brightness, never highlighted
        if in_code_block:
            code_h = int(30 * scale)
            draw.rounded_rectangle(
                [margin_x - 16, y - 4,
                 margin_x + avail_w + 16, y + code_h],
                radius=6, fill=(45, 45, 55)
            )
            draw.text((margin_x, y), elem["text"],
                      fill=(152, 195, 121), font=code_font)
            y += code_h + 6
            continue

        # Determine highlight state for this non-code element
        is_active = (highlight_index >= 0 and hl_elem_idx == highlight_index)
        is_future = (highlight_index >= 0 and hl_elem_idx > highlight_index)

        # Pre-compute how tall this element is (in pixels) so we can draw a
        # properly-sized highlight bar *behind* it for multi-line bullets.
        def _elem_height(e):
            """Rough height of a non-code element in pixels."""
            if e["type"] == "h1":
                return h1_size + int(20 * scale) + 3 + int(30 * scale)
            if e["type"] == "h2":
                return h2_size + int(16 * scale)
            if e["type"] == "h3":
                return h3_size + int(14 * scale)
            if e["type"] == "blockquote":
                lc_est = _wrap_line_count(draw, e["text"], bold_font, avail_w - 28)
                return line_height * max(lc_est, 1) + spacing + 12
            if e["type"] == "sub_bullet":
                lc_est = _wrap_line_count(draw, e["text"], body_font,
                                          avail_w - SUB_INDENT - 18)
                return line_height * max(lc_est, 1) + spacing
            lc_est = _wrap_line_count(draw, e["text"], body_font, avail_w - 24)
            return line_height * max(lc_est, 1) + spacing

        if is_active:
            eh = _elem_height(elem)
            draw.rounded_rectangle(
                [margin_x - 20, y - 6,
                 margin_x + avail_w + 20, y + eh],
                radius=6, fill=HIGHLIGHT_BG)

        if elem["type"] == "h1":
            fill = (255, 255, 255) if not is_future else _dim_color((255, 255, 255))
            draw.text((margin_x, y), elem["text"], fill=fill, font=h1_font)
            y += h1_size + int(20 * scale)
            bar_fill = accent if not is_future else _dim_color(accent)
            draw.rectangle([margin_x, y, margin_x + 120, y + 3],
                           fill=bar_fill)
            y += int(30 * scale)

        elif elem["type"] == "h2":
            fill = (220, 220, 240) if not is_future else _dim_color((220, 220, 240))
            draw.text((margin_x, y), elem["text"], fill=fill, font=h2_font)
            y += h2_size + int(16 * scale)

        elif elem["type"] == "h3":
            fill = (200, 200, 220) if not is_future else _dim_color((200, 200, 220))
            draw.text((margin_x, y), elem["text"], fill=fill, font=h3_font)
            y += h3_size + int(14 * scale)

        elif elem["type"] == "blockquote":
            bq_x = margin_x + 20
            bq_accent = accent if not is_future else _dim_color(accent)
            if not is_active:
                draw.rounded_rectangle(
                    [margin_x - 8, y - 6,
                     margin_x + avail_w + 8, y + line_height + 8],
                    radius=8, fill=(bq_accent[0] // 6, bq_accent[1] // 6, bq_accent[2] // 6)
                )
            draw.rectangle([margin_x - 8, y - 6, margin_x - 3, y + line_height + 8],
                           fill=bq_accent)
            lc = _draw_rich_text(draw, elem["text"], bq_x, y,
                                 bold_font, bold_font, code_font,
                                 bq_accent, avail_w - 28)
            y += line_height * max(lc, 1) + spacing + 12

        elif elem["type"] == "sub_bullet":
            sx = margin_x + SUB_INDENT
            dot_y = y + int(body_size * 0.35)
            dot_fill = (120, 160, 200) if not is_future else _dim_color((120, 160, 200))
            draw.rectangle([sx, dot_y, sx + 6, dot_y + 6], fill=dot_fill)
            text_fill = (180, 180, 200) if not is_future else _dim_color((180, 180, 200))
            lc = _draw_rich_text(draw, elem["text"], sx + 18, y,
                                 body_font, bold_font, code_font,
                                 text_fill, avail_w - SUB_INDENT - 18)
            y += line_height * max(lc, 1) + spacing

        elif elem["type"] == "bullet":
            dot_y = y + int(body_size * 0.35)
            dot_fill = accent if not is_future else _dim_color(accent)
            draw.ellipse([margin_x, dot_y,
                          margin_x + 10, dot_y + 10],
                         fill=dot_fill)
            text_fill = TEXT_DEFAULT if not is_future else _dim_color(TEXT_DEFAULT)
            lc = _draw_rich_text(draw, elem["text"], margin_x + 24, y,
                                 body_font, bold_font, code_font,
                                 text_fill, avail_w - 24)
            y += line_height * max(lc, 1) + spacing

        else:
            text_fill = TEXT_DEFAULT if not is_future else _dim_color(TEXT_DEFAULT)
            lc = _draw_rich_text(draw, elem["text"], margin_x, y,
                                 body_font, bold_font, code_font,
                                 text_fill, avail_w)
            y += line_height * max(lc, 1) + spacing

        hl_elem_idx += 1

    _draw_progress_bar(draw, slide_num, total_slides, accent)

    if total_slides > 0:
        counter = f"{slide_num}/{total_slides}"
        cf = _font(UI_LIGHT, 18)
        cw = cf.getlength(counter)
        draw.text((WIDTH - cw - 40, HEIGHT - 24), counter,
                  fill=(120, 120, 140), font=cf)

    return img


def _draw_wrapped(draw: ImageDraw.Draw, text: str, x: int, y: int,
                  font: ImageFont.FreeTypeFont, fill: tuple,
                  max_width: int):
    words = text.split()
    line = ""
    cy = y
    for w in words:
        test = f"{line} {w}".strip()
        if font.getlength(test) > max_width and line:
            draw.text((x, cy), line, fill=fill, font=font)
            cy += 38
            line = w
        else:
            line = test
    if line:
        draw.text((x, cy), line, fill=fill, font=font)


def _wrap_line_count(draw: ImageDraw.Draw, text: str,
                     font: ImageFont.FreeTypeFont, max_width: int) -> int:
    words = text.split()
    line = ""
    count = 1
    for w in words:
        test = f"{line} {w}".strip()
        if font.getlength(test) > max_width and line:
            count += 1
            line = w
        else:
            line = test
    return count


# ── Title card renderer ──────────────────────────────────────────────────────

def render_title_card(title: str, subtitle: str = "",
                      video_idx: int = 0) -> Image.Image:
    """Render a title card with themed gradient background."""
    theme = _get_theme(video_idx)
    accent = _get_accent(video_idx)
    top = tuple(max(0, c - 4) for c in theme["top"])
    bot = tuple(min(255, c + 10) for c in theme["bot"])
    img = _gradient_bg_fast(top=top, bot=bot)
    draw = ImageDraw.Draw(img)

    draw.rectangle([0, 0, WIDTH, 5], fill=accent)

    tf = _font(UI_BOLD, 56)
    tw = tf.getlength(title)
    tx = (WIDTH - tw) / 2
    ty = HEIGHT / 2 - 60
    draw.text((tx + 2, ty + 2), title, fill=(0, 0, 0), font=tf)
    draw.text((tx, ty), title, fill=(255, 255, 255), font=tf)

    uw = min(tw + 40, WIDTH - 200)
    ux = (WIDTH - uw) / 2
    draw.rectangle([ux, ty + 72, ux + uw, ty + 75], fill=accent)

    if subtitle:
        sf = _font(UI_FONT, 32)
        sw = sf.getlength(subtitle)
        draw.text(((WIDTH - sw) / 2, ty + 100), subtitle,
                  fill=(180, 180, 200), font=sf)

    return img


def render_transition_card(text: str, video_idx: int = 0) -> Image.Image:
    """Render a transition card with themed accent."""
    accent = _get_accent(video_idx)
    img = Image.new("RGB", (WIDTH, HEIGHT), BG_DARK)
    draw = ImageDraw.Draw(img)

    tf = _font(UI_FONT, 36)
    tw = tf.getlength(text)
    draw.text(((WIDTH - tw) / 2, HEIGHT / 2 - 20), text,
              fill=accent, font=tf)

    return img


# ── High-level video generation functions ────────────────────────────────────

def generate_code_video(code: str, output_path: str, title: str = "code.py",
                        chars_per_sec: float = None,
                        audio_path: Optional[str] = None,
                        expected_output: str = ""):
    """Generate a complete code typing animation video.

    If expected_output is provided, an output panel appears after typing completes.
    Returns the duration in seconds.
    """
    if chars_per_sec is None:
        chars_per_sec = 1.0 / cfg.TYPING_SPEED_SEC

    tokenized = _tokenize_code(code)
    tc = total_chars(code)
    output_hold = 3 if expected_output else 0
    duration = tc / chars_per_sec + 2 + output_hold

    writer = VideoWriter(output_path, audio_path=audio_path)

    blank = render_editor_frame(tokenized, 0, title=title, show_cursor=True)
    writer.write_frames(blank, FPS)

    frames_per_char = max(1, int(FPS / chars_per_sec))

    for char_idx in range(1, tc + 1):
        frame = render_editor_frame(tokenized, char_idx, title=title,
                                    show_cursor=True)
        writer.write_frames(frame, frames_per_char)

    # Hold final frame for 1s (no output yet)
    final_no_out = render_editor_frame(tokenized, tc, title=title, show_cursor=False)
    writer.write_frames(final_no_out, FPS)

    # Show output panel if available (hold for 3s)
    if expected_output:
        final_with_out = render_editor_frame(
            tokenized, tc, title=title, show_cursor=False,
            output_text=expected_output, show_output=True)
        writer.write_frames(final_with_out, FPS * output_hold)

    writer.close()
    return duration


def _compute_heuristic_frames(weights: list[int], hold_frames: int,
                              lead_in: int) -> tuple[int, list[int]]:
    """Fallback: distribute frames proportional to slide-element word counts."""
    usable = hold_frames - lead_in
    if usable < len(weights):
        usable = hold_frames
        lead_in = 0

    per_elem: list[int] = []
    assigned = 0
    tw = sum(weights)
    for i, w in enumerate(weights):
        if i < len(weights) - 1:
            fc = int(usable * w / tw)
        else:
            fc = usable - assigned
        per_elem.append(max(fc, 1))
        assigned += per_elem[-1]
    return lead_in, per_elem


def generate_slide_video(slides_text: list[str], output_path: str,
                         durations: list[int] = None,
                         fade_frames: int = 10,
                         audio_path: Optional[str] = None,
                         video_idx: int = 0,
                         highlight_timings: list = None):
    """Generate a presentation video with narration-synced highlighting.

    highlight_timings (optional): one entry per slide.  Each entry is either
        None  (use heuristic) or a list[int] of per-element frame counts
        computed from [ELEM:N] markers placed in the narration by GPT.

    When precise timing is available the highlight follows the narrator's
    actual speech; otherwise it falls back to word-proportional estimation.
    Code blocks are never highlighted or dimmed.
    """
    n = len(slides_text)
    if durations is None:
        durations = [8] * n
    if highlight_timings is None:
        highlight_timings = [None] * n

    writer = VideoWriter(output_path, audio_path=audio_path)
    total_duration = sum(durations)

    LEAD_IN_FRAMES = FPS  # ~1s lead-in for heuristic mode

    prev_img = None
    for i, (text, dur) in enumerate(zip(slides_text, durations)):
        weights = _highlightable_weights(text)
        hold_frames = dur * FPS

        # ── Single-element slides: no progressive highlight ──────────
        if len(weights) <= 1:
            slide_img = render_slide(text, slide_num=i + 1, total_slides=n,
                                     video_idx=video_idx, highlight_index=-1)
            if prev_img is not None and fade_frames > 0:
                for ff in range(fade_frames):
                    alpha = (ff + 1) / fade_frames
                    writer.write_frame(_fade(prev_img, slide_img, alpha))
                hold_frames -= fade_frames
            writer.write_frames(slide_img, max(hold_frames, 1))
            prev_img = slide_img
            continue

        # ── Determine per-element frame counts ───────────────────────
        slide_ht = highlight_timings[i] if i < len(highlight_timings) else None

        if slide_ht is not None and len(slide_ht) == len(weights):
            # Precise timing from [ELEM:N] markers
            per_elem_frames = slide_ht
            lead_frames = 0  # timing already includes narrator intro
        elif slide_ht is not None and len(slide_ht) != len(weights):
            # Mismatch between marker count and rendered elements — fallback
            lead_frames, per_elem_frames = _compute_heuristic_frames(
                weights, hold_frames, LEAD_IN_FRAMES)
        else:
            # No timing data — heuristic fallback
            lead_frames, per_elem_frames = _compute_heuristic_frames(
                weights, hold_frames, LEAD_IN_FRAMES)

        # ── Write frames ─────────────────────────────────────────────
        first_img = render_slide(text, slide_num=i + 1, total_slides=n,
                                 video_idx=video_idx, highlight_index=0)
        if prev_img is not None and fade_frames > 0:
            for ff in range(fade_frames):
                alpha = (ff + 1) / fade_frames
                writer.write_frame(_fade(prev_img, first_img, alpha))
            lead_frames = max(lead_frames - fade_frames, 0)

        if lead_frames > 0:
            writer.write_frames(first_img, lead_frames)

        for hl_idx in range(len(per_elem_frames)):
            slide_img = render_slide(text, slide_num=i + 1, total_slides=n,
                                     video_idx=video_idx,
                                     highlight_index=hl_idx)
            writer.write_frames(slide_img, per_elem_frames[hl_idx])

        prev_img = slide_img

    writer.close()
    return total_duration


def generate_title_video(title: str, subtitle: str, output_path: str,
                         duration: int = 4,
                         audio_path: Optional[str] = None,
                         video_idx: int = 0):
    """Generate a title card video with fade-in from black."""
    writer = VideoWriter(output_path, audio_path=audio_path)
    card = render_title_card(title, subtitle, video_idx=video_idx)
    black = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))

    fade_in = FPS // 2
    for f in range(fade_in):
        writer.write_frame(_fade(black, card, (f + 1) / fade_in))

    writer.write_frames(card, duration * FPS - fade_in * 2)

    for f in range(fade_in):
        writer.write_frame(_fade(card, black, (f + 1) / fade_in))

    writer.close()
    return duration


def generate_transition_video(text: str, output_path: str,
                              duration: int = 3,
                              video_idx: int = 0) -> int:
    """Generate a transition card video."""
    writer = VideoWriter(output_path)
    card = render_transition_card(text, video_idx=video_idx)
    black = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))

    fade = FPS // 3
    for f in range(fade):
        writer.write_frame(_fade(black, card, (f + 1) / fade))
    writer.write_frames(card, duration * FPS - fade * 2)
    for f in range(fade):
        writer.write_frame(_fade(card, black, (f + 1) / fade))

    writer.close()
    return duration
