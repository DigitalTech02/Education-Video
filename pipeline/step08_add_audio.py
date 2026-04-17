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


def _pick_music(idx: int) -> str:
    """Rotate through available music tracks."""
    tracks = getattr(cfg, "MUSIC_TRACKS", [])
    if not tracks:
        return cfg.BACKGROUND_MUSIC
    return tracks[idx % len(tracks)]


def run(start: int = None, end: int = None):
    start = start or cfg.START_INDEX
    end = end or cfg.END_INDEX
    stitch_dir = str(cfg.STITCH_DIR)
    out_dir = str(cfg.FINAL_DIR)
    vol_low = cfg.BG_MUSIC_VOLUME
    vol_high = cfg.BG_MUSIC_VOLUME_HIGH
    os.makedirs(out_dir, exist_ok=True)

    music_disabled = (vol_low <= 0 and vol_high <= 0)
    if music_disabled:
        print("[Step 8] Background music disabled (volume = 0). Copying stitched videos as-is.")

    for idx in range(start, end + 1):
        video_name = f"stitched_video_set_{idx}.mp4"
        video_path = os.path.join(stitch_dir, video_name)
        output_path = os.path.join(out_dir, video_name)

        if not os.path.exists(video_path):
            print(f"[Step 8] Skipping {idx}: stitched video not found")
            continue

        if music_disabled:
            import shutil
            shutil.copy2(video_path, output_path)
            print(f"  Copied: {output_path}")
            continue

        music_file = _pick_music(idx)
        if not os.path.exists(music_file):
            print(f"[Step 8] ERROR: music not found: {music_file}")
            continue

        print(f"\n[Step 8] {idx}/{end}: adding background music with ducking...")
        print(f"  Track: {os.path.basename(music_file)}")

        if _has_audio_stream(video_path):
            # Narration present: sidechain-compress the music so it ducks
            # when speech is detected.  normalize=0 prevents amix from
            # boosting the music back up — this was causing the music to
            # be disproportionately loud even at very low volume settings.
            cmd = [
                cfg.FFMPEG_PATH, "-y",
                "-i", video_path,
                "-stream_loop", "-1",
                "-i", music_file,
                "-filter_complex",
                (
                    f"[0:a]aresample=44100,aformat=channel_layouts=stereo[narr];"
                    f"[1:a]aresample=44100,aformat=channel_layouts=stereo,"
                    f"volume={vol_low}[bg];"
                    f"[bg][narr]sidechaincompress="
                    f"threshold=0.02:ratio=8:attack=200:release=1000:level_sc=1[ducked];"
                    f"[narr][ducked]amix=inputs=2:duration=first"
                    f":dropout_transition=9999:normalize=0[aout]"
                ),
                "-map", "0:v:0",
                "-map", "[aout]",
                "-c:v", "copy",
                "-c:a", "aac",
                "-b:a", "192k", "-ar", "44100", "-ac", "2",
                "-movflags", "+faststart",
                output_path,
            ]
            print(f"  Mixing with sidechain ducking (vol={vol_low})")
        else:
            # No narration: apply volume control so music isn't raw full volume
            cmd = [
                cfg.FFMPEG_PATH, "-y",
                "-i", video_path,
                "-stream_loop", "-1",
                "-i", music_file,
                "-filter_complex",
                f"[1:a]volume={vol_high}[bg]",
                "-map", "0:v:0",
                "-map", "[bg]",
                "-shortest",
                "-c:v", "copy",
                "-c:a", "aac",
                "-b:a", "192k", "-ar", "44100", "-ac", "2",
                "-movflags", "+faststart",
                output_path,
            ]
            print(f"  Adding background music only (vol={vol_high})")

        subprocess.run(cmd, check=True)
        print(f"  Saved: {output_path}")

    print("\n[Step 8] Complete.")


if __name__ == "__main__":
    run()
