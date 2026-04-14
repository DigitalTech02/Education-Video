"""
Step 2 - Record HTML typing animations as MP4 videos.

Opens each code_animation_{idx}.html in Chrome, records the desktop via
ffmpeg gdigrab running in the background, then stops recording after the
animation completes.

Requirements:
  - Google Chrome installed
  - ChromeDriver matching your Chrome version (path in .env CHROMEDRIVER_PATH)
  - ffmpeg installed (path in .env FFMPEG_PATH)
"""

import os
import time
import signal
import subprocess
import ctypes

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.by import By

import config as cfg
from pipeline.utils import typing_duration_from_file


def _get_screen_size() -> tuple[int, int]:
    """Get the actual screen resolution (DPI-aware)."""
    user32 = ctypes.windll.user32
    user32.SetProcessDPIAware()
    return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)


def _capture_animation(html_path: str, video_path: str, duration: float):
    """Open Chrome, start ffmpeg recording in background, wait for animation, stop."""
    screen_w, screen_h = _get_screen_size()
    crop_top = int(screen_h * cfg.CROP_TOP_PERCENT)
    crop_bottom = int(screen_h * cfg.CROP_BOTTOM_PERCENT)
    crop_h = screen_h - crop_top - crop_bottom

    total_sec = int(duration) + 4

    # Start Chrome first
    options = Options()
    options.add_argument("--start-maximized")
    options.add_argument("--disable-infobars")
    options.add_argument("--disable-extensions")
    service = Service(cfg.CHROMEDRIVER_PATH)
    driver = webdriver.Chrome(service=service, options=options)

    try:
        file_url = "file:///" + os.path.abspath(html_path).replace("\\", "/")
        driver.get(file_url)
        WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.TAG_NAME, "body"))
        )

        # Small pause to let Chrome finish rendering
        time.sleep(1)

        # Start ffmpeg recording in background
        ffmpeg_cmd = [
            cfg.FFMPEG_PATH, "-y",
            "-f", "gdigrab",
            "-framerate", str(cfg.RECORDING_FPS),
            "-i", "desktop",
            "-t", str(total_sec),
            "-vcodec", "libx264",
            "-preset", "ultrafast",
            "-crf", "23",
            "-pix_fmt", "yuv420p",
            "-vf", f"crop={screen_w}:{crop_h}:0:{crop_top}",
            video_path,
        ]
        print(f"  [ffmpeg] recording {total_sec}s -> {os.path.basename(video_path)}")
        ffmpeg_proc = subprocess.Popen(
            ffmpeg_cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
        )

        # Wait for the animation to finish (ffmpeg records in parallel)
        time.sleep(duration + 2)

        # Gracefully stop ffmpeg by sending Ctrl+Break on Windows
        try:
            ffmpeg_proc.send_signal(signal.CTRL_BREAK_EVENT)
        except Exception:
            ffmpeg_proc.terminate()

        _, stderr = ffmpeg_proc.communicate(timeout=10)

        if ffmpeg_proc.returncode not in (0, -1, 255, 1):
            err_text = stderr.decode("utf-8", errors="replace")
            if "Conversion failed" in err_text:
                print(f"  [ffmpeg] ERROR (exit code {ffmpeg_proc.returncode}):")
                print(err_text[-500:])
            else:
                print(f"  [ffmpeg] done (exit code {ffmpeg_proc.returncode})")
        else:
            print(f"  [ffmpeg] recording saved.")

    finally:
        driver.quit()


def run(start: int = None, end: int = None):
    start = start or cfg.START_INDEX
    end = end or cfg.END_INDEX
    content_dir = str(cfg.CONTENT_DIR)
    out_dir = str(cfg.HTML_VIDEO_DIR)
    os.makedirs(out_dir, exist_ok=True)

    for idx in range(start, end + 1):
        html_file = os.path.join(content_dir, f"code_animation_{idx}.html")
        code_file = os.path.join(content_dir, f"cleaned_js_function_{idx}.txt")
        video_file = os.path.join(out_dir, f"code_animation_{idx}_output.mp4")

        if not os.path.exists(html_file):
            print(f"[Step 2] Skipping {idx}: HTML not found")
            continue
        if not os.path.exists(code_file):
            print(f"[Step 2] Skipping {idx}: cleaned code file not found")
            continue

        print(f"\n[Step 2] {idx}/{end}: recording animation...")
        duration = typing_duration_from_file(code_file)
        _capture_animation(html_file, video_file, duration)

    print("\n[Step 2] Complete.")


if __name__ == "__main__":
    run()
