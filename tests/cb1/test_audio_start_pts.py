"""Verify CVideoPlayerAudio preserves interpolated start PTS (xbmc/xbmc#30850, #31007)."""
import os
from pathlib import Path
import re
import unittest

if not os.environ.get('KODI_NATIVE_SOURCE_TREE'):
    raise unittest.SkipTest('Set KODI_NATIVE_SOURCE_TREE to the patched Kodi tree')
TREE = Path(os.environ['KODI_NATIVE_SOURCE_TREE'])


class AudioStartPts(unittest.TestCase):
    def setUp(self):
        self.header = (TREE / 'xbmc/cores/VideoPlayer/VideoPlayerAudio.h').read_text()
        self.source = (TREE / 'xbmc/cores/VideoPlayer/VideoPlayerAudio.cpp').read_text()

    def test_has_audio_timestamp_member_declared(self):
        self.assertIn('bool m_hasAudioTimestamp{false};', self.header)

    def test_has_audio_timestamp_reset_and_set(self):
        self.assertEqual(self.source.count('m_hasAudioTimestamp = false;'), 5)
        self.assertRegex(
            self.source,
            r'm_audioClock = audioframe\.pts;\s*\n\s*m_hasAudioTimestamp = true;')

    def test_player_started_uses_interpolated_pts(self):
        self.assertRegex(
            self.source,
            r'msg\.timestamp\s*=\s*\n?\s*\(audioframe\.hasTimestamp \|\| m_hasAudioTimestamp\) \? audioframe\.pts : DVD_NOPTS_VALUE;')
        self.assertNotIn(
            'msg.timestamp = audioframe.hasTimestamp ? audioframe.pts : DVD_NOPTS_VALUE;',
            self.source)


if __name__ == '__main__':
    unittest.main()
