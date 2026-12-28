#!/usr/bin/env python3
"""SoulDown 2.0 - by S3RGI09. Interface; the engine lives in souldown_core.py."""
import math
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path

from PyQt6.QtCore import (QLocale, QPointF, QRectF, QSettings, QStandardPaths, Qt, QTimer, QUrl,
                          pyqtSignal)
from PyQt6.QtGui import QColor, QDesktopServices, QIcon, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (QApplication, QButtonGroup, QComboBox, QFileDialog, QFrame,
                             QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
                             QScrollArea, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget)

import souldown_core as core

VERSION = '2.0'

# In the downloadable version everything lives in one folder, ffmpeg included.
BUNDLE = Path(sys._MEIPASS) if getattr(sys, 'frozen', False) else None
ICON = BUNDLE / 'icon.png' if BUNDLE else Path(__file__).parent / 'installer' / 'icon.png'

SPANISH = {
    'Paste a YouTube link: song, album or playlist':
        'Pega un enlace de YouTube: canción, álbum o lista',
    'Add': 'Añadir', 'Paste link': 'Pegar enlace', 'Audio': 'Audio', 'Video': 'Vídeo',
    'High · 320 kbps': 'Alta · 320 kbps', 'Medium · 128 kbps': 'Media · 128 kbps',
    'Low · 96 kbps': 'Baja · 96 kbps', 'Best available': 'La mejor disponible',
    'Format': 'Formato', 'Quality': 'Calidad',
    'Your queue is empty': 'La cola está vacía',
    'Paste a link above or drop it here.\nAn album or playlist adds all its songs.':
        'Pega un enlace arriba o arrástralo aquí.\nUn álbum o una lista añade todas sus canciones.',
    'Remove finished': 'Quitar terminadas', 'Save to': 'Guardar en', 'Change': 'Cambiar',
    'Open': 'Abrir', 'Download': 'Descargar', 'Stop': 'Detener',
    'Choose where to save': 'Elige dónde guardar',
    '1 item': '1 elemento', '{n} items': '{n} elementos',
    'Waiting': 'En espera', 'Connecting…': 'Conectando…', 'Converting': 'Convirtiendo',
    'Finishing…': 'Terminando…', 'Done': 'Listo', '{a} of {b}': '{a} de {b}',
    '{a} of {b} finished': '{a} de {b} terminadas',
    '{n} failed': '{n} con error', 'All done': 'Todo listo',
    'Remove': 'Quitar', 'Cancel and remove': 'Cancelar y quitar', 'Retry': 'Reintentar',
    'Show in folder': 'Ver en la carpeta',
    'Reading link…': 'Leyendo el enlace…',
    'That is not a valid link. It should start with https://':
        'Eso no es un enlace válido. Debe empezar por https://',
    'There is no link in the clipboard': 'No hay ningún enlace en el portapapeles',
    'Nothing to download at this link': 'No hay nada que descargar en este enlace',
    'Added: {n}': 'Añadidas: {n}', '{n} unavailable, skipped': '{n} no disponibles, omitidas',
    'This song belongs to a playlist': 'Esta canción pertenece a una lista',
    'What do you want to add?': '¿Qué quieres añadir?',
    'Only this one': 'Solo esta', 'The whole playlist': 'La lista completa', 'Cancel': 'Cancelar',
    'Cannot write to that folder. Choose another one.':
        'No se puede escribir en esa carpeta. Elige otra.',
    'ffmpeg is not installed. SoulDown needs it to convert files.':
        'Falta ffmpeg. SoulDown lo necesita para convertir los archivos.',
    'Downloads are still running': 'Hay descargas en curso',
    'If you quit now they will be cancelled.': 'Si sales ahora se cancelarán.',
    'YouTube refused the download. Retry; if it persists, get the latest SoulDown.':
        'YouTube ha rechazado la descarga. Reintenta; si sigue igual, baja el último SoulDown.',
    'Quit': 'Salir', 'Keep downloading': 'Seguir descargando',
    'YouTube refused the download. Retry; if it persists, update yt-dlp.':
        'YouTube ha rechazado la descarga. Reintenta; si sigue igual, actualiza yt-dlp.',
}
USE_SPANISH = QLocale.system().language() == QLocale.Language.Spanish


