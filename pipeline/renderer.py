"""
Programmatic video renderer using Pillow + ffmpeg pipe.

Renders pixel-perfect 1920x1080 frames for:
  - Code typing animations (VS Code-style editor with syntax highlighting)
  - Presentation slides (dark gradient with modern typography)
  - Title cards and transition cards
  - Fade transitions between frames/sections

No Chrome, Selenium, or screen recording needed.
"""

import math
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
ACCENT = (97, 218, 251)         # cyan accent
CURSOR_COLOR = (220, 220, 220)  # blinking cursor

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
                        show_cursor: bool = True) -> Image.Image:
    """Render a single frame of the code editor with `visible_chars` characters typed."""
    img = Image.new("RGB", (WIDTH, HEIGHT), BG_DARK)
    draw = ImageDraw.Draw(img)

    # Title bar
    draw.rectangle([0, 0, WIDTH, TITLEBAR_H], fill=BG_TITLEBAR)
    tf = _font(UI_FONT, 14)
    draw.ellipse([14, 12, 26, 24], fill=(255, 95, 87))   # close
    draw.ellipse([34, 12, 46, 24], fill=(255, 189, 46))   # minimize
    draw.ellipse([54, 12, 66, 24], fill=(39, 201, 63))    # maximize
    draw.text((90, 10), title, fill=TEXT_DEFAULT, font=tf)

    # Gutter background
    draw.rectangle([0, TITLEBAR_H, GUTTER_W, HEIGHT], fill=BG_PANEL)

    mono = _font(MONO_FONT, CODE_FONT_SIZE)
    mono_bold = _font(MONO_BOLD, CODE_FONT_SIZE)
    gutter_font = _font(MONO_FONT, CODE_FONT_SIZE - 4)

    chars_left = visible_chars
    cursor_x, cursor_y = None, None
    first_visible = 0

    total_typed_lines = 0
    temp_chars = visible_chars
    for line_tokens in tokenized_lines:
        line_len = sum(len(t[1]) for t in line_tokens)
        if temp_chars <= 0:
            break
        total_typed_lines += 1
        temp_chars -= line_len + 1  # +1 for newline

    if total_typed_lines > MAX_VISIBLE_LINES:
        first_visible = total_typed_lines - MAX_VISIBLE_LINES

    for line_idx, line_tokens in enumerate(tokenized_lines):
        line_len = sum(len(t[1]) for t in line_tokens)

        if chars_left <= 0:
            break

        display_idx = line_idx - first_visible
        y = TITLEBAR_H + CODE_PAD_TOP + display_idx * LINE_HEIGHT

        if display_idx >= 0:
            ln_text = str(line_idx + 1)
            ln_w = gutter_font.getlength(ln_text)
            draw.text((GUTTER_W - ln_w - 12, y + 2), ln_text,
                      fill=TEXT_GUTTER, font=gutter_font)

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
            chars_left -= 1  # consume the newline
            if chars_left == 0:
                if display_idx >= 0:
                    cursor_x = GUTTER_W + CODE_PAD_LEFT
                    cursor_y = y + LINE_HEIGHT

    if show_cursor and cursor_x is not None and cursor_y is not None:
        if 0 <= cursor_y < HEIGHT - 4:
            draw.rectangle([cursor_x, cursor_y, cursor_x + 2, cursor_y + LINE_HEIGHT - 4],
                           fill=CURSOR_COLOR)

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
    """Parse Marp-style text into a list of content elements."""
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
        elif stripped.startswith("- ") or stripped.startswith("* "):
            elements.append({"type": "bullet", "text": stripped[2:]})
        elif stripped.startswith("```"):
            elements.append({"type": "code_fence", "text": stripped})
        else:
            elements.append({"type": "body", "text": stripped})
    return elements


