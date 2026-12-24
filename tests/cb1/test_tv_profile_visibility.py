"""Validate the shared native TV profile entry and separate SDR target."""
import os
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET


@unittest.skipUnless(os.environ.get('KODI_NATIVE_SOURCE_TREE'), 'Set patched Kodi source tree')
class TVProfileVisibilityTests(unittest.TestCase):
    def test_shared_profile_is_always_available_and_ll_dv_defaults_to_edid(self):
        kodi = Path(os.environ['KODI_NATIVE_SOURCE_TREE'])
        tree = ET.parse(kodi / 'system/settings/settings.xml')
        settings = {s.get('id'): s for s in tree.iter('setting')}
        self.assertIsNone(settings['dvbridge.configureprofile'].find('dependencies'))
        self.assertEqual(settings['dvbridge.displaytargetlldv'].findtext('default'), 'false')
        for field in ('tvpeak', 'tvgamut', 'expertpeak', 'expertblack', 'expertblackcustom',
                      'expertgamut', 'displaytargetpeak', 'displaytargetblack', 'displaytargetgamut'):
            self.assertEqual(settings[f'dvbridge.{field}'].findtext('visible'), 'false')
        self.assertIsNotNone(settings['dvbridge.sdrpeak'].find('dependencies'))
        self.assertIsNotNone(settings['dvbridge.sdrblack'].find('dependencies'))
        owner = (kodi / 'xbmc/dialogs/DVPlaybackModes.cpp').read_text()
        self.assertIn('ShowDisplayTarget(*dialog, snapshot);', owner)
        self.assertNotIn('ConfigureProfile()', owner)
        self.assertNotIn('{"targets","dvbridge.tvpeak"', owner)


if __name__ == '__main__':
    unittest.main()