def tr(text, **values):
    text = SPANISH.get(text, text) if USE_SPANISH else text
    return text.format(**values) if values else text


QUALITY_NAMES = {
    '320': 'High · 320 kbps', '128': 'Medium · 128 kbps', '96': 'Low · 96 kbps',
    'best': 'Best available', '1080': '1080p', '720': '720p', '360': '360p'}

BLUE, GREEN, RED = '#3b9dff', '#3ecf8e', '#ff6b6b'

STYLE = f"""
* {{ font-size: 14px; color: #e9edf3; }}
QWidget#window, QWidget#list, QScrollArea, QMessageBox {{ background: #0b0d11; border: none; }}
QLabel {{ background: transparent; }}
QLabel#brand {{ font-size: 20px; font-weight: 700; }}
QLabel#dim, QLabel#detail {{ color: #97a1b0; }}
QLabel#detail {{ font-size: 12px; }}
QLabel#detail[state="error"], QLabel#notice[state="error"] {{ color: {RED}; }}
QLabel#detail[state="done"] {{ color: {GREEN}; }}
QLabel#notice {{ color: #97a1b0; font-size: 13px; }}
QLabel#emptyTitle {{ font-size: 18px; font-weight: 600; }}
QFrame#row {{ background: #14181f; border-radius: 10px; }}
QLineEdit {{ background: #14181f; border: 1px solid #2a313d; border-radius: 10px;
    padding: 0 14px; min-height: 44px; selection-background-color: {BLUE}; }}
QLineEdit:focus {{ border-color: {BLUE}; }}
QPushButton {{ background: #1d232d; border: 1px solid transparent; border-radius: 8px;
    padding: 0 14px; min-height: 34px; }}
QPushButton:hover {{ background: #28303d; }}
QPushButton:focus {{ border-color: {BLUE}; }}
QPushButton:disabled {{ color: #5d6675; background: #14181f; }}
QPushButton:checked {{ background: #1c3b5c; color: #ffffff; }}
QPushButton#primary {{ background: {BLUE}; color: #04101d; font-weight: 600; border-radius: 10px;
    min-height: 44px; min-width: 120px; }}
QPushButton#primary:hover {{ background: #62b1ff; }}
QPushButton#primary:focus {{ border-color: #ffffff; }}
QPushButton#primary:disabled {{ background: #1d232d; color: #5d6675; }}
QPushButton#primary[stop="true"] {{ background: #1d232d; color: #e9edf3; }}
QPushButton#primary[stop="true"]:hover {{ background: #28303d; }}
QPushButton#icon {{ background: transparent; padding: 0; min-height: 32px; font-size: 16px;
    color: #97a1b0; }}
QPushButton#icon:hover {{ background: #28303d; color: #ffffff; }}
QPushButton#icon:focus, QPushButton#link:focus {{ border-color: {BLUE}; }}
QPushButton#link {{ background: transparent; color: {BLUE}; padding: 0 6px; min-height: 28px; }}
QPushButton#link:hover {{ color: #8cc6ff; }}
QComboBox {{ background: #1d232d; border: 1px solid transparent; border-radius: 8px;
    padding: 0 12px; min-height: 34px; }}
QComboBox:hover {{ background: #28303d; }}
QComboBox:focus {{ border-color: {BLUE}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: #1d232d; border: 1px solid #2a313d; outline: 0;
    selection-background-color: #1c3b5c; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: #2a313d; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QToolTip {{ background: #1d232d; color: #e9edf3; border: 1px solid #2a313d; padding: 4px; }}
"""


def human_size(n):
    for unit in ('B', 'KB', 'MB'):
        if n < 1000:
            break
        n /= 1000
    else:
        unit = 'GB'
    return QLocale.system().toString(float(n), 'f', 0 if unit in ('B', 'KB') else 1) + ' ' + unit


