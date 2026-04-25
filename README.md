# YouTube Converter

Ein moderner YouTube-Konverter für **MP3, MP4** und weitere Formate – mit
Unterstützung für **Videos, Shorts und ganze Playlists**. Die Oberfläche
läuft im **Browser**, lässt sich auf **Windows** und **Handy** als App
installieren (PWA), und sieht in einem klaren, dunklen Look mit
Glas-Effekten zu Hause aus.

## Features

- 🎬 Videos in **MP4 / WEBM / MKV** (bis 1080p oder „Beste verfügbar")
- 🎵 Audio in **MP3 / M4A / OPUS / WAV / FLAC / AAC** (128–320 kbps)
- 📃 **Playlists** – alle Folgen in einem Rutsch, gebündelt als ZIP
- ⚡ **Shorts** werden automatisch erkannt
- 📲 **Cross-Platform** – Browser, Windows-Desktop, Android & iPhone via PWA
- 🎨 Modernes, anspruchsvolles Design (Glassmorphism, Gradient-Accent)
- 🔌 Job-basiertes Backend mit Live-Fortschritt, Geschwindigkeit und ETA

## Architektur

```
┌──────────────────────┐      HTTP/JSON      ┌────────────────────────┐
│  Frontend (PWA)      │ ───────────────────► │  FastAPI + yt-dlp      │
│  HTML / CSS / JS     │                      │  (background jobs)     │
│  Service Worker      │ ◄─────────────────── │  ffmpeg postprocessing │
└──────────────────────┘                      └────────────────────────┘
```

Das Frontend ist eine reine Single-Page-App und wird direkt vom Backend
ausgeliefert – kein separater Build-Schritt nötig.

> **Warum kein Flutter?** Eine responsive PWA deckt Browser, Windows und
> Mobile mit einer Codebasis ab, ohne dass Endnutzer das Flutter-SDK
> installieren müssen. Die Oberfläche lässt sich aus Chrome / Edge mit
> einem Klick als „App" installieren und verhält sich danach wie eine
> native Anwendung.

## Voraussetzungen

- **Python 3.10+**
- **ffmpeg** im `PATH` (für MP3 / Audio-Konvertierung &
  MP4-Mux/-Remux). Installation:
  - macOS: `brew install ffmpeg`
  - Debian/Ubuntu: `sudo apt install ffmpeg`
  - Windows: <https://www.gyan.dev/ffmpeg/builds/> oder `winget install ffmpeg`

## Schnellstart

### Linux / macOS

```bash
./run.sh
```

### Windows

```bat
run.bat
```

Beim ersten Start wird automatisch ein virtuelles Environment angelegt
und alle Abhängigkeiten installiert. Danach ist die App unter
<http://localhost:8000> erreichbar.

### Manuell

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn backend.app:app --host 0.0.0.0 --port 8000
```

## Als App installieren

- **Chrome / Edge (Windows / macOS / Linux):** rechts in der Adressleiste
  auf das Installations-Symbol klicken.
- **Android (Chrome):** Menü → „App installieren".
- **iOS (Safari):** Teilen → „Zum Home-Bildschirm".

Danach läuft der Converter im eigenen Fenster, ohne Browser-Chrome.

## API

| Methode | Endpoint                     | Zweck                                |
|--------:|------------------------------|--------------------------------------|
| GET     | `/api/health`                | Statuscheck (inkl. ffmpeg-Erkennung) |
| POST    | `/api/info`                  | Metadaten zu Video/Short/Playlist    |
| POST    | `/api/download`              | Job starten, liefert `job_id`        |
| GET     | `/api/jobs/{id}`             | Live-Status und Fortschritt          |
| GET     | `/api/jobs/{id}/file`        | Fertige Datei (oder ZIP) abrufen     |

Beispiel-Request:

```bash
curl -X POST http://localhost:8000/api/download \
  -H 'content-type: application/json' \
  -d '{"url":"https://www.youtube.com/watch?v=...","format":"mp3","quality":"320k"}'
```

## Projektstruktur

```
youtube-converter/
├── backend/
│   └── app.py             # FastAPI + yt-dlp + Job-Manager
├── frontend/
│   ├── index.html         # UI-Markup
│   ├── styles.css         # Modernes Dark-Theme + Glassmorphism
│   ├── app.js             # State, Polling, PWA-Registrierung
│   ├── sw.js              # Service Worker (App-Shell-Cache)
│   ├── manifest.webmanifest
│   └── icon.svg
├── requirements.txt
├── run.sh / run.bat
└── README.md
```

## Hinweise

Dieses Projekt ist für **private Nutzung** gedacht (z. B. eigene
Inhalte, gemeinfreie Werke, Inhalte mit Download-Erlaubnis). Bitte
beachte das Urheberrecht und die [YouTube
Nutzungsbedingungen](https://www.youtube.com/t/terms).
