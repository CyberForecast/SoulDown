![Version](https://img.shields.io/badge/version-2.0-green)  
![by](https://img.shields.io/badge/by-S3RGI09-blue)  
![License](https://img.shields.io/badge/license-AGPLv3-purple)  

# SoulDown - S3RGI09  
<img src="https://github.com/user-attachments/assets/6e1c5313-af7a-4a8e-9ef2-52825c9e577d" alt="souldown" width="200">  

**SoulDown** is a desktop application to download songs, full albums and videos from YouTube, organized into folders by artist and album.

![SoulDown 2.0](docs/screenshot.png)

## Download

**[Get SoulDown for Windows, macOS and Linux](https://github.com/CyberForecast/SoulDown/releases/latest)**. Nothing else to install: ffmpeg and everything it needs is included. The release page explains how to open it on each system.

## Main Features

- **One link is enough**: paste (or drop) a song, album or playlist and every song appears in the queue. Remove the ones you do not want.
- **Real progress**: the blue bar is the data actually received, video and audio together, with size and speed. The green bar is the conversion, as measured by ffmpeg.
- **Audio**: MP3, M4A (AAC) or Opus at 320, 128 or 96 kbps, with title, artist, album and square cover art.
- **Video**: MP4 or AVI at 360p, 720p, 1080p or the best available.
- **Queue control**: two downloads at a time; stop, resume, cancel or retry each one, and add more while it is running.
- **Automatic organization**: `Artist/Album/Song.mp3` (`Artist/Song.mp3` if there is no album). Existing files are never overwritten.
- **English and Spanish**, following the system language.

At the highest quality, M4A and Opus keep the original audio untouched when YouTube already provides that codec. Opus is capped at 256 kbps.

## Run from source

You need:

- Linux, Windows or macOS with **Python 3.10** or higher.
- **[ffmpeg](https://ffmpeg.org/download.html)** (with ffprobe) in the `PATH`.
- **[Deno](https://deno.com/)** or **Node.js**, which yt-dlp needs for some YouTube formats.

```bash
git clone https://github.com/CyberForecast/SoulDown.git
cd SoulDown
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python souldown.py
```

On Windows, use `.venv\Scripts\pip` and `.venv\Scripts\python`.

**If downloads start failing with error 403**, YouTube has probably changed something. Update yt-dlp:

```bash
.venv/bin/pip install -U "yt-dlp[default]"
```

If you use the downloadable version, get the latest release instead.

## Development

`souldown_core.py` is the engine (no interface code) and `souldown.py` is the interface. The tests use a local server and need no internet:

```bash
.venv/bin/python -m unittest
```

`installer/build.py` builds the package of the current system. GitHub builds all of them, always with the newest yt-dlp, and publishes a release when a `v*` tag is pushed.

>[!warning]  
>This tool can be used for copyright infringement and piracy.  
>It is your responsibility to use it ethically and legally.  

## License  

This project is licensed under the GNU Affero General Public License. See the `LICENSE` file for more details.