def human_time(seconds):
    minutes, s = divmod(int(seconds), 60)
    hours, m = divmod(minutes, 60)
    return f'{hours}:{m:02}:{s:02}' if hours else f'{m}:{s:02}'


def set_state(widget, name, value):
    if widget.property(name) != value:
        widget.setProperty(name, value)
        widget.style().unpolish(widget)
        widget.style().polish(widget)


class ElidedLabel(QLabel):
    """Single-line label that shortens long text with an ellipsis."""

    def __init__(self, name=''):
        super().__init__()
        self.setObjectName(name)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.full = ''

    def set_text(self, text, tooltip=''):
        self.full = ' '.join(text.split())
        # Tooltips guess rich text; titles come from the web, so escape them.
        tip = (tooltip or self.full).replace('&', '&amp;').replace('<', '&lt;')
        self.setToolTip(f'<span>{tip}</span>' if tip else '')
        self.elide()

    def elide(self):
        self.setText(self.fontMetrics().elidedText(
            self.full, Qt.TextElideMode.ElideRight, self.width()))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.elide()


class ComboBox(QComboBox):
    """Combo box with a small chevron (style sheets remove the native arrow)."""

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor('#97a1b0'), 1.6))
        x, y = self.width() - 17, self.height() / 2
        painter.drawPolyline([QPointF(x - 4, y - 2), QPointF(x, y + 2), QPointF(x + 4, y - 2)])


class FlowBar(QWidget):
    """Progress bar that glides towards the real value and never passes it.

    Blue is data received; green, drawn on top, is conversion. A value of None
    means "working, but not measurable" and shows a moving segment instead.
    """
    SMOOTHING = 0.12     # seconds; ~95% of any jump is covered in 0.36 s

    def __init__(self, height=6):
        super().__init__()
        self.setFixedHeight(height)
        self.target = [0.0, 0.0]
        self.shown = [0.0, 0.0]
        self.last = time.monotonic()
        self.timer = QTimer(self, interval=16, timerType=Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.advance)

    def set_values(self, first, second=0.0):
        new = [first, second]
        for i, value in enumerate(new):
            # Going back only happens on a restart: jump instead of gliding.
            if value is not None and value < self.shown[i]:
                self.shown[i] = value
        if new != self.target:
            self.target = new
            self.update()
        self.wake()

    def moving(self):
        return any(t is None or abs(t - s) > 0.0005 for t, s in zip(self.target, self.shown))

    def wake(self):
        if self.isVisible() and self.moving() and not self.timer.isActive():
            self.last = time.monotonic()
            self.timer.start()

    def advance(self):
        now = time.monotonic()
        step = 1 - math.exp(-(now - self.last) / self.SMOOTHING)
        self.last = now
        for i, target in enumerate(self.target):
            if target is not None:
                self.shown[i] += (target - self.shown[i]) * step
        if not self.moving():
            self.shown = list(self.target)
            self.timer.stop()
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        self.wake()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.timer.stop()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width, height = self.width(), self.height()
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(0, 0, width, height), height / 2, height / 2)
        painter.setClipPath(shape)
        painter.fillRect(self.rect(), QColor('#262d39'))
        for target, shown, color in zip(self.target, self.shown, (BLUE, GREEN)):
            if target is None:
                span = width * 0.25
                x = (time.monotonic() / 1.4 % 1) * (width + span) - span
                painter.fillRect(QRectF(x, 0, span, height), QColor(color))
            elif shown > 0:
                painter.fillRect(QRectF(0, 0, width * shown, height), QColor(color))


