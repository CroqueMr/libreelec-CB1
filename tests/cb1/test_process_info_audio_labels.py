"""Check the compact panel consumes native source/output information."""
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET
from test_native_video_source import TREE
from localization_helpers import english_panel

PANEL = Path(__file__).resolve().parents[2] / 'projects/Generic/filesystem/usr/share/kodi/media/cb1/IncludesDVProcessInfo.xml'


class AudioLabelsTests(unittest.TestCase):
    def setUp(self):
        self.panel = english_panel(PANEL, TREE)
        # Source audio sits in the Input column, Kodi's audio output in the Output column.
        self.audio = [self.panel.find('./include[@name="'+name+'"]/definition')
                      for name in ('DVInputFields', 'DVOutputFields')]

    def test_source_and_output_have_distinct_native_labels(self):
        rows = {r.find('./param[@name="value"]').get('value'): r
                for column in self.audio for r in column.findall('./include[@content="DVInfoRow"]')}
        # Source channels and format share the Format row; both guard it.
        audio_format = ET.tostring(self.panel.find('./variable[@name="DVAudioFormat"]'), encoding='unicode')
        format_row = rows['$VAR[DVAudioFormat]'].find('./param[@name="visible"]').get('value')
        for name in ('audiosourceformat', 'audiosourcechannels'):
            self.assertIn('$INFO[Player.Process('+name+')]', audio_format)
            self.assertIn('!String.IsEmpty(Player.Process('+name+'))', format_row)
        transport = '$INFO[Player.Process(audiooutputtransport)]$INFO[Player.Process(audiooutputcodec), · ]'
        self.assertIn(transport, rows)
        self.assertEqual(rows[transport].find('./param[@name="visible"]').get('value'),
                         '!String.IsEmpty(Player.Process(audiooutputtransport))')
        self.assertNotIn('$INFO[Player.Process(audiooutputcodec)]', rows)
        for name in ('audiosourcetitle', 'audiobedobjects',
                     'audiodialnorminfo',
                     'audiosourcebitrate', 'audiooutputdata', 'audiooutputchannels'):
            value = '$INFO[Player.Process('+name+')]'
            self.assertIn(value, rows)
            self.assertIn('!String.IsEmpty(Player.Process('+name+'))',
                          rows[value].find('./param[@name="visible"]').get('value'))
        self.assertNotIn('DVAudioChannels', PANEL.read_text())
        self.assertNotIn('Player.Passthrough', PANEL.read_text())
        video = {r.find('./param[@name="value"]').get('value'): r for r in
                 self.panel.findall('./include[@name="DVOutputFields"]/definition/include[@content="DVInfoRow"]')}
        self.assertNotIn('$VAR[DVSubtitleLanguage]',video)

    def test_formats_are_in_headings_without_duplicate_time_rows(self):
        headings = {h.find('./param[@name="title"]').get('value'): h
                    for h in self.panel.findall('.//include[@content="DVColumnHeading"]')}
        self.assertEqual(headings['Input'].find('./param[@name="primary"]').get('value'), '$VAR[DVSourceFormat]')
        self.assertEqual(headings['Input'].find('./param[@name="secondary"]').get('value'), '$VAR[DVInputAudio]')
        self.assertEqual(headings['Output'].find('./param[@name="secondary"]').get('value'), '$VAR[DVOutputAudio]')
        self.assertIn('$INFO[Player.Process(audiosourcetitle)]',
                      ET.tostring(self.panel.find('./variable[@name="DVInputAudio"]'), encoding='unicode'))
        self.assertIn('$INFO[Player.Process(audiooutputtransport)]',
                      ET.tostring(self.panel.find('./variable[@name="DVOutputAudio"]'), encoding='unicode'))
        labels = [p.get('value') for p in self.panel.findall('.//include[@content="DVInfoRow"]/param[@name="label"]')]
        self.assertNotIn('Playback time', labels)
        self.assertNotIn('Source codec', labels)
        self.assertNotIn('$VAR[DVSourceFormat]', [p.get('value') for p in
                         self.panel.findall('.//include[@content="DVInfoRow"]/param[@name="value"]')])
        self.assertIn('$INFO[Player.Process(audiobedobjectslabel)]', labels)

    def test_analyzer_is_a_view_of_player_info(self):
        controls = self.panel.find('./include[@name="DVProcessPanel"]')
        hint = self.panel.find('./include[@name="DVAnalyzerHint"]')
        self.assertIn('$VAR[CB1ScopeName]', [node.text for node in hint.iter('label')])
        fallback = self.panel.find('./variable[@name="CB1ScopeName"]')
        self.assertIn('Video Analyzer', [node.text for node in fallback.iter('value')])
        self.assertIn('CB1.AnalyzerName', fallback.find('value').text)
        key = hint.find('./control/control[@type="image"]')
        caption = hint.find('./control/control[@type="label"]')
        self.assertEqual(caption.findtext('label'), '[B]OK[/B]')
        for field in ('left', 'width'):
            self.assertEqual(key.findtext(field), caption.findtext(field))
        self.assertEqual(2 * int(key.findtext('top')) + int(key.findtext('height')),
                         int(caption.findtext('height')))
        self.assertIn('DV.Analyzer', controls.find('./control[@type="image"]/visible').text)
        for group in ('9500', '9501'):
            condition = controls.find(f'./control[@id="{group}"]/visible').text
            self.assertIn('!String.IsEqual(Window(playerprocessinfo).Property(DV.Analyzer),true)', condition)
        seek = ET.parse(TREE/'addons/skin.estuary/xml/DialogSeekBar.xml')
        self.assertTrue(any('Window.IsVisible(playerprocessinfo)' in visible.text and
                            'DV.Enhanced' in visible.text for visible in seek.findall('./visible')))

    def test_every_audio_label_is_registered_and_rows_are_static(self):
        manager = (TREE/'xbmc/GUIInfoManager.cpp').read_text()
        ids = (TREE/'xbmc/guilib/guiinfo/GUIInfoLabels.h').read_text()
        names = set(re.findall(r'Player.Process\((audio\w+)\)', PANEL.read_text()))
        for name in names:
            self.assertRegex(manager, r'\{"'+name+r'",\s*PLAYER_PROCESS_\w+\}')
        allocations = re.findall(r'PLAYER_PROCESS_\w+\s*= PLAYER_PROCESS_START \+ (\d+)', ids)
        self.assertEqual(len(allocations), len(set(allocations)))
        row = self.panel.find('./include[@name="DVInfoRow"]')
        for label in row.findall('.//control[@type="fadelabel"]'):
            self.assertEqual(label.findtext('scroll'), 'true')
        # The overlay retains the old O handler and adds no focus, paging or popup action.
        source=(TREE/'xbmc/dialogs/GUIDialogPlayerProcessInfo.cpp').read_text()
        # OK toggles the analyzer. The information rows still cannot scroll.
        self.assertIn('id == ACTION_SELECT_ITEM && GetProperty("DV.Enhanced").asBoolean()', source)
        self.assertIn('m_analyzer && (id == ACTION_MOVE_LEFT || id == ACTION_MOVE_RIGHT)', source)
        # Vertical arrows resize the audio scope only. They must not move any information row.
        for direction, scope, target in (
            ('DOWN', 'ExpandedScope()', 'ShowScope(true, true)'),
            ('UP', 'AudioScope()', 'ShowScope(true, true, true)'),
        ):
            action = 'ACTION_MOVE_' + direction
            self.assertEqual(source.count(action), 1)
            self.assertRegex(source, r'if \(' + re.escape(scope) + r' && [^\n]*' + action
                             + r'\)+\s+return ' + re.escape(target) + ';')
        for action in ('ACTION_PAGE_DOWN', 'ACTION_PAGE_UP', 'SetScrollOffset'):
            self.assertNotIn(action,source)
        for value in row.findall('./definition/control[@type="label"]'):
            self.assertEqual(value.findtext('scroll'),'false')
            self.assertEqual(value.findtext('wrapmultiline'),'false')
