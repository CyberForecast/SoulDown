"""SoulDown 2.0 engine: link analysis, download queue, conversion and tagging.

This module knows nothing about the interface. The UI reads `Job` objects
(their `rev` counter changes whenever there is something new to paint).
"""
import base64
import os
import re
import shutil
import subprocess
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import yt_dlp
from mutagen.flac import Picture
from mutagen.id3 import APIC, ID3, TALB, TIT2, TPE1, TRCK
from mutagen.mp4 import MP4, MP4Cover
from mutagen.oggopus import OggOpus
from yt_dlp.postprocessor.common import PostProcessor
from yt_dlp.utils import DownloadCancelled

AUDIO, VIDEO = 'audio', 'video'
FORMATS = {AUDIO: ('mp3', 'm4a', 'opus'), VIDEO: ('mp4', 'avi')}
QUALITIES = {AUDIO: ('320', '128', '96'), VIDEO: ('best', '1080', '720', '360')}

QUEUED, STARTING, DOWNLOADING, CONVERTING, DONE, ERROR = (
    'queued', 'starting', 'downloading', 'converting', 'done', 'error')
ACTIVE = (STARTING, DOWNLOADING, CONVERTING)

# Share of a job's work (for the overall bar) that the network transfer represents.
DOWNLOAD_WEIGHT = 0.85

TEMP_PREFIX = '.souldown-'
NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


class SoulDownError(Exception):
    pass


@dataclass(eq=False)
class Job:
    url: str
    title: str
    kind: str
    ext: str
    quality: str
    artist: str = ''
    duration: float = 0
    album: str = ''           # fallback when the site gives no album
    track: int = 0
    status: str = QUEUED
    download: float | None = 0.0    # 0..1, None = size unknown
    convert: float | None = 0.0     # 0..1, None = not measurable
    done_bytes: int = 0
    total_bytes: int = 0
    speed: float = 0
    error: str = ''
    path: Path | None = None
    rev: int = 0
    attempt: 'Attempt | None' = field(default=None, repr=False)

    @property
    def fraction(self):
        if self.status in (DONE, ERROR):
            return 1.0
        return (DOWNLOAD_WEIGHT * (self.download or 0)
                + (1 - DOWNLOAD_WEIGHT) * (self.convert or 0))


class Attempt:
    """One try at a job. Cancelling it makes every later update a no-op."""

    def __init__(self):
        self.cancelled = threading.Event()
        self.process = None

    def check(self):
        if self.cancelled.is_set():
            raise DownloadCancelled('cancelled')


# ---------------------------------------------------------------- utilities

def is_url(text):
    parts = urlparse(text.strip())
    return parts.scheme in ('http', 'https') and '.' in parts.netloc


def _video_and_list(url):
    parts = urlparse(url)
    query = parse_qs(parts.query)
    has_video = 'v' in query or (parts.hostname or '').endswith('youtu.be')
    return has_video, query.get('list', [''])[0]


def is_mix(url):
    """RD... lists are endless automatic mixes: only their song makes sense."""
    has_video, playlist = _video_and_list(url)
    return has_video and playlist.startswith('RD')


def video_inside_playlist(url):
    """True for links such as watch?v=X&list=Y, which can mean two things."""
    has_video, playlist = _video_and_list(url)
    return has_video and bool(playlist) and not is_mix(url)


def safe_name(text, fallback='Unknown', max_bytes=150):
    """Turn any title into a file name valid on Linux, macOS and Windows."""
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]', '_', text or '')
    text = re.sub(r'\s+', ' ', text).strip()
    text = text.encode('utf-8', 'ignore')[:max_bytes].decode('utf-8', 'ignore').strip(' .')
    if re.fullmatch(r'(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?', text):
        text = '_' + text
    return text or fallback


def unique_path(path):
    candidate, n = path, 2
    while candidate.exists():
        candidate = path.with_name(f'{path.stem} ({n}){path.suffix}')
        n += 1
    return candidate


def clean_error(exc):
    text = re.sub(r'\x1b\[[0-9;]*m', '', str(exc)).strip()
    text = re.sub(r'^ERROR:\s*', '', text)
    text = re.sub(r'^\[[^\]]+\]\s+(?:[\w-]+:\s+)?', '', text)
    text = text.split('; please report this issue')[0]
    return text.splitlines()[0] if text else type(exc).__name__