def render_slide(text: str, slide_num: int = 0,
                 total_slides: int = 0) -> Image.Image:
    """Render a presentation slide with modern dark theme."""
    img = _gradient_bg_fast()
    draw = ImageDraw.Draw(img)

    # Accent line at top
    draw.rectangle([0, 0, WIDTH, 4], fill=ACCENT)

    h1_font = _font(UI_BOLD, 52)
    h2_font = _font(UI_BOLD, 40)
    h3_font = _font(UI_BOLD, 32)
    body_font = _font(UI_FONT, 28)
    code_font = _font(MONO_FONT, 22)

    elements = _parse_slide_content(text)
    y = SLIDE_MARGIN_TOP
    in_code_block = False

    for elem in elements:
        if elem["type"] == "code_fence":
            in_code_block = not in_code_block
            continue

        if in_code_block:
            draw.rounded_rectangle(
                [SLIDE_MARGIN_X - 16, y - 4,
                 WIDTH - SLIDE_MARGIN_X + 16, y + 30],
                radius=6, fill=(45, 45, 55)
            )
            draw.text((SLIDE_MARGIN_X, y), elem["text"],
                      fill=(152, 195, 121), font=code_font)
            y += 36
            continue

        if elem["type"] == "h1":
            draw.text((SLIDE_MARGIN_X, y), elem["text"],
                      fill=(255, 255, 255), font=h1_font)
            y += 72
            draw.rectangle([SLIDE_MARGIN_X, y, SLIDE_MARGIN_X + 120, y + 3],
                           fill=ACCENT)
            y += 30
        elif elem["type"] == "h2":
            draw.text((SLIDE_MARGIN_X, y), elem["text"],
                      fill=(220, 220, 240), font=h2_font)
            y += 56
        elif elem["type"] == "h3":
            draw.text((SLIDE_MARGIN_X, y), elem["text"],
                      fill=(200, 200, 220), font=h3_font)
            y += 46
        elif elem["type"] == "bullet":
            draw.ellipse([SLIDE_MARGIN_X, y + 10, SLIDE_MARGIN_X + 10, y + 20],
                         fill=ACCENT)
            _draw_wrapped(draw, elem["text"], SLIDE_MARGIN_X + 24, y,
                          body_font, TEXT_DEFAULT, WIDTH - SLIDE_MARGIN_X * 2 - 24)
            line_count = _wrap_line_count(draw, elem["text"], body_font,
                                         WIDTH - SLIDE_MARGIN_X * 2 - 24)
            y += 38 * max(line_count, 1) + SLIDE_LINE_SPACING
        else:
            _draw_wrapped(draw, elem["text"], SLIDE_MARGIN_X, y,
                          body_font, TEXT_DEFAULT, WIDTH - SLIDE_MARGIN_X * 2)
            line_count = _wrap_line_count(draw, elem["text"], body_font,
                                         WIDTH - SLIDE_MARGIN_X * 2)
            y += 38 * max(line_count, 1) + SLIDE_LINE_SPACING

    # Slide counter
    if total_slides > 0:
        counter = f"{slide_num}/{total_slides}"
        cf = _font(UI_LIGHT, 18)
        cw = cf.getlength(counter)
        draw.text((WIDTH - cw - 40, HEIGHT - 40), counter,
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

def render_title_card(title: str, subtitle: str = "") -> Image.Image:
    """Render a title card with gradient background."""
    img = _gradient_bg_fast(top=(20, 20, 40), bot=(40, 30, 60))
    draw = ImageDraw.Draw(img)

    draw.rectangle([0, 0, WIDTH, 4], fill=ACCENT)

    tf = _font(UI_BOLD, 56)
    tw = tf.getlength(title)
    tx = (WIDTH - tw) / 2
    ty = HEIGHT / 2 - 60
    draw.text((tx, ty), title, fill=(255, 255, 255), font=tf)

    # Accent underline
    uw = min(tw + 40, WIDTH - 200)
    ux = (WIDTH - uw) / 2
    draw.rectangle([ux, ty + 72, ux + uw, ty + 75], fill=ACCENT)

    if subtitle:
        sf = _font(UI_FONT, 32)
        sw = sf.getlength(subtitle)
        draw.text(((WIDTH - sw) / 2, ty + 100), subtitle,
                  fill=(180, 180, 200), font=sf)

    return img


def render_transition_card(text: str) -> Image.Image:
    """Render a transition card (e.g. 'Now let's look at the code...')."""
    img = Image.new("RGB", (WIDTH, HEIGHT), BG_DARK)
    draw = ImageDraw.Draw(img)

    tf = _font(UI_FONT, 36)
    tw = tf.getlength(text)
    draw.text(((WIDTH - tw) / 2, HEIGHT / 2 - 20), text,
              fill=ACCENT, font=tf)

    return img


# ── High-level video generation functions ────────────────────────────────────

def generate_code_video(code: str, output_path: str, title: str = "code.py",
                        chars_per_sec: float = None,
                        audio_path: Optional[str] = None):
    """Generate a complete code typing animation video.

    Returns the duration in seconds.
    """
    if chars_per_sec is None:
        chars_per_sec = 1.0 / cfg.TYPING_SPEED_SEC

    tokenized = _tokenize_code(code)
    tc = total_chars(code)
    duration = tc / chars_per_sec + 2  # 2s buffer at end

    writer = VideoWriter(output_path, audio_path=audio_path)

    # 1s of blank editor at start
    blank = render_editor_frame(tokenized, 0, title=title, show_cursor=True)
    writer.write_frames(blank, FPS)

    # Typing animation
    frames_per_char = max(1, int(FPS / chars_per_sec))
    cursor_blink_period = FPS // 2

    for char_idx in range(1, tc + 1):
        frame_in_char = 0
        show_cursor = True
        frame = render_editor_frame(tokenized, char_idx, title=title,
                                    show_cursor=show_cursor)
        writer.write_frames(frame, frames_per_char)

    # Hold final frame for 1s
    final = render_editor_frame(tokenized, tc, title=title, show_cursor=False)
    writer.write_frames(final, FPS)

    writer.close()
    return duration


def generate_slide_video(slides_text: list[str], output_path: str,
                         durations: list[int] = None,
                         fade_frames: int = 10,
                         audio_path: Optional[str] = None):
    """Generate a presentation video from slide texts.

    Returns the total duration in seconds.
    """
    n = len(slides_text)
    if durations is None:
        durations = [8] * n

    writer = VideoWriter(output_path, audio_path=audio_path)
    total_duration = sum(durations)

    prev_img = None
    for i, (text, dur) in enumerate(zip(slides_text, durations)):
        slide_img = render_slide(text, slide_num=i + 1, total_slides=n)
        hold_frames = dur * FPS

        if prev_img is not None and fade_frames > 0:
            for f in range(fade_frames):
                alpha = (f + 1) / fade_frames
                blended = _fade(prev_img, slide_img, alpha)
                writer.write_frame(blended)
            hold_frames -= fade_frames

        writer.write_frames(slide_img, max(hold_frames, 1))
        prev_img = slide_img

    writer.close()
    return total_duration


def generate_title_video(title: str, subtitle: str, output_path: str,
                         duration: int = 4,
                         audio_path: Optional[str] = None):
    """Generate a title card video with fade-in from black."""
    writer = VideoWriter(output_path, audio_path=audio_path)
    card = render_title_card(title, subtitle)
    black = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))

    # Fade in from black (0.5s)
    fade_in = FPS // 2
    for f in range(fade_in):
        writer.write_frame(_fade(black, card, (f + 1) / fade_in))

    # Hold
    writer.write_frames(card, duration * FPS - fade_in * 2)

    # Fade out to black (0.5s)
    for f in range(fade_in):
        writer.write_frame(_fade(card, black, (f + 1) / fade_in))

    writer.close()
    return duration


def generate_transition_video(text: str, output_path: str,
                              duration: int = 3) -> int:
    """Generate a transition card video."""
    writer = VideoWriter(output_path)
    card = render_transition_card(text)
    black = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))

    fade = FPS // 3  # ~0.33s fade
    for f in range(fade):
        writer.write_frame(_fade(black, card, (f + 1) / fade))
    writer.write_frames(card, duration * FPS - fade * 2)
    for f in range(fade):
        writer.write_frame(_fade(card, black, (f + 1) / fade))

    writer.close()
    return duration
