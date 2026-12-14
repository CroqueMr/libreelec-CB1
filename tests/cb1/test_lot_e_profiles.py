"""Profile-management and default-vs-live ownership of the shipped Kodi UI."""
import unittest
import xml.etree.ElementTree as ET
from test_native_video_source import TREE, body


class ProfileWorkflowTests(unittest.TestCase):
    def test_every_sdr_default_has_a_circuit_profile_row(self):
        xml = ET.parse(TREE / 'system/settings/settings.xml')
        self.assertIsNone(xml.find(".//setting[@id='dvbridge.sdrdefaultcurve']"))
        row = xml.find(".//setting[@id='dvbridge.circuitprofiles']")
        self.assertIsNotNone(row)
        self.assertIsNone(row.find('dependencies'))
        registry = (TREE / 'xbmc/cores/VideoPlayer/CB1ToneCurveChoices.h').read_text()
        self.assertNotIn('PlaybackChoice{CurveSource::Sdr, CUSTOM_SDR', registry)
        for mode, circuit in (('0','SdrDefault'), ('2','SdrExpansionDv'),
                              ('CUSTOM_HDR10','SdrToHdr10')):
            self.assertRegex(registry, rf'PlaybackChoice\{{CurveSource::Sdr, {mode}, [^\n]+CurveCircuit::{circuit}')

    def test_default_target_is_read_only_and_not_the_active_selector(self):
        header = (TREE / 'xbmc/cores/VideoPlayer/DVDCodecs/Video/DVOutputSettings.h').read_text()
        reader = body(header, 'inline OutputPreferences DefaultOutputSettings(')
        self.assertIn('ReadDefaultOutputSelectors().Apply(next)', reader)
        for forbidden in ('activeOutputSelectors', 'FrameOutputSettings(', 'NextRevision(', 'ArmCurveSwitch('):
            self.assertNotIn(forbidden, reader)
        menu = (TREE / 'xbmc/dialogs/DVPlaybackModes.cpp').read_text()
        chooser = body(menu, 'void ChooseCircuitProfile(')
        self.assertNotIn('DVBRIDGE::FrameOutputSettings()', chooser)
        self.assertNotIn('DVBRIDGE::DefaultOutputSettings()', chooser)

    def test_profile_label_and_library_use_existing_service(self):
        menu = (TREE / 'xbmc/dialogs/DVPlaybackModes.cpp').read_text()
        ui = (TREE / 'xbmc/settings/windows/GUIControlSettings.cpp').read_text()
        self.assertNotIn('DefaultProcessingProfileLabel', ui)
        self.assertIn('CircuitProfileChoices(list["assignments"])', menu)
        self.assertIn('HandleProcessingRequest(request,true)', body(menu, 'void ChooseCircuitProfile('))
        self.assertNotIn('ShowProcessingProfiles(', menu)
        self.assertNotIn('ShowEditor(', menu)
        service = (TREE / 'xbmc/cores/VideoPlayer/CB1ProcessingService.h').read_text(encoding='utf-8')
        studio = (TREE / 'system/cb1-studio/studio.js').read_text(encoding='utf-8')
        for op in ('list', 'create', 'duplicate', 'update', 'importSettings', 'delete', 'advancedPreset'):
            self.assertIn('"'+op+'"', service)
        for op in ('create', 'update', 'delete', 'advancedPreset'):
            self.assertIn("'"+op+"'", studio)

    def test_master_capability_read_does_not_arm_a_selector(self):
        menu = (TREE / 'xbmc/dialogs/DVPlaybackModes.cpp').read_text()
        supported = body(menu, 'bool CurveCircuitAvailable(CurveCircuit circuit)')
        master = body(supported, 'if (circuit == CurveCircuit::DvToDvMaster)')
        self.assertIn('DVBRIDGE::InspectOutputSettings()', master)
        self.assertIn('GetDVOutputCapabilities(nullptr, prefs ? *prefs : DVBRIDGE::DefaultOutputSettings(), true)', master)
        self.assertNotIn('FrameOutputSettings()', master)

    def test_default_assignment_has_distinct_static_admission(self):
        source = (TREE / 'xbmc/cores/VideoPlayer/CB1ProcessingService.h').read_text()
        assign = body(source, 'if (op == "assign")')
        self.assertNotIn('m_assignment', assign)
        self.assertIn('AssignChecked', assign)
        self.assertNotIn('TargetRefusal(', assign)


    def test_lldv_confirmation_reports_stale_target_but_cancel_is_quiet(self):
        menu = (TREE / 'xbmc/dialogs/DVPlaybackModes.cpp').read_text()
        picker = body(menu, 'std::optional<LldvMenuChoice> ChooseLldvFormatInMenu(int saved,')
        self.assertIn('if (!dialog->IsConfirmed())\n    return std::nullopt;', picker)
        self.assertIn('NotifyCurveSwitchFailure(42705)', picker)
        self.assertIn('NotifyCurveSwitchFailure(reason)', picker)

if __name__ == '__main__':
    unittest.main()
