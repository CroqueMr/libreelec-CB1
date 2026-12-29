"""Run the seek regressions from the Kodi source selected by the build."""
import subprocess
import sys
import unittest

from test_native_video_source import TREE


class SeekPreroll(unittest.TestCase):
    def test_selected_player(self):
        subprocess.run([sys.executable, str(TREE / 'tools/test_seek_preroll.py')], check=True)
