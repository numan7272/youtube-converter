"""YouTube Converter backend.

FastAPI service that wraps yt-dlp to download YouTube videos, shorts and
playlists into MP3, MP4 and other formats. Downloads run as background jobs
that the frontend polls for progress updates.
"""

from __future__ import annotations

import asyncio
import logging
import re
import shutil
import threading
import time
import uuid
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("ytc")

ROOT = Path(__file__).resolve().parent.parent
DOWNLOAD_DIR = ROOT / "downloads"
FRONTEND_DIR = ROOT / "frontend"
DOWNLOAD_DIR.mkdir(exist_ok=True)

# Hold finished files for an hour, then sweep them.
JOB_TTL_SECONDS = 60 * 60

YOUTUBE_HOST_RE = re.compile(
    r"^(https?://)?(www\.|m\.|music\.)?(youtube\.com|youtu\.be|youtube-nocookie\.com)/",
    re.IGNORECASE,
)

AUDIO_FORMATS = {"mp3", "m4a", "opus", "wav", "flac", "aac"}
VIDEO_FORMATS = {"mp4", "webm", "mkv"}
ALL_FORMATS = AUDIO_FORMATS | VIDEO_FORMATS


@dataclass
class Job:
    id: str
    url: str
    fmt: str
    quality: str
    status: str = "queued"  # queued | running | done | error
    progress: float = 0.0
    speed: str = ""
    eta: str = ""
    title: str = ""
    message: str = ""
    files: list[Path] = field(default_factory=list)
    archive: Path | None = None
    is_playlist: bool = False
    total_items: int = 0
    completed_items: int = 0
    created_at: float = field(default_factory=time.time)
    finished_at: float | None = None


JOBS: dict[str, Job] = {}
JOBS_LOCK = threading.Lock()


def is_youtube_url(url: str) -> bool:
    return bool(YOUTUBE_HOST_RE.match(url.strip()))


def human_bytes(num: float | None) -> str:
    if not num:
        return ""
    for unit in ("B", "KB", "MB", "GB"):
        if num < 1024:
            return f"{num:.1f} {unit}"
        num /= 1024
    return f"{num:.1f} TB"


class InfoRequest(BaseModel):
    url: str


class DownloadRequest(BaseModel):
    url: str
    format: str = Field(default="mp4", description="mp3, mp4, m4a, webm, opus, wav, flac, aac, mkv")
    quality: str = Field(default="best", description="best, 1080, 720, 480, 360, 192k, 320k...")


def build_ydl_opts(job: Job) -> dict[str, Any]:
    """Translate a job spec into yt-dlp options."""
    job_dir = DOWNLOAD_DIR / job.id
    job_dir.mkdir(exist_ok=True)
    outtmpl = str(job_dir / "%(playlist_index&{}-|)s%(title)s.%(ext)s")

    opts: dict[str, Any] = {
        "outtmpl": outtmpl,
        "noplaylist": False,
        "ignoreerrors": "only_download",
        "restrictfilenames": True,
        "windowsfilenames": True,
        "noprogress": True,
        "quiet": True,
        "no_warnings": True,
        "concurrent_fragment_downloads": 4,
        "retries": 5,
        "fragment_retries": 5,
        "progress_hooks": [lambda d: _on_progress(job, d)],
        "postprocessor_hooks": [lambda d: _on_postprocess(job, d)],
    }

    fmt = job.fmt.lower()
    quality = job.quality.lower()

    if fmt in AUDIO_FORMATS:
        # Pull bestaudio, then transcode with ffmpeg to the requested codec.
        bitrate = "192"
        if quality.endswith("k") and quality[:-1].isdigit():
            bitrate = quality[:-1]
        opts["format"] = "bestaudio/best"
        opts["postprocessors"] = [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": fmt,
                "preferredquality": bitrate,
            },
            {"key": "FFmpegMetadata"},
        ]
    else:
        # Video path. "best" picks the highest quality; otherwise cap height.
        if quality == "best":
            sel = "bestvideo*+bestaudio/best"
        else:
            height = re.sub(r"\D", "", quality) or "1080"
            sel = (
                f"bestvideo[height<={height}]+bestaudio/best[height<={height}]/best"
            )
        opts["format"] = sel
        opts["merge_output_format"] = fmt
        opts["postprocessors"] = [
            {"key": "FFmpegMetadata"},
        ]

    return opts


def _on_progress(job: Job, d: dict[str, Any]) -> None:
    status = d.get("status")
    if status == "downloading":
        downloaded = d.get("downloaded_bytes") or 0
        total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
        if total:
            job.progress = round((downloaded / total) * 100, 1)
        job.speed = human_bytes(d.get("speed")) + "/s" if d.get("speed") else ""
        eta = d.get("eta")
        job.eta = f"{eta}s" if eta else ""
        info = d.get("info_dict") or {}
        if info.get("title"):
            job.title = info["title"]
        job.status = "running"
        job.message = "Lade herunter..."
    elif status == "finished":
        job.message = "Verarbeite Datei..."
        job.completed_items += 1


def _on_postprocess(job: Job, d: dict[str, Any]) -> None:
    if d.get("status") == "started":
        job.message = f"Konvertiere ({d.get('postprocessor', '')})..."
    elif d.get("status") == "finished":
        job.message = "Fertig konvertiert."


def _collect_output_files(job: Job) -> list[Path]:
    job_dir = DOWNLOAD_DIR / job.id
    if not job_dir.exists():
        return []
    files: list[Path] = []
    for p in job_dir.iterdir():
        if p.is_file() and not p.name.endswith((".part", ".ytdl", ".temp")):
            # Filter intermediate files; keep finals only.
            files.append(p)
    files.sort()
    return files


