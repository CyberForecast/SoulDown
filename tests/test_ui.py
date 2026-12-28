import os
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication

import souldown
import souldown_core as core
from tests.helpers import Server

app = QApplication.instance() or QApplication([])
app.setStyle('Fusion')


def pump(condition, timeout=20):
    end = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > end:
            raise AssertionError('timed out')
        app.processEvents()
        time.sleep(0.002)


class WindowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = Server()

    @classmethod
    def tearDownClass(cls):
        cls.server.close()

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name) / 'music'
        self.settings = QSettings(temp.name + '/s.ini', QSettings.Format.IniFormat)
        self.settings.setValue('folder', str(self.out))
        self.window = souldown.MainWindow(settings=self.settings)
        self.window.show()
        self.addCleanup(self.window.engine.shutdown)

    def add(self, name='song.mp3'):
        before = len(self.window.rows)
        self.window.url.setText(self.server.url + name)
        self.window.submit()
        pump(lambda: len(self.window.rows) > before)

    def test_full_cycle(self):
        w = self.window
        self.assertFalse(w.start_button.isEnabled())
        self.add()
        self.assertEqual(w.url.text(), '')
        w.start_button.click()
        bar, shown = w.rows[0].bar, []

        def sample():
            if bar.isVisible() and bar.target[0] is not None:
                shown.append(bar.shown[0])
                self.assertLessEqual(bar.shown[0], bar.target[0] + 1e-9)
            return not w.engine.running
        pump(sample)
        self.assertEqual(shown, sorted(shown))
        self.assertGreater(len(set(shown)), 10)
        pump(lambda: not w.poll.isActive() and not w.total_bar.timer.isActive())
        self.assertEqual(w.total_bar.shown[0], 1.0)
        self.assertEqual(w.rows[0].job.status, core.DONE)
        self.assertFalse(w.rows[0].bar.isVisible())
        w.clear_button.click()
        self.assertEqual((w.rows, w.engine.jobs, w.stack.currentIndex()), ([], [], 0))

    def test_error_retry_and_remove(self):
        w = self.window
        self.add()
        job = w.rows[0].job
        good, job.url = job.url, self.server.url + 'missing.mp3'
        w.start_button.click()
        pump(lambda: not w.poll.isActive())
        self.assertEqual(job.status, core.ERROR)
        job.url = good
        w.rows[0].action.click()
        pump(lambda: job.status == core.DONE)
        w.rows[0].close_.click()
        self.assertEqual(w.rows, [])

    def test_stop_button(self):
        w = self.window
        self.add()
        w.start_button.click()
        pump(lambda: w.rows[0].job.status == core.DOWNLOADING)
        w.start_button.click()
        self.assertEqual(w.rows[0].job.status, core.QUEUED)
        self.assertTrue(w.start_button.isEnabled())
        w.close()
        self.assertEqual(list(self.out.rglob('*')), [])

    def test_invalid_link_and_failed_link(self):
        w = self.window
        w.url.setText('not a link')
        w.submit()
        self.assertTrue(w.notice.isVisible())
        self.assertEqual(w.url.text(), 'not a link')
        w.url.setText(self.server.url + 'missing')
        w.submit()
        pump(lambda: w.reading == 0)
        self.assertEqual(w.notice.property('state'), 'error')
        self.assertFalse(w.reading_bar.isVisible())

    def test_playlist_question(self):
        w, calls = self.window, []
        w.analyze = calls.append
        link = 'https://www.youtube.com/watch?v=x&list=PL1'
        for answer in (True, False, None):
            w.ask_playlist = lambda answer=answer: answer
            w.add_links(link)
        w.add_links('https://www.youtube.com/watch?v=x&list=RDx')
        pump(lambda: len(calls) == 3)
        self.assertEqual([c[0][4] for c in calls], [True, False, False])

    def test_options_are_remembered(self):
        w = self.window
        w.kind_buttons[core.VIDEO].click()
        w.ext.setCurrentIndex(1)
        w.ext.activated.emit(1)
        again = souldown.MainWindow(settings=self.settings)
        self.assertEqual((again.kind(), again.ext.currentData()), (core.VIDEO, 'avi'))


if __name__ == '__main__':
    unittest.main()