class Row(QFrame):
    """One song or video of the queue."""

    def __init__(self, job, window):
        super().__init__()
        self.job, self.window_ = job, window
        self.rev = None
        self.setObjectName('row')
        self.setFixedHeight(72)
        self.title, self.detail = ElidedLabel(), ElidedLabel('detail')
        self.bar = FlowBar()
        self.action = self.icon_button('', self.run_action)
        self.close_ = self.icon_button('✕', lambda: window.remove(self))

        texts = QVBoxLayout()
        texts.setSpacing(3)
        texts.addStretch(1)
        texts.addWidget(self.title)
        texts.addWidget(self.detail)
        texts.addWidget(self.bar)
        texts.addStretch(1)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 8, 8, 8)
        layout.setSpacing(4)
        layout.addLayout(texts, 1)
        layout.addSpacing(8)
        layout.addWidget(self.action)
        layout.addWidget(self.close_)
        self.refresh()

    def icon_button(self, text, slot):
        button = QPushButton(text)
        button.setObjectName('icon')
        button.setFixedWidth(34)
        button.clicked.connect(slot)
        return button

    def run_action(self):
        if self.job.status == core.ERROR:
            self.window_.retry(self.job)
        elif self.job.path:
            self.window_.open_folder(self.job.path.parent)

    def refresh(self):
        job = self.job
        if job.rev == self.rev:
            return
        self.rev = job.rev
        status = job.status
        self.title.set_text(job.title)
        self.detail.set_text(self.describe(), job.error)
        set_state(self.detail, 'state', status if status in (core.DONE, core.ERROR) else '')
        self.bar.setVisible(status in core.ACTIVE)
        if status == core.STARTING:
            self.bar.set_values(None)
        else:
            self.bar.set_values(job.download, job.convert)
        self.action.setVisible(status in (core.DONE, core.ERROR))
        retry = status == core.ERROR
        self.action.setText('↻' if retry else '↗')
        for button, name in ((self.action, tr('Retry') if retry else tr('Show in folder')),
                             (self.close_, tr('Cancel and remove') if status in core.ACTIVE
                              else tr('Remove'))):
            button.setToolTip(name)
            button.setAccessibleName(name)

    def describe(self):
        job = self.job
        if job.status == core.ERROR:
            if '403' in job.error and BUNDLE:
                return tr('YouTube refused the download. Retry; if it persists, '
                          'get the latest SoulDown.')
            if '403' in job.error:
                return tr('YouTube refused the download. Retry; if it persists, update yt-dlp.')
            return job.error
        if job.status == core.STARTING:
            return tr('Connecting…')
        if job.status == core.CONVERTING:
            if job.convert is None or job.convert >= 1:
                return tr('Finishing…')
            return f"{tr('Converting')} · {int(job.convert * 100)} %"
        if job.status == core.DOWNLOADING:
            if job.total_bytes:
                parts = [f'{int((job.download or 0) * 100)} %',
                         tr('{a} of {b}', a=human_size(job.done_bytes),
                            b=human_size(job.total_bytes))]
            else:
                parts = [human_size(job.done_bytes)]
            if job.speed:
                parts.append(human_size(job.speed) + '/s')
            return ' · '.join(parts)
        quality = {'best': ''}.get(job.quality, job.quality + (
            ' kbps' if job.kind == core.AUDIO else 'p'))
        parts = [tr('Done') if job.status == core.DONE else '', job.artist,
                 human_time(job.duration) if job.duration else '',
                 f'{job.ext.upper()} {quality}'.strip()]
        return ' · '.join(p for p in parts if p)