def clean_channel(name):
    return re.sub(r'\s+-\s+Topic$', '', name or '')


def metadata(info, job):
    artists = info.get('artists') or []
    artist = (artists[0] if artists else info.get('artist')
              or clean_channel(info.get('uploader') or info.get('channel')) or job.artist)
    main = re.split(r'\s+(?:ft|feat)\.?\s+', artist or '', flags=re.I)[0]
    return {
        'title': info.get('track') or info.get('title') or job.title,
        'artist': ', '.join(artists) or artist or '',
        'folder': main,
        'album': info.get('album') or job.album,
        'track': info.get('track_number') or job.track,
    }


class _Silent:
    def debug(self, msg): pass
    info = warning = error = debug


def base_options():
    runtimes = {name: {} for name in ('deno', 'node', 'bun') if shutil.which(name)}
    options = {
        'quiet': True, 'no_warnings': True, 'noprogress': True, 'logger': _Silent(),
        'color': 'never', 'socket_timeout': 20, 'retries': 10, 'fragment_retries': 10,
        'extractor_retries': 3,
    }
    if runtimes:
        options['js_runtimes'] = runtimes
    return options


# ----------------------------------------------------------------- analysis

def analyze(url, kind, ext, quality, whole_playlist=True):
    """Resolve a link. Returns (jobs, number of unavailable entries skipped)."""
    options = base_options() | {
        'extract_flat': 'in_playlist', 'noplaylist': not whole_playlist}
    jobs, skipped = [], 0

    def add(entry, album='', track=0):
        jobs.append(Job(
            url=entry.get('webpage_url') or entry['url'],
            title=entry.get('title') or entry.get('id') or entry['url'],
            artist=clean_channel(entry.get('channel') or entry.get('uploader')),
            duration=entry.get('duration') or 0,
            kind=kind, ext=ext, quality=quality, album=album, track=track))

    def walk(info, depth):
        nonlocal skipped
        if 'entries' not in info:
            add(info)
            return
        # "Album - X" is how YouTube Music names its album playlists.
        album = re.sub(r'^Album - ', '', info.get('title') or '')
        track = 0
        for entry in info['entries']:
            if not entry:
                skipped += 1
            elif 'entries' in entry:
                walk(entry, depth + 1)
            elif entry.get('ie_key') in ('YoutubeTab', 'YoutubePlaylist'):
                if depth < 3:
                    try:
                        walk(ydl.extract_info(entry['url'], download=False), depth + 1)
                    except yt_dlp.utils.DownloadError:
                        skipped += 1
            elif entry.get('title') in ('[Private video]', '[Deleted video]'):
                skipped += 1
                track += 1
            else:
                track += 1
                add(entry, album, track)

    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            walk(ydl.extract_info(url, download=False) or {'entries': []}, 0)
    except Exception as exc:
        raise SoulDownError(clean_error(exc)) from exc
    return jobs, skipped


# ----------------------------------------------------------------- progress

class Transfer:
    """Adds up the bytes of every stream of a job (video + audio) as one total."""

    def __init__(self):
        self.streams = {}       # format id -> [downloaded, total]
        self.best = 0.0

    def plan(self, formats):
        for fmt in formats:
            size = fmt.get('filesize') or fmt.get('filesize_approx') or 0
            self.streams[fmt.get('format_id')] = [0, size]

    def update(self, d):
        stream = self.streams.setdefault((d.get('info_dict') or {}).get('format_id'), [0, 0])
        done = d.get('downloaded_bytes') or 0
        total = d.get('total_bytes') or d.get('total_bytes_estimate')
        if d['status'] == 'finished':
            done = total = d.get('total_bytes') or done or stream[0]
        stream[0] = done
        if total:
            stream[1] = max(total, done)
        if self.total:
            # Estimated sizes may be corrected on the way: never move backwards.
            self.best = max(self.best, min(1.0, self.done / self.total))

    @property
    def done(self):
        return int(sum(s[0] for s in self.streams.values()))

    @property
    def total(self):
        """Total bytes, or 0 if any stream does not announce its size."""
        totals = [s[1] for s in self.streams.values()]
        return int(sum(totals)) if totals and all(totals) else 0

    @property
    def fraction(self):
        return self.best if self.total else None


