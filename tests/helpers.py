"""Local, slow HTTP server with generated media, so tests need no internet."""
import http.server
import subprocess
import tempfile
import threading
import time
from pathlib import Path


class Server:
    def __init__(self, delay=0.01):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        ff = ['ffmpeg', '-loglevel', 'error', '-y']
        subprocess.run([*ff, '-f', 'lavfi', '-i', 'sine=duration=20', '-b:a', '192k',
                        root / 'song.mp3'], check=True)
        subprocess.run([*ff, '-f', 'lavfi', '-i', 'testsrc=duration=2:size=320x240', '-f',
                        'lavfi', '-i', 'sine=duration=2', '-shortest', root / 'clip.mp4'],
                       check=True)
        outer = self
        self.delay = delay

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args): pass

            def do_HEAD(self): self.reply(False)

            def do_GET(self): self.reply(True)

            def reply(self, body):
                path = root / self.path.split('?')[0].strip('/')
                if not path.is_file():
                    self.send_error(404)
                    return
                data = path.read_bytes()
                self.send_response(200)
                self.send_header('Content-Type',
                                 'audio/mpeg' if path.suffix == '.mp3' else 'video/mp4')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                try:
                    for i in range(0, len(data) if body else 0, 16384):
                        self.wfile.write(data[i:i + 16384])
                        time.sleep(outer.delay)
                except OSError:
                    pass

        self.http = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.http.server_port}/'

    def close(self):
        self.http.shutdown()
        self.http.server_close()
        self.temp.cleanup()


def wait(condition, timeout=20, step=0.005):
    end = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > end:
            raise AssertionError('timed out')
        time.sleep(step)