class MainWindow(QWidget):
    analyzed = pyqtSignal(list, int, str)

    def __init__(self, engine=None, settings=None):
        super().__init__()
        self.engine = engine or core.Engine()
        self.settings = settings or QSettings('S3RGI09', 'SoulDown')
        self.rows = []
        self.reading = 0
        self.setObjectName('window')
        self.setWindowTitle('SoulDown')
        self.setStyleSheet(STYLE)
        self.setAcceptDrops(True)
        self.setMinimumSize(560, 460)
        self.resize(780, 640)
        music = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.MusicLocation)
        self.folder = Path(self.settings.value('folder') or music or Path.home())
        self.build()
        self.analyzed.connect(self.on_analyzed)
        # The engine is read at a fixed pace; FlowBar fills the gaps at 60 fps.
        self.poll = QTimer(self, interval=50)
        self.poll.timeout.connect(self.refresh)
        self.refresh()
        self.url.setFocus()

    # -- construction

    def button(self, text, slot, name=''):
        button = QPushButton(text)
        button.setObjectName(name)
        button.clicked.connect(lambda: slot())
        return button

    def build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(12)

        brand = QLabel('SoulDown')
        brand.setObjectName('brand')
        root.addWidget(brand)

        self.url = QLineEdit()
        self.url.setPlaceholderText(tr('Paste a YouTube link: song, album or playlist'))
        self.url.setAccessibleName(self.url.placeholderText())
        self.url.returnPressed.connect(self.submit)
        self.url.textChanged.connect(self.update_add_button)
        self.add_button = self.button('', self.submit, 'primary')
        line = QHBoxLayout()
        line.setSpacing(8)
        line.addWidget(self.url, 1)
        line.addWidget(self.add_button)
        root.addLayout(line)

        self.kind_group = QButtonGroup(self)
        options = QHBoxLayout()
        options.setSpacing(8)
        self.kind_buttons = {}
        for kind, text in ((core.AUDIO, 'Audio'), (core.VIDEO, 'Video')):
            button = QPushButton(tr(text))
            button.setCheckable(True)
            self.kind_group.addButton(button)
            self.kind_buttons[kind] = button
            options.addWidget(button)
        self.ext, self.quality = ComboBox(), ComboBox()
        self.ext.setAccessibleName(tr('Format'))
        self.ext.setToolTip(tr('Format'))
        self.quality.setAccessibleName(tr('Quality'))
        self.quality.setToolTip(tr('Quality'))
        self.quality.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        options.addSpacing(8)
        options.addWidget(self.ext)
        options.addWidget(self.quality)
        options.addStretch(1)
        root.addLayout(options)
        kind = self.settings.value('kind')
        self.kind_buttons.get(kind, self.kind_buttons[core.AUDIO]).setChecked(True)
        self.fill_options()
        self.kind_group.buttonClicked.connect(lambda _: self.fill_options())
        self.ext.activated.connect(lambda _: self.save_options())
        self.quality.activated.connect(lambda _: self.save_options())

        self.reading_bar = FlowBar(3)
        self.reading_bar.set_values(None)
        self.reading_bar.hide()
        root.addWidget(self.reading_bar)
        self.notice = QLabel()
        self.notice.setObjectName('notice')
        self.notice.setTextFormat(Qt.TextFormat.PlainText)
        self.notice.setWordWrap(True)
        self.notice.hide()
        root.addWidget(self.notice)

        header = QHBoxLayout()
        self.count = QLabel()
        self.count.setObjectName('dim')
        self.clear_button = self.button(tr('Remove finished'), self.clear_done, 'link')
        header.addWidget(self.count)
        header.addStretch(1)
        header.addWidget(self.clear_button)
        self.header = QWidget()
        self.header.setFixedHeight(30)
        header.setContentsMargins(0, 0, 0, 0)
        self.header.setLayout(header)
        root.addWidget(self.header)

        self.list = QWidget()
        self.list.setObjectName('list')
        self.list_layout = QVBoxLayout(self.list)
        self.list_layout.setContentsMargins(0, 0, 4, 0)
        self.list_layout.setSpacing(6)
        self.list_layout.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(self.list)
        empty = QWidget()
        empty_layout = QVBoxLayout(empty)
        title = QLabel(tr('Your queue is empty'))
        title.setObjectName('emptyTitle')
        help_ = QLabel(tr('Paste a link above or drop it here.\n'
                          'An album or playlist adds all its songs.'))
        help_.setObjectName('dim')
        empty_layout.addStretch(1)
        for label in (title, help_):
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty_layout.addWidget(label)
        empty_layout.addStretch(1)
        self.stack = QStackedWidget()
        self.stack.addWidget(empty)
        self.stack.addWidget(scroll)
        root.addWidget(self.stack, 1)

        where = QHBoxLayout()
        label = QLabel(tr('Save to'))
        label.setObjectName('dim')
        self.folder_label = ElidedLabel()
        where.addWidget(label)
        where.addWidget(self.folder_label, 1)
        self.change_button = self.button(tr('Change'), self.choose_folder, 'link')
        where.addWidget(self.change_button)
        where.addWidget(self.button(tr('Open'), lambda: self.open_folder(self.folder), 'link'))
        root.addLayout(where)
        self.show_folder()

        self.total_bar = FlowBar(8)
        self.total_label = ElidedLabel('dim')
        self.start_button = self.button('', self.toggle, 'primary')
        total = QVBoxLayout()
        total.setSpacing(8)
        total.addStretch(1)
        total.addWidget(self.total_label)
        total.addWidget(self.total_bar)
        total.addStretch(1)
        bottom = QHBoxLayout()
        bottom.setSpacing(16)
        bottom.addLayout(total, 1)
        bottom.addWidget(self.start_button)
        root.addLayout(bottom)
        self.update_add_button()

    # -- options

    def kind(self):
        return core.VIDEO if self.kind_buttons[core.VIDEO].isChecked() else core.AUDIO

    def fill_options(self):
        kind = self.kind()
        for combo, key, values in ((self.ext, 'ext', core.FORMATS[kind]),
                                   (self.quality, 'quality', core.QUALITIES[kind])):
            combo.clear()
            for value in values:
                text = value.upper() if key == 'ext' else tr(QUALITY_NAMES[value])
                combo.addItem(text, value)
            combo.setCurrentIndex(max(0, combo.findData(self.settings.value(f'{kind}/{key}'))))
        self.settings.setValue('kind', kind)

    def save_options(self):
        kind = self.kind()
        self.settings.setValue(f'{kind}/ext', self.ext.currentData())
        self.settings.setValue(f'{kind}/quality', self.quality.currentData())

    def show_folder(self):
        self.folder_label.set_text(str(self.folder))

    def choose_folder(self):
        chosen = QFileDialog.getExistingDirectory(
            self, tr('Choose where to save'), str(self.folder))
        if chosen:
            self.folder = Path(chosen)
            self.settings.setValue('folder', chosen)
            self.show_folder()
        return bool(chosen)

    def open_folder(self, folder):
        while not folder.exists() and folder != folder.parent:
            folder = folder.parent
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    # -- adding links

    def say(self, text, error=False):
        self.notice.setText(text)
        self.notice.setVisible(bool(text))
        set_state(self.notice, 'state', 'error' if error else '')

    def update_add_button(self):
        self.add_button.setText(tr('Add') if self.url.text().strip() else tr('Paste link'))

    def submit(self):
        text = self.url.text().strip()
        if not text:
            text = QApplication.clipboard().text().strip()
            if not any(core.is_url(word) for word in text.split()):
                self.say(tr('There is no link in the clipboard'), True)
                return
        if self.add_links(text):
            self.url.clear()

    def add_links(self, text):
        links = [word for word in text.split() if core.is_url(word)]
        if not links:
            self.say(tr('That is not a valid link. It should start with https://'), True)
            return False
        requests = []
        for link in dict.fromkeys(links):
            whole = not core.is_mix(link)
            if core.video_inside_playlist(link):
                whole = self.ask_playlist()
                if whole is None:
                    continue
            requests.append((link, self.kind(), self.ext.currentData(),
                             self.quality.currentData(), whole))
        if requests:
            self.reading += 1
            self.say(tr('Reading link…'))
            self.reading_bar.show()
            threading.Thread(target=self.analyze, args=(requests,), daemon=True).start()
        return bool(requests)

    def ask_playlist(self):
        """True: whole playlist, False: only the song, None: cancelled."""
        box = QMessageBox(self)
        box.setWindowTitle('SoulDown')
        box.setText(tr('This song belongs to a playlist'))
        box.setInformativeText(tr('What do you want to add?'))
        one = box.addButton(tr('Only this one'), QMessageBox.ButtonRole.AcceptRole)
        whole = box.addButton(tr('The whole playlist'), QMessageBox.ButtonRole.AcceptRole)
        box.setEscapeButton(box.addButton(tr('Cancel'), QMessageBox.ButtonRole.RejectRole))
        box.setDefaultButton(one)
        box.exec()
        return {one: False, whole: True}.get(box.clickedButton())

    def analyze(self, requests):
        jobs, skipped, error = [], 0, ''
        for request in requests:
            try:
                found, missing = core.analyze(*request)
                jobs += found
                skipped += missing
            except Exception as exc:
                error = str(exc) or type(exc).__name__
        try:
            self.analyzed.emit(jobs, skipped, error)
        except RuntimeError:
            pass    # the window was closed meanwhile

    def on_analyzed(self, jobs, skipped, error):
        self.reading -= 1
        self.reading_bar.setVisible(self.reading > 0)
        self.engine.add(jobs)
        for job in jobs:
            row = Row(job, self)
            self.rows.append(row)
            self.list_layout.insertWidget(self.list_layout.count() - 1, row)
        parts = [tr('Added: {n}', n=len(jobs))] if len(jobs) > 1 else []
        if skipped:
            parts.append(tr('{n} unavailable, skipped', n=skipped))
        if error:
            parts.append(error)
        elif not jobs and not skipped:
            parts.append(tr('Nothing to download at this link'))
        self.say(' · '.join(parts) or (tr('Reading link…') if self.reading else ''),
                 bool(error) or not jobs)
        self.refresh()

    def dragEnterEvent(self, event):
        if event.mimeData().hasText() or event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        mime = event.mimeData()
        text = ' '.join(u.toString() for u in mime.urls()) if mime.hasUrls() else mime.text()
        event.acceptProposedAction()
        # Let the drag finish first: adding may open a dialog.
        QTimer.singleShot(0, lambda: self.add_links(text))

    # -- queue

    def drop_row(self, row):
        self.rows.remove(row)
        self.list_layout.removeWidget(row)
        row.hide()
        row.deleteLater()

    def remove(self, row):
        self.engine.remove(row.job)
        self.drop_row(row)
        self.refresh()

    def retry(self, job):
        self.engine.retry(job)
        if self.engine.running:
            self.refresh()
        else:
            self.start()

    def clear_done(self):
        self.engine.clear_done()
        kept = set(self.engine.jobs)
        for row in [r for r in self.rows if r.job not in kept]:
            self.drop_row(row)
        self.refresh()

    def toggle(self):
        if self.engine.running:
            self.engine.stop()
            self.refresh()
        else:
            self.start()

    def start(self):
        if not (shutil.which('ffmpeg') and shutil.which('ffprobe')):
            self.say(tr('ffmpeg is not installed. SoulDown needs it to convert files.'), True)
            return
        try:
            self.engine.start(self.folder)
            self.say('')
        except OSError:
            self.say(tr('Cannot write to that folder. Choose another one.'), True)
        self.refresh()

    def refresh(self):
        running = self.engine.running       # read first: the last change is never missed
        for row in self.rows:
            row.refresh()
        fraction, finished, total, speed = self.engine.overall()
        failed = sum(row.job.status == core.ERROR for row in self.rows)
        pending = any(row.job.status == core.QUEUED for row in self.rows)
        self.stack.setCurrentIndex(1 if self.rows else 0)
        self.header.setVisible(bool(self.rows))
        self.count.setText(tr('1 item') if total == 1 else tr('{n} items', n=total))
        self.clear_button.setVisible(any(r.job.status == core.DONE for r in self.rows))
        self.total_bar.set_values(fraction)
        if total and finished == total and not failed:
            text = tr('All done')
        elif running or finished:
            text = f'{int(fraction * 100)} % · ' + tr('{a} of {b} finished', a=finished - failed, b=total)
            if failed:
                text += ' · ' + tr('{n} failed', n=failed)
            if speed:
                text += f' · {human_size(speed)}/s'
        else:
            text = ''
        self.total_label.set_text(text)
        self.total_bar.setVisible(bool(text))
        self.start_button.setText(tr('Stop') if running else tr('Download'))
        self.start_button.setEnabled(running or pending)
        set_state(self.start_button, 'stop', running)
        self.change_button.setEnabled(not running)
        if running and not self.poll.isActive():
            self.poll.start()
        elif not running:
            self.poll.stop()

    def closeEvent(self, event):
        if self.engine.running:
            box = QMessageBox(self)
            box.setWindowTitle('SoulDown')
            box.setText(tr('Downloads are still running'))
            box.setInformativeText(tr('If you quit now they will be cancelled.'))
            quit_ = box.addButton(tr('Quit'), QMessageBox.ButtonRole.DestructiveRole)
            stay = box.addButton(tr('Keep downloading'), QMessageBox.ButtonRole.RejectRole)
            box.setDefaultButton(stay)
            box.setEscapeButton(stay)
            box.exec()
            if box.clickedButton() is not quit_:
                event.ignore()
                return
        self.hide()
        self.engine.shutdown()
        event.accept()


