import subprocess
import tempfile
import unittest
from pathlib import Path

import souldown_core as core
from tests.helpers import Server, wait


class Utilities(unittest.TestCase):
    def test_safe_name(self):
        self.assertEqual(core.safe_name('AC/DC: Back?'), 'AC_DC_ Back_')
        self.assertEqual(core.safe_name('...'), 'Unknown')
        self.assertEqual(core.safe_name('CON'), '_CON')
        self.assertNotIn(core.safe_name('../..'), ('', '.', '..'))
        self.assertLessEqual(len(core.safe_name('ñ' * 500).encode()), 150)

    def test_links(self):
        watch = 'https://www.youtube.com/watch?v=x'
        self.assertTrue(core.is_url(watch))
        self.assertFalse(core.is_url('hello'))
        self.assertTrue(core.video_inside_playlist(watch + '&list=PL1'))
        self.assertTrue(core.video_inside_playlist('https://youtu.be/x?list=PL1'))
        self.assertFalse(core.video_inside_playlist(watch))
        self.assertFalse(core.video_inside_playlist('https://www.youtube.com/playlist?list=PL1'))
        self.assertFalse(core.video_inside_playlist(watch + '&list=RDx'))
        self.assertTrue(core.is_mix(watch + '&list=RDx'))

    def test_clean_error(self):
        self.assertEqual(core.clean_error(Exception('\x1b[31mERROR:\x1b[0m [youtube] abc: Private')),
                         'Private')


class TransferTest(unittest.TestCase):
    def hook(self, transfer, fid, status, done, total=None):
        transfer.update({'status': status, 'downloaded_bytes': done, 'total_bytes': total,
                         'info_dict': {'format_id': fid}})

    def test_two_streams_are_one_progress(self):
        t = core.Transfer()
        t.plan([{'format_id': 'v', 'filesize': 900}, {'format_id': 'a', 'filesize': 100}])
        self.hook(t, 'v', 'downloading', 450, 900)
        self.assertAlmostEqual(t.fraction, 0.45)
        self.hook(t, 'v', 'finished', 900, 900)
        self.assertAlmostEqual(t.fraction, 0.9)
        self.hook(t, 'a', 'downloading', 50, 100)
        self.assertAlmostEqual(t.fraction, 0.95)

    def test_never_backwards_and_unknown_size(self):
        t = core.Transfer()
        t.plan([{'format_id': 'v'}])
        self.hook(t, 'v', 'downloading', 50)
        self.assertIsNone(t.fraction)
        self.hook(t, 'v', 'downloading', 50, 100)
        self.hook(t, 'v', 'downloading', 60, 200)
        self.assertEqual(t.fraction, 0.5)


class EngineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = Server()

    @classmethod
    def tearDownClass(cls):
        cls.server.close()

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name)
        self.engine = core.Engine()
        self.addCleanup(self.engine.shutdown)

    def job(self, name='song.mp3', kind=core.AUDIO, ext='mp3', quality='96', **extra):
        return core.Job(self.server.url + name, 'x', kind, ext, quality, **extra)

    def finish(self):
        wait(lambda: not self.engine.running)
        wait(lambda: not list(self.out.glob(core.TEMP_PREFIX + '*')))

    def probe(self, path, what):
        return subprocess.check_output(
            ['ffprobe', '-v', 'error', '-show_entries', what, '-of', 'csv=p=0', path],
            text=True).split()

    def test_every_format_and_quality(self):
        cases = [(core.AUDIO, 'mp3', '96', 'mp3'), (core.AUDIO, 'mp3', '320', 'mp3'),
                 (core.AUDIO, 'm4a', '128', 'aac'), (core.AUDIO, 'opus', '320', 'opus'),
                 (core.VIDEO, 'mp4', '720', 'h264'), (core.VIDEO, 'avi', '360', 'mpeg4')]
        jobs = [self.job('song.mp3' if k == core.AUDIO else 'clip.mp4', k, e, q, album='A/B')
                for k, e, q, _ in cases]
        self.engine.add(jobs)
        self.engine.start(self.out)
        self.finish()
        for job, (_, ext, quality, codec) in zip(jobs, cases):
            with self.subTest(ext=ext, quality=quality):
                self.assertEqual((job.status, job.error), (core.DONE, ''))
                self.assertEqual(job.path.suffix, '.' + ext)
                self.assertEqual(job.path.parent.name, 'A_B')
                self.assertIn(codec, self.probe(job.path, 'stream=codec_name'))
                if ext == 'mp3':
                    self.assertIn(quality + '000', self.probe(job.path, 'stream=bit_rate'))
        self.assertEqual(len({j.path for j in jobs}), len(jobs))    # nothing overwritten

    def test_progress_is_real_and_monotonic(self):
        job = self.job()
        seen = []
        self.engine.add([job])
        self.engine.start(self.out)

        def sample():
            if job.status == core.DOWNLOADING and job.total_bytes:
                download, done, total = job.download, job.done_bytes, job.total_bytes
                seen.append((download, done / total))
            return not self.engine.running
        wait(sample, step=0.001)
        values = [s[0] for s in seen]
        self.assertGreater(len(set(values)), 4)
        self.assertEqual(values, sorted(values))
        for shown, real in seen:
            self.assertAlmostEqual(shown, real, delta=0.2)

    def test_failure_does_not_stop_the_rest_and_can_retry(self):
        bad, good = self.job('missing.mp3'), self.job()
        self.engine.add([bad, good])
        self.engine.start(self.out)
        self.finish()
        self.assertEqual((bad.status, good.status), (core.ERROR, core.DONE))
        self.assertIn('404', bad.error)
        bad.url = good.url
        self.engine.retry(bad)
        self.engine.start(self.out)
        self.finish()
        self.assertEqual(bad.status, core.DONE)

    def test_stop_and_resume(self):
        jobs = [self.job() for _ in range(4)]
        self.engine.add(jobs)
        self.engine.start(self.out)
        wait(lambda: any(j.status == core.DOWNLOADING for j in jobs))
        self.engine.stop()
        self.assertTrue(all(j.status == core.QUEUED for j in jobs))
        self.engine.start(self.out)
        self.finish()
        self.assertTrue(all(j.status == core.DONE for j in jobs), jobs)
        self.assertEqual(len(list(self.out.rglob('*.mp3'))), 4)

    def test_remove_active_and_add_while_running(self):
        first, second = self.job(), self.job()
        self.engine.add([first])
        self.engine.start(self.out)
        wait(lambda: first.status == core.DOWNLOADING)
        self.engine.add([second])
        self.engine.remove(first)
        self.finish()
        self.assertEqual(second.status, core.DONE)
        self.assertEqual(len(list(self.out.rglob('*.mp3'))), 1)

    def test_shutdown_leaves_no_temporary_files(self):
        job = self.job()
        self.engine.add([job])
        self.engine.start(self.out)
        wait(lambda: job.status == core.DOWNLOADING)
        self.engine.shutdown()
        self.assertEqual(list(self.out.iterdir()), [])

    def test_analyze(self):
        jobs, skipped = core.analyze(self.server.url + 'song.mp3', core.AUDIO, 'mp3', '96')
        self.assertEqual((len(jobs), skipped), (1, 0))
        with self.assertRaises(core.SoulDownError):
            core.analyze(self.server.url + 'missing', core.AUDIO, 'mp3', '96')


if __name__ == '__main__':
    unittest.main()
