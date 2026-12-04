"""Studio owns profile authoring; Kodi retains only native profile selection."""
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

from test_native_video_source import TREE, body


class NativeEditorRetired(unittest.TestCase):
    def test_only_assignment_action_remains(self):
        root=ET.parse(TREE/'system/settings/settings.xml')
        self.assertIsNone(root.find(".//setting[@id='dvbridge.tonecurves']"))
        self.assertIsNotNone(root.find(".//setting[@id='dvbridge.circuitprofiles']"))
        dialog=(TREE/'xbmc/dialogs/DVPlaybackModes.cpp').read_text(encoding='utf-8')
        for obsolete in ('ShowProcessingProfiles(', 'ShowEditor(', 'CB1ToneCurveEditor.h', '"dvbridge.tonecurves"'):
            self.assertNotIn(obsolete,dialog)
        self.assertIn('ShowCircuitProfiles()',dialog)
        self.assertIn('ShowCurveChoices(',dialog)
        self.assertIn('HandleProcessingRequest(',dialog)
        settings=(TREE/'xbmc/settings/Settings.cpp').read_text(encoding='utf-8')
        self.assertNotIn('"dvbridge.tonecurves"',settings)
        for relative in ('xbmc/dialogs/CB1ToneCurveEditor.h', 'xbmc/dialogs/CB1ToneCurveDraft.h',
                         'xbmc/cores/VideoPlayer/CB1ToneCurvePreview.h'):
            self.assertFalse((TREE/relative).exists(),relative)
        for shared in ('CB1ToneCurveCapture.cpp','CB1ToneCurveRuntime.h','CB1ToneCurveLibrary.h', 'CB1StudioLiveEdit.h'):
            self.assertTrue((TREE/'xbmc/cores/VideoPlayer'/shared).is_file(),shared)

    def test_retired_assets_not_packaged(self):
        assets=Path(__file__).resolve().parents[2]/'projects/Generic/filesystem/usr/share/kodi/media/cb1'
        for name in ('DialogToneCurveEditor.xml','DialogToneCurveComparison.xml','tone-curve-dot.png',
                     'tone-curve-outline.png','tone-curve-preview-outline.png','tone-curve-round.png'):
            self.assertFalse((assets/name).exists(),name)
        self.assertFalse((assets/'curves').exists())
        for name in ('DialogPlaybackModes.xml','DialogPlayerProcessInfo.xml'):
            self.assertTrue((assets/name).is_file(),name)

if __name__=='__main__': unittest.main()
