"""Build the SoulDown package of the current system into dist/.

    python installer/build.py tools     only download ffmpeg and Deno
    python installer/build.py           full build (needs PyInstaller and Pillow)
"""
import gzip
import hashlib
import io
import os
import platform
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HERE = ROOT / 'installer'
BUILD, DIST = ROOT / 'build', ROOT / 'dist'
TOOLS = BUILD / 'tools'
VERSION = re.search(r"^VERSION = '(.+)'", (ROOT / 'souldown.py').read_text('utf-8'), re.M)[1]

FFMPEG = 'https://github.com/eugeneware/ffmpeg-static/releases/download/b6.1.1/'
DENO = 'https://github.com/denoland/deno/releases/download/v2.9.10/'
APPIMAGETOOL = ('https://github.com/AppImage/appimagetool/releases/download/1.9.1/'
                'appimagetool-x86_64.AppImage',
                'ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0')
RUNTIME = ('https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-x86_64',
           '2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d')

# system -> (ffmpeg name, ffmpeg, ffprobe and licence hashes, Deno name, Deno hash)
PLATFORMS = {
    'linux-x64': (
        'linux-x64',
        'bfe8a8fc511530457b528c48d77b5737527b504a3797a9bc4866aeca69c2dffa',
        '25d9b6ccb05e3d9de9e04e31e2506d8dd7f9f0418981965ac6df12e8d3afd067',
        'e6f01cb10f21032b80e78a1b0bd13d6c387d6f18eed9a37f99ea35d7e3f7bb7a',
        'deno-x86_64-unknown-linux-gnu.zip',
        '8ce63c0f2940d01c56d01c24669876398f2308ace98791f0648e882e09cb2b63'),
    'windows-x64': (
        'win32-x64',
        '8883a3dffbd0a16cf4ef95206ea05283f78908dbfb118f73c83f4951dcc06d77',
        'f309e6223ad89d2fe54bccd420a7709b66fd27540674e92309578ed491a43c8d',
        'd751d40ef8ba97bf46964ae203bf88e7c0027b5459946ac758403c1bb032523f',
        'deno-x86_64-pc-windows-msvc.zip',
        'a450f28de01bcad49005eb4a1963883e871c19a0a1f642292882e5d079f3482d'),
    'darwin-x64': (
        'darwin-x64',
        '929b375c1182d956c51f7ac25e0b2b0411fb01f6f407aa15c9758efeb4242106',
        'd4da574d6e2e197bd259b47d69cf262df9e312af24ad960444f6d806d3d4c186',
        '07bfe0aa59feabb64665dde54683d4bcfa6901d1b9eb70219ee3d6ce5c5b51a2',
        'deno-x86_64-apple-darwin.zip',
        '23cf3f22b41bed39eb3b417f75420125241a6813f82d2e13c582b3d7da54f26c'),
    'darwin-arm64': (
        'darwin-arm64',
        '8923876afa8db5585022d7860ec7e589af192f441c56793971276d450ed3bbfa',
        'd986a8ec7b030899fe66a8a288ed809a3543338705a3ce178cfb85869c5d80be',
        '5995e6d7b7fdb371505351fce50b9d6fd4d051f69d3468ed4dd4cbfc14a5b916',
        'deno-aarch64-apple-darwin.zip',
        'ca251cc3a3e5372d6e3e45fe897f618b85b810996d23397d5c07c2581e7d0b85'),
}
SYSTEM = platform.system().lower()
ARCH = 'arm64' if platform.machine().lower() in ('arm64', 'aarch64') else 'x64'
EXE = '.exe' if SYSTEM == 'windows' else ''


def run(*command, **kwargs):
    print('>', *command, flush=True)
    subprocess.run([str(c) for c in command], check=True, **kwargs)


def fetch(url, sha256):
    print('fetch', url, flush=True)
    data = urllib.request.urlopen(url, timeout=120).read()
    found = hashlib.sha256(data).hexdigest()
    if found != sha256:
        raise SystemExit(f'Checksum mismatch for {url}: {found}')
    return data


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    path.chmod(0o755)


def tools():
    name, ffmpeg, ffprobe, licence, deno, deno_hash = PLATFORMS[f'{SYSTEM}-{ARCH}']
    if (TOOLS / f'deno{EXE}').exists():
        return
    save(TOOLS / f'ffmpeg{EXE}', gzip.decompress(fetch(f'{FFMPEG}ffmpeg-{name}.gz', ffmpeg)))
    save(TOOLS / f'ffprobe{EXE}', gzip.decompress(fetch(f'{FFMPEG}ffprobe-{name}.gz', ffprobe)))
    save(BUILD / 'licenses' / 'ffmpeg-LICENSE.txt',
         gzip.decompress(fetch(f'{FFMPEG}{name}.LICENSE.gz', licence)))
    with zipfile.ZipFile(io.BytesIO(fetch(DENO + deno, deno_hash))) as archive:
        save(TOOLS / f'deno{EXE}', archive.read(f'deno{EXE}'))


def freeze():
    command = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--windowed',
               '--name', 'SoulDown', '--icon', HERE / 'icon.png',
               '--distpath', BUILD / 'app', '--workpath', BUILD / 'work', '--specpath', BUILD,
               '--collect-all', 'yt_dlp_ejs',
               '--add-data', f'{HERE / "icon.png"}{os.pathsep}.',
               '--add-data', f'{ROOT / "LICENSE"}{os.pathsep}licenses',
               '--add-data', f'{BUILD / "licenses" / "ffmpeg-LICENSE.txt"}{os.pathsep}licenses']
    for tool in ('ffmpeg', 'ffprobe', 'deno'):
        command += ['--add-binary', f'{TOOLS / (tool + EXE)}{os.pathsep}bin']
    if SYSTEM == 'darwin':
        command += ['--osx-bundle-identifier', 'io.github.s3rgi09.souldown']
    run(*command, ROOT / 'souldown.py')


