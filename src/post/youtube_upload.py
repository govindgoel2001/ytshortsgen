"""
post/youtube_upload.py — upload a finished Short to YouTube (Data API v3).

First run opens a browser for OAuth consent and caches a token. After that it's
non-interactive. Start uploads as `private`, eyeball the result in YouTube
Studio, then flip to public — never blind-publish.

Setup:
  1. Google Cloud Console -> enable "YouTube Data API v3"
  2. Create OAuth client ID -> type "Desktop app" -> download as client_secret.json
  3. Put client_secret.json in the project root (path set in .env)
"""
from __future__ import annotations

import os
from pathlib import Path

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def _service():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    secret = os.getenv("YOUTUBE_CLIENT_SECRET_FILE", "client_secret.json")
    token = os.getenv("YOUTUBE_TOKEN_FILE", "token.json")
    creds = None
    if Path(token).exists():
        creds = Credentials.from_authorized_user_file(token, SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not Path(secret).exists():
                raise RuntimeError(
                    f"Missing {secret}. Download an OAuth desktop client_secret "
                    "from Google Cloud Console (see this file's docstring)."
                )
            flow = InstalledAppFlow.from_client_secrets_file(secret, SCOPES)
            creds = flow.run_local_server(port=0)
        Path(token).write_text(creds.to_json(), encoding="utf-8")
    return build("youtube", "v3", credentials=creds)


def upload_short(
    video: Path,
    title: str,
    description: str = "",
    tags: list[str] | None = None,
    category_id: str = "17",
    privacy: str = "private",
) -> str:
    from googleapiclient.http import MediaFileUpload

    if not video.exists():
        raise FileNotFoundError(video)
    if "#shorts" not in (title + description).lower():
        description = (description + "\n\n#shorts").strip()

    youtube = _service()
    body = {
        "snippet": {
            "title": title[:100],
            "description": description[:4900],
            "tags": tags or [],
            "categoryId": category_id,
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
        },
    }
    media = MediaFileUpload(str(video), chunksize=-1, resumable=True,
                            mimetype="video/*")
    request = youtube.videos().insert(
        part="snippet,status", body=body, media_body=media
    )

    print(f"Uploading {video.name} …")
    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"  {int(status.progress() * 100)}%")
    vid = response["id"]
    url = f"https://youtu.be/{vid}"
    print(f"Done ({privacy}): {url}")
    print("Review it in YouTube Studio before making it public.")
    return url