def _maybe_zip(job: Job) -> None:
    """If a playlist produced multiple files, bundle them into a single zip."""
    if len(job.files) <= 1:
        return
    zip_path = DOWNLOAD_DIR / job.id / f"{job.id}.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for f in job.files:
            zf.write(f, arcname=f.name)
    job.archive = zip_path


def run_job(job: Job) -> None:
    try:
        opts = build_ydl_opts(job)
        with YoutubeDL(opts) as ydl:
            info = ydl.extract_info(job.url, download=False)
            if info and info.get("_type") == "playlist":
                job.is_playlist = True
                entries = info.get("entries") or []
                job.total_items = sum(1 for e in entries if e)
                job.title = info.get("title") or "Playlist"
            else:
                job.total_items = 1
                job.title = (info or {}).get("title") or job.title
            ydl.download([job.url])

        job.files = _collect_output_files(job)
        if not job.files:
            raise RuntimeError("Es wurden keine Ausgabedateien erzeugt.")
        _maybe_zip(job)
        job.progress = 100.0
        job.status = "done"
        job.message = "Fertig."
        job.finished_at = time.time()
    except DownloadError as e:
        job.status = "error"
        job.message = f"Download-Fehler: {e}"
        job.finished_at = time.time()
        log.exception("download error")
    except Exception as e:
        job.status = "error"
        job.message = f"Fehler: {e}"
        job.finished_at = time.time()
        log.exception("job failed")


def cleanup_old_jobs() -> None:
    now = time.time()
    with JOBS_LOCK:
        stale = [
            jid
            for jid, j in JOBS.items()
            if j.finished_at and now - j.finished_at > JOB_TTL_SECONDS
        ]
        for jid in stale:
            shutil.rmtree(DOWNLOAD_DIR / jid, ignore_errors=True)
            JOBS.pop(jid, None)


async def _cleanup_loop() -> None:
    while True:
        await asyncio.sleep(300)
        try:
            cleanup_old_jobs()
        except Exception:
            log.exception("cleanup error")


app = FastAPI(title="YouTube Converter", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def _startup() -> None:
    asyncio.create_task(_cleanup_loop())
    if not shutil.which("ffmpeg"):
        log.warning(
            "ffmpeg wurde nicht im PATH gefunden – Audio-Konvertierung "
            "(MP3 etc.) wird fehlschlagen. Bitte ffmpeg installieren."
        )


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "ok": True,
        "ffmpeg": bool(shutil.which("ffmpeg")),
        "formats": sorted(ALL_FORMATS),
    }


@app.post("/api/info")
def video_info(req: InfoRequest) -> dict[str, Any]:
    if not is_youtube_url(req.url):
        raise HTTPException(400, "Bitte eine gültige YouTube-URL angeben.")
    try:
        with YoutubeDL({"quiet": True, "no_warnings": True, "skip_download": True}) as ydl:
            info = ydl.extract_info(req.url, download=False) or {}
    except DownloadError as e:
        raise HTTPException(400, f"Konnte Video nicht laden: {e}")

    if info.get("_type") == "playlist":
        entries = [e for e in (info.get("entries") or []) if e]
        return {
            "type": "playlist",
            "title": info.get("title") or "Playlist",
            "uploader": info.get("uploader") or "",
            "count": len(entries),
            "thumbnail": (entries[0].get("thumbnail") if entries else None),
            "items": [
                {
                    "title": e.get("title"),
                    "duration": e.get("duration"),
                    "thumbnail": e.get("thumbnail"),
                }
                for e in entries[:25]
            ],
        }

    is_short = "/shorts/" in req.url.lower() or (
        info.get("duration") and info["duration"] <= 60
    )
    return {
        "type": "short" if is_short else "video",
        "title": info.get("title"),
        "uploader": info.get("uploader"),
        "duration": info.get("duration"),
        "thumbnail": info.get("thumbnail"),
        "view_count": info.get("view_count"),
    }


@app.post("/api/download")
def start_download(req: DownloadRequest) -> dict[str, str]:
    if not is_youtube_url(req.url):
        raise HTTPException(400, "Bitte eine gültige YouTube-URL angeben.")
    fmt = req.format.lower()
    if fmt not in ALL_FORMATS:
        raise HTTPException(400, f"Format '{fmt}' wird nicht unterstützt.")
    if fmt in AUDIO_FORMATS and not shutil.which("ffmpeg"):
        raise HTTPException(
            500,
            "ffmpeg fehlt auf dem Server – Audio-Konvertierung nicht möglich.",
        )

    job = Job(id=uuid.uuid4().hex[:12], url=req.url.strip(), fmt=fmt, quality=req.quality)
    with JOBS_LOCK:
        JOBS[job.id] = job
    threading.Thread(target=run_job, args=(job,), daemon=True).start()
    return {"job_id": job.id}


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str) -> JSONResponse:
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "Job nicht gefunden.")
    payload = {
        "id": job.id,
        "status": job.status,
        "progress": job.progress,
        "speed": job.speed,
        "eta": job.eta,
        "title": job.title,
        "message": job.message,
        "is_playlist": job.is_playlist,
        "total_items": job.total_items,
        "completed_items": job.completed_items,
        "format": job.fmt,
        "quality": job.quality,
        "files": [f.name for f in job.files],
        "download_url": f"/api/jobs/{job.id}/file" if job.status == "done" else None,
    }
    return JSONResponse(payload)


@app.get("/api/jobs/{job_id}/file")
def job_file(job_id: str):
    job = JOBS.get(job_id)
    if not job or job.status != "done" or not job.files:
        raise HTTPException(404, "Datei nicht verfügbar.")
    target = job.archive if job.archive else job.files[0]
    return FileResponse(
        path=target,
        filename=target.name,
        media_type="application/octet-stream",
    )


# Static frontend mount (last so /api routes win).
if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
