"""
Programmatic video renderer using Pillow + ffmpeg pipe.

Renders pixel-perfect 1920x1080 frames for:
  - Code typing animations (VS Code-style editor with syntax highlighting)
  - Presentation slides (dark gradient with modern typography)
  - Title cards and transition cards
  - Fade transitions between frames/sections
  - GPT-designed infographics (pre-generated PNGs composited onto slides)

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
TEXT_DEFAULT = (212, 212, 212)   # default text (code editor)
TEXT_GUTTER = (100, 100, 100)   # line numbers
# Presentation slides (render_slide): full white for readability on dark gradient
SLIDE_TEXT = (255, 255, 255)
SLIDE_TEXT_MUTED = (230, 230, 235)  # slide footer / secondary (still readable)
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


# ── Infographic system (PNG composite: structured JSON → Pillow) ─────────────

INFOGRAPHIC_X = 1250
INFOGRAPHIC_W = 510
INFOGRAPHIC_PAD = 24
TEXT_X_WITH_INFO = 120
TEXT_W_WITH_INFO = 1080


def _diagram_panel_size() -> tuple[int, int]:
    w = int(getattr(cfg, "INFOGRAPHIC_PANEL_W", INFOGRAPHIC_W))
    h = int(getattr(cfg, "INFOGRAPHIC_PANEL_H", 860))
    return w, h


def render_structured_diagram(
    diagram: dict,
    accent: tuple,
    theme_top: tuple,
    theme_bot: tuple,
) -> Image.Image:
    """Render a structured diagram dict to a vertical panel image (for slide composite)."""
    w, h = _diagram_panel_size()
    img = Image.new("RGB", (w, h), theme_bot)
    draw = ImageDraw.Draw(img)
    for y in range(h):
        ratio = y / max(h - 1, 1)
        r = int(theme_top[0] + (theme_bot[0] - theme_top[0]) * ratio)
        g = int(theme_top[1] + (theme_bot[1] - theme_top[1]) * ratio)
        b = int(theme_top[2] + (theme_bot[2] - theme_top[2]) * ratio)
        draw.line([(0, y), (w, y)], fill=(r, g, b))

    title_font = _font(UI_BOLD, 22)
    body_font = _font(UI_FONT, 17)
    small_font = _font(UI_FONT, 14)
    mono_small = _font(MONO_FONT, 14)

    dtype = (diagram or {}).get("type", "").lower()
    title = str((diagram or {}).get("title", "Diagram"))[:80]
    tw = title_font.getlength(title)
    draw.text(((w - tw) / 2, 16), title, fill=accent, font=title_font)
    draw.rectangle([24, 48, w - 24, 52], fill=accent)

    def _box(x0, y0, x1, y1, fill, outline, text_lines: list[str], tfont=body_font):
        draw.rounded_rectangle([x0, y0, x1, y1], radius=10, fill=fill, outline=outline, width=2)
        ty = y0 + 12
        for ln in text_lines:
            if not ln:
                continue
            lf = tfont
            line = ln[:60]
            lw = lf.getlength(line)
            draw.text((x0 + (x1 - x0 - lw) / 2, ty), line, fill=(230, 230, 240), font=lf)
            ty += 22

    if dtype == "flowchart":
        steps = diagram.get("steps") or []
        if not isinstance(steps, list):
            steps = []
        n = min(len(steps), 6)
        y = 64
        box_h = max(52, (h - 120) // max(n, 1) - 18)
        for i in range(n):
            st = steps[i] if isinstance(steps[i], dict) else {"label": str(steps[i])}
            label = str(st.get("label", f"Step {i+1}"))[:48]
            sub = str(st.get("subtitle", ""))[:40]
            lines = [label] + ([sub] if sub else [])
            y1 = y + box_h
            _box(28, y, w - 28, y1, (42, 46, 62), accent, lines)
            if i < n - 1:
                cx = w // 2
                draw.polygon(
                    [cx - 8, y1 + 4, cx + 8, y1 + 4, cx, y1 + 18],
                    fill=accent,
                )
            y = y1 + 22

    elif dtype == "comparison":
        lt = str(diagram.get("left_title", "A"))[:24]
        rt = str(diagram.get("right_title", "B"))[:24]
        left_items = diagram.get("left_items") or diagram.get("left_bullets") or []
        right_items = diagram.get("right_items") or diagram.get("right_bullets") or []
        if not isinstance(left_items, list):
            left_items = []
        if not isinstance(right_items, list):
            right_items = []
        mid = w // 2
        draw.line([(mid, 64), (mid, h - 28)], fill=(80, 80, 100), width=2)
        draw.text((40, 64), lt, fill=(152, 195, 121), font=body_font)
        draw.text((mid + 20, 64), rt, fill=(255, 107, 107), font=body_font)
        ly, ry = 100, 100
        for li in left_items[:6]:
            t = f"• {str(li)[:42]}"
            draw.text((36, ly), t, fill=(210, 210, 220), font=small_font)
            ly += 26
        for ri in right_items[:6]:
            t = f"• {str(ri)[:42]}"
            draw.text((mid + 24, ry), t, fill=(210, 210, 220), font=small_font)
            ry += 26

    elif dtype == "memory_model":
        nodes = diagram.get("nodes") or []
        links = diagram.get("links") or []
        if not isinstance(nodes, list):
            nodes = []
        if not isinstance(links, list):
            links = []
        n = min(len(nodes), 5)
        positions = []
        col_w = (w - 80) // max(n, 1)
        y0 = 70
        for i in range(n):
            nd = nodes[i] if isinstance(nodes[i], dict) else {"label": str(nodes[i])}
            lab = str(nd.get("label", f"N{i}"))[:10]
            sub = str(nd.get("sub", ""))[:16]
            x0 = 40 + i * col_w
            x1 = x0 + col_w - 16
            y1 = y0 + 72
            _box(x0, y0, x1, y1, (50, 55, 75), accent, [lab, sub], tfont=mono_small)
            positions.append(((x0 + x1) / 2, y1))
        for lk in links[:8]:
            if not isinstance(lk, dict):
                continue
            try:
                fi = int(lk.get("from", 0))
                ti = int(lk.get("to", 0))
            except (TypeError, ValueError):
                continue
            if 0 <= fi < len(positions) and 0 <= ti < len(positions):
                x0, y0p = positions[fi]
                x1, y1p = positions[ti]
                draw.line([(x0, y0p + 6), (x1, y1p + 6)], fill=accent, width=2)
                lbl = str(lk.get("label", ""))[:12]
                if lbl:
                    draw.text(((x0 + x1) / 2 - 20, (y0p + y1p) / 2), lbl, fill=(200, 200, 220), font=small_font)

    elif dtype == "performance":
        bars = diagram.get("bars") or []
        if not isinstance(bars, list):
            bars = []
        note = str(diagram.get("note", ""))[:120]
        m = min(len(bars), 5)
        base_y = h - 80
        max_bar_h = h - 160
        gap = (w - 80) // max(m, 1)
        for i in range(m):
            b = bars[i] if isinstance(bars[i], dict) else {"label": str(bars[i])}
            lab = str(b.get("label", f"B{i}"))[:12]
            try:
                pct = float(b.get("height_pct", 50))
            except (TypeError, ValueError):
                pct = 50.0
            pct = max(5.0, min(100.0, pct))
            bh = int(max_bar_h * pct / 100.0)
            x0 = 40 + i * gap + 8
            x1 = x0 + gap - 24
            draw.rectangle([x0, base_y - bh, x1, base_y], fill=accent, outline=(20, 20, 30), width=1)
            lw = small_font.getlength(lab)
            draw.text((x0 + (x1 - x0 - lw) / 2, base_y + 6), lab, fill=(200, 200, 220), font=small_font)
            cap = str(b.get("caption", ""))[:16]
            if cap:
                cw = mono_small.getlength(cap)
                draw.text((x0 + (x1 - x0 - cw) / 2, base_y - bh - 22), cap, fill=(180, 220, 180), font=mono_small)
        if note:
            _draw_wrapped(draw, note, 24, h - 36, small_font, (160, 160, 180), w - 48)

    else:
        msg = "Diagram type not recognized; using summary panel."
        _draw_wrapped(draw, msg, 32, 80, body_font, (200, 200, 220), w - 64)
        summary = str(diagram.get("summary", ""))[:400]
        if summary:
            _draw_wrapped(draw, summary, 32, 120, small_font, (180, 180, 200), w - 64)

    return img


def render_structured_diagram_to_png(
    diagram: dict, png_path: str, video_idx: int, slide_num: int,
) -> bool:
    """Render structured diagram JSON to PNG for slide compositing."""
    try:
        theme = _get_theme(video_idx)
        accent = _get_accent(slide_num)
        img = render_structured_diagram(
            diagram, accent, theme["top"], theme["bot"],
        )
        img.save(png_path, format="PNG")
        return True
    except Exception:
        return False


def render_recap_card(topic: str, bullets: list[str], video_idx: int) -> Image.Image:
    """Full-frame recap card with topic and takeaway bullets."""
    theme = _get_theme(video_idx)
    accent = _get_accent(video_idx)
    img = _gradient_bg_fast(top=theme["top"], bot=theme["bot"])
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, WIDTH, 6], fill=accent)

    title_f = _font(UI_BOLD, 52)
    head = "Quick recap"
    hw = title_f.getlength(head)
    draw.text(((WIDTH - hw) / 2, 100), head, fill=accent, font=title_f)

    sub_f = _font(UI_FONT, 28)
    topic_clean = (topic or "")[:90]
    tw = sub_f.getlength(topic_clean)
    draw.text(((WIDTH - tw) / 2, 175), topic_clean, fill=(220, 220, 235), font=sub_f)

    body_f = _font(UI_FONT, 32)
    y = 280
    for i, b in enumerate((bullets or [])[:5]):
        line = f"{i+1}. {(b or '')[:100]}"
        _draw_wrapped(draw, line, 200, y, body_f, (230, 230, 240), WIDTH - 400)
        y += 90

    return img


def generate_recap_video(
    output_path: str, topic: str, bullets: list[str],
    video_idx: int, duration_sec: int,
) -> int:
    """Silent recap segment with fade in/out."""
    card = render_recap_card(topic, bullets, video_idx)
    writer = VideoWriter(output_path)
    black = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))
    fade = FPS // 2
    for f in range(fade):
        writer.write_frame(_fade(black, card, (f + 1) / fade))
    hold = max(1, duration_sec) * FPS - 2 * fade
    writer.write_frames(card, hold)
    for f in range(fade):
        writer.write_frame(_fade(card, black, (f + 1) / fade))
    writer.close()
    return duration_sec


def generate_outro_with_narration(
    output_path: str,
    headline: str,
    sublines: list[str],
    video_idx: int,
    duration_sec: int,
    audio_path: Optional[str] = None,
) -> int:
    """Outro card with optional narration muxed via VideoWriter."""
    theme = _get_theme(video_idx)
    accent = _get_accent(video_idx + 3)
    img = _gradient_bg_fast(top=theme["top"], bot=theme["bot"])
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, WIDTH, 6], fill=accent)
    draw.rectangle([0, HEIGHT - 6, WIDTH, HEIGHT], fill=accent)

    hf = _font(UI_BOLD, 48)
    hw = hf.getlength(headline[:80])
    draw.text(((WIDTH - hw) / 2, HEIGHT // 2 - 120), headline[:80], fill=(255, 255, 255), font=hf)

    sf = _font(UI_FONT, 28)
    y = HEIGHT // 2 - 20
    for line in (sublines or [])[:4]:
        t = line[:100]
        sw = sf.getlength(t)
        draw.text(((WIDTH - sw) / 2, y), t, fill=accent, font=sf)
        y += 44

    writer = VideoWriter(output_path, audio_path=audio_path)
    black = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))
    fade = FPS // 2
    for f in range(fade):
        writer.write_frame(_fade(black, img, (f + 1) / fade))
    hold = max(1, duration_sec) * FPS - 2 * fade
    writer.write_frames(img, max(hold, FPS))
    for f in range(fade):
        writer.write_frame(_fade(img, black, (f + 1) / fade))
    writer.close()
    return duration_sec


def _load_infographic_png(video_idx: int, slide_num: int) -> Optional[Image.Image]:
    """Load pre-generated infographic PNG if it exists.

    Returns a Pillow Image or None if the file is missing or invalid.
    """
    if not getattr(cfg, "SHOW_SLIDE_INFOGRAPHIC", True):
        return None
    png_path = os.path.join(
        str(cfg.CONTENT_DIR),
        f"infographic_{video_idx}_page{slide_num}.png",
    )
    if not os.path.exists(png_path):
        return None
    try:
        return Image.open(png_path).convert("RGBA")
    except Exception:
        return None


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

    # Load pre-generated infographic PNG and set split layout
    info_img = _load_infographic_png(video_idx, slide_num)
    if info_img is not None:
        margin_x = TEXT_X_WITH_INFO
        avail_w = TEXT_W_WITH_INFO
        panel_h = HEIGHT - SLIDE_MARGIN_TOP - 80
        info_resized = info_img.resize(
            (INFOGRAPHIC_W, panel_h), Image.LANCZOS,
        )
        img.paste(info_resized, (INFOGRAPHIC_X, SLIDE_MARGIN_TOP),
                  info_resized if info_resized.mode == "RGBA" else None)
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
            fill = SLIDE_TEXT if not is_future else _dim_color(SLIDE_TEXT)
            draw.text((margin_x, y), elem["text"], fill=fill, font=h2_font)
            y += h2_size + int(16 * scale)

        elif elem["type"] == "h3":
            fill = SLIDE_TEXT if not is_future else _dim_color(SLIDE_TEXT)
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
            bq_text = SLIDE_TEXT if not is_future else _dim_color(SLIDE_TEXT)
            lc = _draw_rich_text(draw, elem["text"], bq_x, y,
                                 bold_font, bold_font, code_font,
                                 bq_text, avail_w - 28)
            y += line_height * max(lc, 1) + spacing + 12

        elif elem["type"] == "sub_bullet":
            sx = margin_x + SUB_INDENT
            dot_y = y + int(body_size * 0.35)
            dot_fill = accent if not is_future else _dim_color(accent)
            draw.rectangle([sx, dot_y, sx + 6, dot_y + 6], fill=dot_fill)
            text_fill = SLIDE_TEXT if not is_future else _dim_color(SLIDE_TEXT)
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
            text_fill = SLIDE_TEXT if not is_future else _dim_color(SLIDE_TEXT)
            lc = _draw_rich_text(draw, elem["text"], margin_x + 24, y,
                                 body_font, bold_font, code_font,
                                 text_fill, avail_w - 24)
            y += line_height * max(lc, 1) + spacing

        else:
            text_fill = SLIDE_TEXT if not is_future else _dim_color(SLIDE_TEXT)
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
                  fill=SLIDE_TEXT_MUTED, font=cf)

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

def _wrap_text_center(draw, text, font, max_width):
    """Split text into centered lines that fit within max_width."""
    words = text.split()
    lines, line = [], ""
    for w in words:
        test = f"{line} {w}".strip()
        if font.getlength(test) > max_width and line:
            lines.append(line)
            line = w
        else:
            line = test
    if line:
        lines.append(line)
    return lines


def render_title_card(title: str, subtitle: str = "",
                      video_idx: int = 0) -> Image.Image:
    """Render a visually rich title card with series branding and topic name."""
    theme = _get_theme(video_idx)
    accent = _get_accent(video_idx)
    dim_accent = tuple(c // 3 for c in accent)
    img = _gradient_bg_fast(top=theme["top"], bot=theme["bot"])
    draw = ImageDraw.Draw(img)

    draw.rectangle([0, 0, WIDTH, 6], fill=accent)
    draw.rectangle([0, HEIGHT - 6, WIDTH, HEIGHT], fill=accent)

    draw.rectangle([60, 80, 64, HEIGHT - 80], fill=dim_accent)
    draw.rectangle([WIDTH - 64, 80, WIDTH - 60, HEIGHT - 80], fill=dim_accent)

    sq = 36
    for x, y in [(60, 80), (WIDTH - 60 - sq, 80),
                 (60, HEIGHT - 80 - sq), (WIDTH - 60 - sq, HEIGHT - 80 - sq)]:
        draw.rectangle([x, y, x + sq, y + sq], outline=dim_accent, width=2)

    cx = WIDTH // 2

    series_font = _font(UI_LIGHT, 28)
    series_text = "PYTHON CONCEPTS"
    sw = series_font.getlength(series_text)
    series_y = 260
    draw.text((cx - sw / 2, series_y), series_text,
              fill=accent, font=series_font)

    sep_w = 80
    sep_y = series_y + 46
    draw.rectangle([cx - sep_w, sep_y, cx + sep_w, sep_y + 2], fill=accent)

    topic = title.split("(")[0].strip() if "(" in title else title
    topic = topic.strip()[:80]

    topic_font = _font(UI_BOLD, 64)
    max_w = WIDTH - 320
    lines = _wrap_text_center(draw, topic, topic_font, max_w)
    if len(lines) > 3:
        topic_font = _font(UI_BOLD, 52)
        lines = _wrap_text_center(draw, topic, topic_font, max_w)

    line_h = 80
    topic_y = sep_y + 30
    for line in lines:
        lw = topic_font.getlength(line)
        draw.text((cx - lw / 2 + 3, topic_y + 3), line,
                  fill=(0, 0, 0), font=topic_font)
        draw.text((cx - lw / 2, topic_y), line,
                  fill=(255, 255, 255), font=topic_font)
        topic_y += line_h

    sep2_y = topic_y + 10
    draw.rectangle([cx - sep_w, sep2_y, cx + sep_w, sep2_y + 2], fill=accent)

    tag_font = _font(UI_FONT, 26)
    tag = "Let\u2019s break it down  \u25B6"
    tw_tag = tag_font.getlength(tag)
    draw.text((cx - tw_tag / 2, HEIGHT - 120), tag,
              fill=accent, font=tag_font)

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
                         highlight_timings: list = None,
                         intro_frame: Optional[Image.Image] = None,
                         intro_seconds: int = 3):
    """Generate a presentation video with narration-synced highlighting.

    intro_frame (optional): a Pillow Image shown for intro_seconds at the
        start of the video.  Those seconds are borrowed from slide 1's
        duration so the total video length stays unchanged and audio stays
        perfectly in sync with the narration.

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

    # ── Intro title card (borrows time from slide 1) ──────────────────
    prev_img = None
    if intro_frame is not None and intro_seconds > 0 and durations[0] > intro_seconds + 2:
        intro_frames = intro_seconds * FPS
        black = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))
        fade_in = FPS // 2
        for f in range(fade_in):
            writer.write_frame(_fade(black, intro_frame, (f + 1) / fade_in))
        writer.write_frames(intro_frame, intro_frames - fade_in)
        prev_img = intro_frame
        durations = list(durations)
        durations[0] -= intro_seconds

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