def self_test(executable):
    """Run the packaged program and make it convert a file with its own tools."""
    report = BUILD / 'self-test.txt'
    report.unlink(missing_ok=True)
    env = os.environ | {'SOULDOWN_SELF_TEST': str(report)}
    # An empty PATH proves that nothing from this computer is being used.
    env['PATH'] = str(Path(os.environ.get('SYSTEMROOT', '/')) / 'System32') if EXE else ''
    if SYSTEM == 'linux':
        env['QT_QPA_PLATFORM'] = 'offscreen'
    result = subprocess.run([str(executable)], env=env, timeout=120)
    text = report.read_text('utf-8') if report.exists() else 'no report'
    print(text, flush=True)
    if result.returncode or not text.startswith('OK'):
        raise SystemExit(f'Self-test failed ({result.returncode})')


DESKTOP = '''[Desktop Entry]
Type=Application
Name=SoulDown
Comment=Download music and videos from YouTube
Comment[es]=Descarga música y vídeos de YouTube
Exec=souldown
Icon=souldown
Categories=AudioVideo;Audio;Network;
Terminal=false
StartupWMClass=souldown
'''


def linux():
    app = BUILD / 'app' / 'SoulDown'
    self_test(app / 'SoulDown')

    appdir = BUILD / 'SoulDown.AppDir'
    shutil.rmtree(appdir, ignore_errors=True)
    shutil.copytree(app, appdir / 'usr/lib/souldown', symlinks=True)
    (appdir / 'souldown.desktop').write_text(DESKTOP, 'utf-8')
    shutil.copy(HERE / 'icon.png', appdir / 'souldown.png')
    save(appdir / 'AppRun',
         b'#!/bin/sh\nexec "$(dirname "$(readlink -f "$0")")/usr/lib/souldown/SoulDown" "$@"\n')
    save(BUILD / 'appimagetool', fetch(*APPIMAGETOOL))
    save(BUILD / 'runtime', fetch(*RUNTIME))
    run(BUILD / 'appimagetool', '--appimage-extract-and-run', '--no-appstream',
        '--runtime-file', BUILD / 'runtime', appdir,
        DIST / f'SoulDown-{VERSION}-Linux.AppImage', env=os.environ | {'ARCH': 'x86_64'})

    deb = BUILD / 'deb'
    shutil.rmtree(deb, ignore_errors=True)
    shutil.copytree(app, deb / 'opt/souldown', symlinks=True)
    for folder in ('usr/bin', 'usr/share/applications', 'DEBIAN',
                   'usr/share/icons/hicolor/512x512/apps'):
        (deb / folder).mkdir(parents=True)
    (deb / 'usr/bin/souldown').symlink_to('/opt/souldown/SoulDown')
    (deb / 'usr/share/applications/souldown.desktop').write_text(DESKTOP, 'utf-8')
    shutil.copy(HERE / 'icon.png', deb / 'usr/share/icons/hicolor/512x512/apps/souldown.png')
    size = sum(f.stat().st_size for f in deb.rglob('*') if f.is_file() and not f.is_symlink())
    (deb / 'DEBIAN/control').write_text(f'''Package: souldown
Version: {VERSION}
Architecture: amd64
Maintainer: S3RGI09 <S3RGI09@users.noreply.github.com>
Installed-Size: {size // 1024}
Depends: libc6 (>= 2.35), libegl1, libgl1, libfontconfig1, libx11-6, libxcb1
Section: sound
Priority: optional
Homepage: https://github.com/CyberForecast/SoulDown
Description: Download music and videos from YouTube
 Songs, albums and playlists, organized into folders by artist and album.
''', 'utf-8')
    run('chmod', '-R', 'u=rwX,go=rX', deb)
    run('dpkg-deb', '--root-owner-group', '-Zxz', '--build', deb,
        DIST / f'SoulDown-{VERSION}-Linux.deb')


def windows():
    app = BUILD / 'app' / 'SoulDown'
    self_test(app / 'SoulDown.exe')
    from PIL import Image
    Image.open(HERE / 'icon.png').save(BUILD / 'icon.ico', sizes=[(s, s) for s in (16, 32, 48, 256)])
    compiler = shutil.which('iscc') or next(
        str(p) for base in ('ProgramFiles(x86)', 'ProgramFiles')
        for p in Path(os.environ[base]).glob('Inno Setup */ISCC.exe'))
    run(compiler, f'/DVersion={VERSION}', HERE / 'windows.iss')


def darwin():
    app = BUILD / 'app' / 'SoulDown.app'
    run('codesign', '--verify', '--deep', '--strict', app)
    self_test(app / 'Contents/MacOS/SoulDown')
    folder = BUILD / 'dmg'
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir()
    run('ditto', app, folder / 'SoulDown.app')
    (folder / 'Applications').symlink_to('/Applications')
    chip = 'AppleSilicon' if ARCH == 'arm64' else 'Intel'
    run('hdiutil', 'create', '-volname', 'SoulDown', '-srcfolder', folder, '-ov',
        '-format', 'UDZO', DIST / f'SoulDown-{VERSION}-macOS-{chip}.dmg')


if __name__ == '__main__':
    tools()
    if sys.argv[1:] != ['tools']:
        shutil.rmtree(DIST, ignore_errors=True)
        DIST.mkdir()
        freeze()
        {'linux': linux, 'windows': windows, 'darwin': darwin}[SYSTEM]()
        for file in DIST.iterdir():
            print(f'{file.name}  {file.stat().st_size / 1e6:.0f} MB')
