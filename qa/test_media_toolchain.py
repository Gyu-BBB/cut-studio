from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import launcher_preflight
import media_toolchain


class PreparedToolchainTests(unittest.TestCase):
    def test_requires_both_in_same_directory_with_no_reuse(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for name in ('ffmpeg','ffprobe'):
                tool=root/name
                tool.touch()
                tool.chmod(0o700)
            self.assertEqual(media_toolchain.pair(str(root)),tuple(str(root.resolve()/name) for name in ('ffmpeg','ffprobe')))
            (root/'ffprobe').unlink()
            with patch.dict('os.environ',{media_toolchain.ENV_KEY:d}),patch('shutil.which', side_effect=AssertionError('must not search')):
                notes=[]
                self.assertFalse(launcher_preflight.evaluate(report=notes.append))
                self.assertTrue(any('대체하지 않았어요' in note for note in notes))
            (root/'ffprobe').symlink_to('/bin/zsh')
            with self.assertRaises(ValueError):media_toolchain.pair(d)

    def test_unsupported_path_and_nonexecutables(self):
        with self.assertRaises(ValueError):media_toolchain.pair('.')
        with tempfile.TemporaryDirectory() as d:
            for name in ('ffmpeg','ffprobe'):(Path(d)/name).touch()
            with self.assertRaises(ValueError):media_toolchain.pair(d)
