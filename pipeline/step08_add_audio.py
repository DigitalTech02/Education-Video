"""
Step 8 - Add background music with volume ducking.

When the stitched video has narration, background music ducks to a low volume
during speech and rises during silent transitions (title cards, etc.).

Uses ffmpeg's sidechaincompress to automatically duck music when narration
is detected, creating a professional broadcast-style mix.

Output goes to output/final/.
"""

import os
import subprocess
import config as cfg


def _has_audio_stream(video_path: str) -> bool:
    """Check whether a video file contains an audio stream."""
    cmd = [
        cfg.FFPROBE_PATH,
        "-v", "error",
        "-select_streams", "a",
        "-show_entries", "stream=codec_type",
        "-of", "csv=p=0",
        video_path,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    return "audio" in result.stdout


def run(start: int = None, end: int = None):
    start = start or cfg.START_INDEX
    end = end or cfg.END_INDEX
    stitch_dir = str(cfg.STITCH_DIR)
    out_dir = str(cfg.FINAL_DIR)
    music_file = cfg.BACKGROUND_MUSIC
    vol_low = cfg.BG_MUSIC_VOLUME
    vol_high = cfg.BG_MUSIC_VOLUME_HIGH
    os.makedirs(out_dir, exist_ok=True)

    if not os.path.exists(music_file):
        print(f"[Step 8] ERROR: background music not found: {music_file}")
        return

    for idx in range(start, end + 1):
        video_name = f"stitched_video_set_{idx}.mp4"
        video_path = os.path.join(stitch_dir, video_name)
        output_path = os.path.join(out_dir, video_name)

        if not os.path.exists(video_path):
            print(f"[Step 8] Skipping {idx}: stitched video not found")
            continue

        print(f"\n[Step 8] {idx}/{end}: adding background music with ducking...")

        if _has_audio_stream(video_path):
            # Narration present: use sidechaincompress for automatic ducking.
            # The narration signal controls the compressor on the music track,
            # lowering music volume when speech is detected.
            cmd = [
                cfg.FFMPEG_PATH, "-y",
                "-i", video_path,
                "-stream_loop", "-1",
                "-i", music_file,
                "-filter_complex",
                (
                    f"[0:a]aresample=44100,aformat=channel_layouts=stereo[narr];"
                    f"[1:a]aresample=44100,aformat=channel_layouts=stereo,"
                    f"volume={vol_high}[bg];"
                    f"[bg][narr]sidechaincompress="
                    f"threshold=0.02:ratio=6:attack=200:release=1000:level_sc=1[ducked];"
                    f"[narr][ducked]amix=inputs=2:duration=first:dropout_transition=9999[aout]"
                ),
                "-map", "0:v:0",
                "-map", "[aout]",
                "-c:v", "copy",
                "-c:a", "aac",
                "-b:a", "192k", "-ar", "44100", "-ac", "2",
                "-movflags", "+faststart",
                output_path,
            ]
            print(f"  Mixing with sidechain ducking (narration detected)")
        else:
            cmd = [
                cfg.FFMPEG_PATH, "-y",
                "-i", video_path,
                "-stream_loop", "-1",
                "-i", music_file,
                "-shortest",
                "-c:v", "copy",
                "-c:a", "aac",
                "-b:a", "192k", "-ar", "44100", "-ac", "2",
                "-movflags", "+faststart",
                output_path,
            ]
            print(f"  Adding background music only (no narration)")

        subprocess.run(cmd, check=True)
        print(f"  Saved: {output_path}")

    print("\n[Step 8] Complete.")


if __name__ == "__main__":
    run()
