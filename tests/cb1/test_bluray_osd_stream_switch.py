"""An explicit OSD audio/subtitle pick is recorded even when BD-J navigation
cannot activate it immediately, so the previous selection is not restored."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PATCH_DIR = ROOT / 'projects/Generic/patches/kodi'
TARGET = 'xbmc/cores/VideoPlayer/VideoPlayer.cpp'


class BlurayOsdStreamSwitch(unittest.TestCase):
    def hunks(self):
        matches = list(PATCH_DIR.glob('*bluray-osd-stream-switch.patch'))
        self.assertEqual(len(matches), 1, 'exactly one OSD stream-switch patch')
        text = matches[0].read_text()
        targets = set(re.findall(r'^--- a/(\S+)$', text, re.M))
        self.assertEqual(targets, {TARGET})
        hunks = []
        old, new, started = [], [], False
        for line in text.splitlines():
            if line.startswith('@@'):
                if started and (old or new):
                    hunks.append(('\n'.join(old), '\n'.join(new)))
                old, new, started = [], [], True
            elif not started:
                continue
            elif line.startswith('-'):
                old.append(line[1:])
            elif line.startswith('+'):
                new.append(line[1:])
            elif line.startswith(' '):
                old.append(line[1:])
                new.append(line[1:])
        if started and (old or new):
            hunks.append(('\n'.join(old), '\n'.join(new)))
        self.assertEqual(len(hunks), 2)
        return hunks

    def test_audio_pick_is_recorded_before_the_activation_attempt(self):
        old, new = self.hunks()[0]
        self.assertIn('if (stream && static_cast<CDVDInputStreamBluray&>(*m_pInputStream)', old)
        self.assertIn('if (stream && !IsBluraySecondary(stream))', new)
        recorded = new.index('m_dvd.iSelectedAudioStream = stream->dvdNavId;')
        activated = new.index('.SetActiveAudioStream(stream->dvdNavId);')
        self.assertLess(recorded, activated,
                        'the pick must be recorded before navigation activation is attempted')
        self.assertIn('else if (IsBluraySecondary(stream))', new)
        self.assertIn('secondaryPid = stream->dvdNavId;', new)

    def test_subtitle_pick_is_recorded_before_the_activation_attempt(self):
        old, new = self.hunks()[1]
        self.assertIn('if (stream && bluray.SetActiveSubtitleStream(stream->dvdNavId, visible))', old)
        self.assertIn('if (stream)', new)
        recorded = new.index('m_dvd.iSelectedSPUStream = stream->dvdNavId;')
        activated = new.index('bluray.SetActiveSubtitleStream(stream->dvdNavId, visible);')
        self.assertLess(recorded, activated,
                        'the pick must be recorded before navigation activation is attempted')


if __name__ == '__main__':
    unittest.main()