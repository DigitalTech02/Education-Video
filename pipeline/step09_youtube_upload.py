"""
Step 9 – Upload final videos to YouTube.

Reads metadata from output/metadata/stitched_video_set_{idx}.txt,
picks up thumbnails from output/thumbnails/, and uploads the final
videos from output/final/.

Requires:
  - client_secrets.json in assets/
  - token.pickle in assets/ (created on first OAuth flow)
"""

import os
import re
import pickle

from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google.auth.transport.requests import Request

import config as cfg

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def _authenticate():
    creds = None
    token_path = cfg.YOUTUBE_TOKEN_PICKLE
    secrets_path = cfg.YOUTUBE_CLIENT_SECRETS

    if os.path.exists(token_path):
        with open(token_path, "rb") as f:
            creds = pickle.load(f)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(secrets_path, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(token_path, "wb") as f:
            pickle.dump(creds, f)

    return build("youtube", "v3", credentials=creds)


def _parse_metadata(filepath: str) -> tuple[str, str, list[str]]:
    title, description = "", ""
    tags = ["python", "programming", "tutorial", "coding"]
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            lines = f.readlines()
        for i, line in enumerate(lines):
            if line.startswith("Title:"):
                title = line.replace("Title:", "").strip().strip('"')
            elif line.startswith("Tags:"):
                raw_tags = line.replace("Tags:", "").strip()
                parsed = [t.strip() for t in raw_tags.split(",") if t.strip()]
                if parsed:
                    tags = parsed
            elif line.startswith("Description:"):
                desc_lines = [line.replace("Description:", "").strip()]
                for dl in lines[i + 1:]:
                    if dl.strip() == "---":
                        break
                    desc_lines.append(dl.strip().replace("**", ""))
                description = "\n".join(desc_lines).strip()
                break

        description = description.encode("ascii", "ignore").decode()
        description = re.sub(r"\s+$", "", description)
    except FileNotFoundError:
        print(f"  WARNING: metadata file not found: {filepath}")
    return title, description, tags


def run(start: int = None, end: int = None):
    start = start or cfg.START_INDEX
    end = end or cfg.END_INDEX
    video_dir = str(cfg.FINAL_DIR)
    meta_dir = str(cfg.METADATA_DIR)
    thumb_dir = str(cfg.THUMBNAIL_DIR)

    youtube = _authenticate()

    for idx in range(start, end + 1):
        video_file = os.path.join(video_dir, f"stitched_video_set_{idx}.mp4")
        meta_file = os.path.join(meta_dir, f"stitched_video_set_{idx}.txt")
        thumb_file = os.path.join(thumb_dir, f"thumbnail_{idx - start + 1}.png")

        if not os.path.exists(video_file):
            print(f"[Step 9] Skipping {idx}: final video not found")
            continue

        title, description, tags = _parse_metadata(meta_file)
        if not title:
            print(f"[Step 9] Skipping {idx}: no title in metadata")
            continue

        print(f"\n[Step 9] {idx}/{end}: uploading '{title}'...")

        body = {
            "snippet": {
                "title": title,
                "description": description,
                "tags": tags,
                "categoryId": "22",
            },
            "status": {"privacyStatus": "unlisted"},
        }
        media = MediaFileUpload(video_file, chunksize=-1, resumable=True)

        try:
            resp = youtube.videos().insert(
                part="snippet,status", body=body, media_body=media
            ).execute()
            vid_id = resp["id"]
            print(f"  Uploaded! Video ID: {vid_id}")

            if os.path.exists(thumb_file):
                youtube.thumbnails().set(
                    videoId=vid_id,
                    media_body=MediaFileUpload(thumb_file),
                ).execute()
                print(f"  Thumbnail uploaded: {thumb_file}")
            else:
                print(f"  WARNING: thumbnail not found: {thumb_file}")

        except Exception as e:
            print(f"  ERROR uploading {video_file}: {e}")

    print("\n[Step 9] Complete.")


if __name__ == "__main__":
    run()