def use_bundle():
    """Make the packaged ffmpeg and Deno the ones that the program finds."""
    os.environ['PATH'] = str(BUNDLE / 'bin') + os.pathsep + os.environ.get('PATH', '')
    if sys.platform.startswith('linux'):
        # Other programs (the file manager) must not load our libraries.
        original = os.environ.pop('LD_LIBRARY_PATH_ORIG', None)
        os.environ.pop('LD_LIBRARY_PATH', None)
        if original:
            os.environ['LD_LIBRARY_PATH'] = original


def self_test(report):
    """Check a packaged build from the inside (see installer/build.py)."""
    try:
        for tool in ('ffmpeg', 'ffprobe', 'deno'):
            assert Path(shutil.which(tool)).parent == BUNDLE / 'bin', tool
        script = subprocess.run(['deno', 'eval', 'console.log(6 * 7)'], capture_output=True,
                                text=True, check=True, creationflags=core.NO_WINDOW)
        assert script.stdout.strip() == '42', script.stdout
        import yt_dlp_ejs
        with core.yt_dlp.YoutubeDL(core.base_options()) as ydl:
            assert ydl.urlopen('https://www.youtube.com/robots.txt').status == 200
        meta = {'title': 'T', 'artist': 'A', 'album': 'B', 'track': 1}
        with tempfile.TemporaryDirectory() as temp:
            for ext in core.FORMATS[core.AUDIO]:
                path = Path(temp) / f'test.{ext}'
                core.run_ffmpeg(['-f', 'lavfi', '-i', 'sine=duration=1',
                                 *core.audio_args(ext, '320', ''), path], core.Attempt())
                core.write_tags(path, ext, meta, b'x')
            settings = QSettings(temp + '/s.ini', QSettings.Format.IniFormat)
            window = MainWindow(settings=settings)
            window.show()
            QApplication.processEvents()
            assert not window.grab().isNull() and not QIcon(str(ICON)).isNull()
            window.close()
        text = (f'OK SoulDown {VERSION}, yt-dlp {core.yt_dlp.version.__version__}, '
                f'yt-dlp-ejs {yt_dlp_ejs.version}')
    except Exception:
        text = 'FAILED\n' + traceback.format_exc()
    Path(report).write_text(text, encoding='utf-8')
    return 0 if text.startswith('OK') else 1


def main():
    if BUNDLE:
        use_bundle()
    app = QApplication(sys.argv)
    app.setApplicationName('SoulDown')
    app.setApplicationVersion(VERSION)
    app.setDesktopFileName('souldown')
    app.setStyle('Fusion')
    app.setWindowIcon(QIcon(str(ICON)))
    if BUNDLE and os.environ.get('SOULDOWN_SELF_TEST'):
        return self_test(os.environ['SOULDOWN_SELF_TEST'])
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
