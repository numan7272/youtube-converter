# YouTube Converter

A web UI for `yt-dlp` that runs locally and installs as a PWA. I built this because every existing GUI either wants money for what `yt-dlp` does for free, ships from a sketchy installer, or stops working three weeks after release.

It runs as a single Python process that serves the frontend over HTTP. Chrome/Edge prompts to install it as an app — after that it lives in its own window without browser chrome. The same backend handles single videos, Shorts, and full playlists.

## What's in here

**Frontend.** Single-page app, no separate build step. Served directly by the backend. PWA manifest plus a service worker so it installs on Windows, Android, and iOS. Dark theme with glassmorphism — purely cosmetic.

**Backend.** FastAPI with a small job manager around `yt-dlp`. Each download is a background job; the frontend polls `/api/jobs/{id}` for progress, speed, and ETA. `ffmpeg` does the mux/remux for MP3, M4A, MKV, WEBM. Playlists are downloaded sequentially and bundled into one ZIP.

## Formats

- **Video** — MP4 / WEBM / MKV, up to 1080p or "best available"
- **Audio** — MP3 / M4A / OPUS / WAV / FLAC / AAC, at 128 / 192 / 256 / 320 kbps
- **Playlist** — every entry packed into a single ZIP

Shorts are detected from the URL pattern. Otherwise no special handling.

## Why no Flutter / Electron / Tauri?

PWA was the right call. One codebase covers Browser, Windows, Android, and iOS. No SDK to install on the user side, no 50 MB Electron runtime. Chrome and Edge handle the "install as app" flow themselves. The whole thing is HTML, CSS, and plain JS over a Python backend — the simplest stack that could actually work.

## Requirements

- Python 3.10+
- `ffmpeg` on `PATH`
  - macOS: `brew install ffmpeg`
  - Debian/Ubuntu: `sudo apt install ffmpeg`
  - Windows: `winget install ffmpeg`, or a build from gyan.dev

## Run

```bash
# Linux/macOS
./run.sh

# Windows
run.bat
```

The script creates a venv on first launch, installs everything, then starts `uvicorn`. App at `http://localhost:8000`.

Manual:

```bash
python3 -m venv .venv
source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn backend.app:app --host 0.0.0.0 --port 8000
```

## Install as an app

- **Chrome/Edge** — install icon in the address bar
- **Android Chrome** — menu → Install App
- **iOS Safari** — Share → Add to Home Screen

After install, the converter opens in its own window with no browser UI.

## API

| Method | Endpoint                  | What it does                                      |
|--------|---------------------------|---------------------------------------------------|
| GET    | `/api/health`             | health check, reports ffmpeg detection            |
| POST   | `/api/info`               | metadata for a video / Short / playlist URL       |
| POST   | `/api/download`           | start a job, returns `job_id`                     |
| GET    | `/api/jobs/{id}`          | live job status, progress, speed, ETA             |
| GET    | `/api/jobs/{id}/file`     | download the finished file or ZIP                 |

Example:

```bash
curl -X POST http://localhost:8000/api/download \
  -H 'content-type: application/json' \
  -d '{"url": "https://www.youtube.com/watch?v=...", "format": "mp3", "quality": "320k"}'
```

## Project layout

```
youtube-converter/
├── backend/
│   └── app.py              # FastAPI + yt-dlp + job manager
├── frontend/
│   ├── index.html
│   ├── styles.css
│   ├── app.js              # state, polling, PWA registration
│   ├── sw.js               # service worker (app shell cache)
│   ├── manifest.webmanifest
│   └── icon.svg
├── requirements.txt
├── run.sh / run.bat
└── README.md
```

## Heads up

This is for personal use — your own recordings, public-domain content, anything you have permission to download. Respect YouTube's ToS and the creators' rights. I'm not your lawyer.