class _PlanSizes(PostProcessor):
    """Runs just before the transfer, once yt-dlp has chosen the formats."""

    def __init__(self, callback):
        super().__init__()
        self.callback = callback

    def run(self, info):
        self.callback(info)
        return [], info


# --------------------------------------------------------------- conversion

def run_ffmpeg(args, attempt, duration=0, on_progress=None):
    """Run ffmpeg reporting its real position (0..1) in the media."""
    attempt.check()
    command = ['ffmpeg', '-nostdin', '-y', '-loglevel', 'error', '-nostats',
               '-progress', 'pipe:1', *map(str, args)]
    with tempfile.TemporaryFile() as errors:
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=errors,
                              stdin=subprocess.DEVNULL, text=True,
                              creationflags=NO_WINDOW) as process:
            attempt.process = process
            try:
                if attempt.cancelled.is_set():
                    process.kill()
                for line in process.stdout:
                    key, _, value = line.strip().partition('=')
                    if key == 'out_time_us' and value.isdigit() and duration and on_progress:
                        on_progress(min(1.0, int(value) / 1e6 / duration))
            except BaseException:
                process.kill()
                raise
            finally:
                attempt.process = None
        attempt.check()
        if process.returncode:
            errors.seek(0)
            detail = errors.read().decode('utf-8', 'replace').strip().splitlines()
            raise SoulDownError('ffmpeg: ' + (detail[-1] if detail else 'conversion failed'))


def audio_args(ext, quality, source_codec):
    top = quality == QUALITIES[AUDIO][0]
    source_codec = source_codec or ''
    # At top quality, keep the original audio when it already has the right codec.
    if top and ((ext == 'opus' and source_codec == 'opus')
                or (ext == 'm4a' and source_codec.startswith('mp4a.40'))):
        return ['-c:a', 'copy']
    encoder = {'mp3': 'libmp3lame', 'm4a': 'aac', 'opus': 'libopus'}[ext]
    bitrate = min(int(quality), 256) if ext == 'opus' else int(quality)
    return ['-c:a', encoder, '-b:a', f'{bitrate}k']


def video_args(ext):
    if ext == 'avi':
        return ['-map', '0:v:0', '-map', '0:a:0?', '-c:v', 'mpeg4', '-vtag', 'xvid',
                '-q:v', '3', '-pix_fmt', 'yuv420p', '-c:a', 'libmp3lame', '-b:a', '192k']
    return ['-c', 'copy']


def write_tags(path, ext, meta, cover):
    if ext == 'mp3':
        tags = ID3()
        tags.add(TIT2(3, meta['title']))
        tags.add(TPE1(3, meta['artist']))
        if meta['album']:
            tags.add(TALB(3, meta['album']))
        if meta['track']:
            tags.add(TRCK(3, str(meta['track'])))
        if cover:
            tags.add(APIC(3, 'image/jpeg', 3, 'Cover', cover))
        tags.save(path, v2_version=3)
        return
    if ext == 'm4a':
        audio = MP4(path)
        names = ('\xa9nam', '\xa9ART', '\xa9alb')
        if meta['track']:
            audio['trkn'] = [(meta['track'], 0)]
        if cover:
            audio['covr'] = [MP4Cover(cover, MP4Cover.FORMAT_JPEG)]
    else:
        audio = OggOpus(path)
        names = ('title', 'artist', 'album')
        if meta['track']:
            audio['tracknumber'] = [str(meta['track'])]
        if cover:
            picture = Picture()
            picture.data, picture.type, picture.mime = cover, 3, 'image/jpeg'
            audio['metadata_block_picture'] = [base64.b64encode(picture.write()).decode()]
    for name, value in zip(names, (meta['title'], meta['artist'], meta['album'])):
        if value:
            audio[name] = [value]
    audio.save()


# ------------------------------------------------------------------- engine

class Engine:
    """Queue with a few parallel downloads. All public methods are thread-safe."""

    def __init__(self, parallel=2):
        self.parallel = parallel
        self.jobs = []
        self.output = Path.home()
        self.running = False
        self._lock = threading.RLock()
        self._run = 0           # changes on every stop, so old workers retire
        self._threads = []
        self._temps = set()

    # -- queue

    def add(self, jobs):
        with self._lock:
            self.jobs.extend(jobs)
            if self.running:
                self._spawn()

    def remove(self, job):
        with self._lock:
            self._cancel(job)
            if job in self.jobs:
                self.jobs.remove(job)
            self._update_running()

    def retry(self, job):
        with self._lock:
            if job.status == ERROR:
                self._reset(job)
                if self.running:
                    self._spawn()

    def clear_done(self):
        with self._lock:
            self.jobs = [j for j in self.jobs if j.status != DONE]

    def start(self, output):
        output = Path(output)
        output.mkdir(parents=True, exist_ok=True)
        if not os.access(output, os.W_OK):
            raise PermissionError(f'{output}')
        with self._lock:
            self.output = output
            self.running = any(j.status == QUEUED for j in self.jobs)
            self._spawn()

    def stop(self):
        """Stop everything; unfinished songs go back to the queue."""
        with self._lock:
            self.running = False
            self._run += 1
            for job in self.jobs:
                if job.status in ACTIVE:
                    self._cancel(job)
                    self._reset(job)

    def shutdown(self, timeout=4):
        self.stop()
        for thread in list(self._threads):
            thread.join(timeout / self.parallel)
        for temp in list(self._temps):
            shutil.rmtree(temp, ignore_errors=True)

    def overall(self):
        with self._lock:
            jobs = list(self.jobs)
        if not jobs:
            return 0.0, 0, 0, 0.0
        finished = sum(j.status in (DONE, ERROR) for j in jobs)
        return (sum(j.fraction for j in jobs) / len(jobs), finished, len(jobs),
                sum(j.speed for j in jobs if j.status == DOWNLOADING))

    # -- internals

    def _spawn(self):
        self._threads = [t for t in self._threads if t.is_alive()]
        current = sum(t.run_id == self._run for t in self._threads)
        waiting = sum(j.status == QUEUED for j in self.jobs)
        for _ in range(min(self.parallel - current, waiting)):
            thread = threading.Thread(target=self._work, args=(self._run,), daemon=True)
            thread.run_id = self._run
            self._threads.append(thread)
            thread.start()

    def _reset(self, job):
        job.status, job.download, job.convert = QUEUED, 0.0, 0.0
        job.done_bytes = job.total_bytes = 0
        job.speed, job.error, job.attempt = 0, '', None
        job.rev += 1

    def _cancel(self, job):
        attempt, job.attempt = job.attempt, None
        if attempt:
            attempt.cancelled.set()
            process = attempt.process
            if process:
                process.kill()

    def _update_running(self):
        if not any(j.status == QUEUED or j.status in ACTIVE for j in self.jobs):
            self.running = False

    def _set(self, job, attempt, **values):
        with self._lock:
            attempt.check()
            for name, value in values.items():
                setattr(job, name, value)
            job.rev += 1

    def _work(self, run_id):
        while True:
            with self._lock:
                job = next((j for j in self.jobs if j.status == QUEUED), None)
                if run_id != self._run or job is None:
                    # Retire under the lock, so _spawn never counts on this thread.
                    threading.current_thread().run_id = None
                    return
                self._reset(job)
                attempt = job.attempt = Attempt()
                job.status = STARTING
                output = self.output
            try:
                self._process(job, attempt, output)
            except Exception as exc:
                with self._lock:
                    if not attempt.cancelled.is_set():
                        job.status, job.error, job.speed = ERROR, clean_error(exc), 0
                        job.rev += 1
            finally:
                with self._lock:
                    self._update_running()

    def _process(self, job, attempt, output):
        temp = Path(tempfile.mkdtemp(prefix=TEMP_PREFIX, dir=output))
        self._temps.add(temp)
        try:
            info, source = self._download(job, attempt, temp)
            meta = metadata(info, job)
            self._set(job, attempt, status=CONVERTING, convert=0.0, speed=0,
                      title=meta['title'], artist=meta['artist'])
            result = self._convert(job, attempt, info, source, temp)
            if job.kind == AUDIO:
                write_tags(result, job.ext, meta, self._cover(info, attempt, temp))
            folder = output / safe_name(meta['folder'], 'Unknown artist')
            if meta['album']:
                folder /= safe_name(meta['album'], 'Unknown album')
            with self._lock:
                attempt.check()
                folder.mkdir(parents=True, exist_ok=True)
                path = unique_path(folder / f"{safe_name(meta['title'])}.{job.ext}")
                shutil.move(result, path)
                self._set(job, attempt, status=DONE, download=1.0, convert=1.0, path=path)
        finally:
            shutil.rmtree(temp, ignore_errors=True)
            self._temps.discard(temp)

    def _download(self, job, attempt, temp):
        transfer = Transfer()

        def plan(info):
            transfer.plan(info.get('requested_formats') or [info])
            self._set(job, attempt, title=info.get('track') or info.get('title') or job.title,
                      duration=info.get('duration') or job.duration,
                      total_bytes=transfer.total)

        def progress(d):
            attempt.check()
            if d['status'] not in ('downloading', 'finished'):
                return
            transfer.update(d)
            self._set(job, attempt, status=DOWNLOADING, download=transfer.fraction,
                      done_bytes=transfer.done, total_bytes=transfer.total,
                      speed=d.get('speed') or 0)

        def merging(d):
            if d['status'] == 'started' and d['postprocessor'] == 'Merger':
                self._set(job, attempt, status=CONVERTING, download=1.0, convert=None, speed=0)

        options = base_options() | {
            'outtmpl': str(temp / 'source.%(ext)s'),
            'noplaylist': True,
            'progress_hooks': [progress],
            'postprocessor_hooks': [merging],
            # Small fixed blocks: the byte count is refreshed many times per second.
            'noresizebuffer': True, 'buffersize': 64 * 1024,
        }
        if job.kind == AUDIO:
            options['format'] = 'bestaudio/best'
            if job.ext == 'm4a':
                options['format_sort'] = ['acodec:aac']
        else:
            options['format'] = 'bestvideo+bestaudio/best'
            res = 'res' if job.quality == 'best' else f'res:{job.quality}'
            options['format_sort'] = [res, 'fps', 'vcodec:h264', 'acodec:aac']
            options['merge_output_format'] = 'mp4' if job.ext == 'mp4' else 'mkv'

        with yt_dlp.YoutubeDL(options) as ydl:
            ydl.add_post_processor(_PlanSizes(plan), when='before_dl')
            info = ydl.extract_info(job.url, download=True)
        attempt.check()
        downloads = (info or {}).get('requested_downloads') or []
        if not downloads:
            raise SoulDownError('Nothing to download at this link')
        self._set(job, attempt, download=1.0)
        return info, Path(downloads[0]['filepath'])

    def _convert(self, job, attempt, info, source, temp):
        if job.kind == VIDEO:
            if source.suffix == f'.{job.ext}':
                return source
            args = video_args(job.ext)
        else:
            args = ['-map', '0:a:0', '-map_metadata', '-1',
                    *audio_args(job.ext, job.quality, info.get('acodec'))]
        result = temp / f'result.{job.ext}'
        run_ffmpeg(['-i', source, *args, result], attempt, info.get('duration') or job.duration,
                   lambda value: self._set(job, attempt, convert=value))
        return result

    def _cover(self, info, attempt, temp):
        """Square JPEG cover, or None: a missing cover must not lose the song."""
        if not info.get('thumbnail'):
            return None
        try:
            with yt_dlp.YoutubeDL(base_options()) as ydl:
                raw = temp / 'cover.raw'
                raw.write_bytes(ydl.urlopen(info['thumbnail']).read())
            image = temp / 'cover.jpg'
            run_ffmpeg(['-i', raw, '-frames:v', '1', '-vf',
                        "crop='min(iw,ih)':'min(iw,ih)'", '-q:v', '2', image], attempt)
            return image.read_bytes()
        except DownloadCancelled:
            raise
        except Exception:
            return None
