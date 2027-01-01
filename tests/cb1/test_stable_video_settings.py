#!/usr/bin/env python3
import xml.etree.ElementTree as ET
import unittest

from test_native_video_source import TREE, body


class StableVideoSettings(unittest.TestCase):
    def setUp(self):
        self.settings = ET.parse(TREE / "system/settings/settings.xml")
        player = self.settings.find(".//section[@id='player']")
        self.video = player.find("category[@id='videoplayer']")
        self.playback = player.find("category[@id='cb1playback']")
        self.profiles = player.find("category[@id='cb1profiles']")

    def test_playback_controls_and_sdr_dependencies(self):
        group = self.playback.find("group[@id='1']")
        ids = [setting.get("id") for setting in group.findall("setting")]
        self.assertEqual(ids[:16], [f"dvbridge.{name}" for name in
                         ("playbackoutputformats", "outputtransport", "playback", "masteroutput", "lldvformat", "hdr10source", "hdr10plussource",
                          "hlgsource", "sdrsource", "curvehdrpeak", "hybridsource", "legacycircuits",
                          "sdrpreset", "sdrhdmiformat", "sdrhdmidepth", "sdrgamut")])
        profiles = self.profiles.find("group[@id='1']")
        self.assertEqual([setting.get("id") for setting in profiles.findall("setting")],
                         ["dvbridge.processingtweaks", "dvbridge.circuitprofiles", "cb1.palette",
                          "cb1.windowborders", "cb1.studiopalette", "cb1.studiowindowborders",
                          "cb1.mediapalette", "cb1.mediawindowborders",
                          "dvbridge.studiolocal", "dvbridge.studio", "dvbridge.studiourl",
                          "dvbridge.remoteurl", "dvbridge.studiopassword"])
        for target in ("", "studio", "media"):
            setting = profiles.find(f"setting[@id='cb1.{target}windowborders']")
            self.assertEqual(setting.findtext("default"), "2")
        local = profiles.find("setting[@id='dvbridge.studiolocal']")
        self.assertEqual(local.get("type"), "boolean")
        self.assertEqual(local.findtext("level"), "4")  # SettingLevel::Internal
        self.assertEqual(local.findtext("default"), "false")
        bypass = profiles.find("setting[@id='dvbridge.processingtweaks']")
        self.assertEqual(bypass.findtext("default"), "false")
        self.assertEqual(bypass.get("type"), "boolean")
        for name in ("sdrpreset", "sdrgamut", "sdrpeak", "sdrgamma", "sdrblack"):
            conditions = group.findall(f"setting[@id='dvbridge.{name}']/dependencies/dependency/or/condition")
            self.assertEqual({(c.get("setting"), c.text) for c in conditions},
                             {("dvbridge.outputmode", "6"), ("dvbridge.sdrsource", "6"), ("dvbridge.hdr10source", "4"),
                              ("dvbridge.hdr10plussource", "4"), ("dvbridge.hlgsource", "2")})

    def test_master_reference_output_is_stored_and_defaults_to_ycbcr(self):
        master = self.playback.find(".//setting[@id='dvbridge.masteroutput']")
        self.assertEqual(master.findtext("level"), "3")
        default = master.findtext("default")
        option = master.find("constraints/options/option[@label='40918']")
        self.assertEqual(default, option.text)
        self.assertEqual(master.findtext("visible"), "false")
        menu = (TREE / "xbmc/dialogs/DVPlaybackModes.cpp").read_text()
        self.assertIn('{"output-formats","dvbridge.masteroutput","live"}', menu)
        policy = (TREE / "xbmc/cores/VideoPlayer/DVDCodecs/Video/DVOutputSettings.h").read_text()
        self.assertIn('next.masterIPT = settings->GetInt("dvbridge.masteroutput")==1;', policy)
        self.assertIn("result.mode = DVBRIDGE_MODE_MASTER_REFERENCE; result.master_ipt = masterIPT;", policy)

    def test_tv_profile_is_shared_instead_of_showing_individual_hdr_controls(self):
        profile = self.playback.find(".//setting[@id='dvbridge.configureprofile']")
        self.assertEqual(profile.findtext("level"), "0")
        self.assertEqual(profile.get("label"), "43877")
        self.assertIsNone(profile.find("dependencies"))
        for key in ("tvpeak", "tvgamut", "expertpeak", "expertblack", "expertblackcustom",
                    "expertgamut", "curvehdrpeak"):
            node = self.playback.find(f".//setting[@id='dvbridge.{key}']")
            self.assertEqual(node.findtext("visible"), "false")
        self.assertIsNotNone(self.playback.find(".//setting[@id='dvbridge.sdrpreset']"))

    def test_upscalers_have_their_own_native_group(self):
        group = self.video.find("group[@id='40']")
        self.assertEqual(group.attrib["label"], "41518")
        self.assertEqual(group.find("setting").get("id"), "videoplayer.upscalingrule")
        self.assertIsNone(self.playback.find(".//setting[@id='videoplayer.upscalingrule']"))

    def test_async_is_not_a_setting(self):
        self.assertIsNone(self.settings.find(".//setting[@id='dvbridge.asyncpreparation']"))
        policy = (TREE / "xbmc/cores/VideoPlayer/DVDCodecs/Video/DVOutputSettings.h").read_text()
        self.assertNotIn("dvbridge.asyncpreparation", policy)

    def test_lldv_host_rows_remain_in_scanout_order(self):
        render = (TREE / "xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp").read_text()
        self.assertIn("10u : 12u, true, false,", render)

    def test_lldv_output_uses_one_pair_and_dialog_separates_edid(self):
        info = (TREE / "xbmc/dialogs/GUIDialogPlayerProcessInfo.cpp").read_text(encoding="utf-8")
        self.assertNotIn("reportedPrimaries[j]", info)
        self.assertIn('SetProperty("DV.HdmiFormat"', info)
        source = (TREE / "xbmc/dialogs/DVPlaybackModes.cpp").read_text(encoding="utf-8")
        menu = body(source, "std::optional<LldvMenuChoice> ChooseLldvFormatInMenu(int saved, bool forCircuit, bool inPlayback)\n")
        self.assertNotIn("firstFormat", menu)
        self.assertIn("CB1.LldvStatus", menu)
        self.assertEqual(menu.count("dialog->Add(item)"), 1)
        skin = ET.parse(TREE / "addons/skin.estuary/xml/Includes_DialogSelect.xml")
        self.assertIn("$INFO[Window.Property(CB1.LldvStatus)]", list(skin.getroot().itertext()))

    def test_lldv_selector_uses_one_page_with_a_short_status_in_estuary(self):
        source = (TREE / "xbmc/dialogs/DVPlaybackModes.cpp").read_text(encoding="utf-8")
        menu = body(source, "std::optional<LldvMenuChoice> ChooseLldvFormatInMenu(int saved, bool forCircuit, bool inPlayback)\n")
        self.assertIn('dialog->SetUseDetails(!estuary);', menu)
        self.assertIn("summary && LldvCanChooseFormat(status, allowModeSwitch)", menu)
        self.assertNotIn("strings.Get(41296)", menu)
        skin = ET.parse(TREE / "addons/skin.estuary/xml/Includes_DialogSelect.xml")
        native = skin.find(".//include[@name='DefaultDialogSelectLayout']/control")
        self.assertNotIn("$INFO[Container(3).ListItem.Label2]", list(native.itertext()))
        self.assertEqual(native.find(".//include/param[@name='id'][@value='9']").get("value"), "9")
        side = native.find("control[@id='9001']")
        status = side.find("control[@type='textbox']")
        self.assertEqual(status.findtext("label"), "$VAR[CB1SelectSidebarNote]")
        note = skin.find("variable[@name='CB1SelectSidebarNote']")
        self.assertEqual(note.findtext("value[last()]"), "$INFO[Window.Property(CB1.LldvStatus)]")
        self.assertIsNone(note.find("value[last()]").get("condition"))
        self.assertIn('dialog->SetProperty("CB1.OutputFormatHelp", help)', source)
        self.assertIn('dialog->SetProperty("CB1.OutputFormatHelp", CVariant{})', source)
        self.assertGreater(int(status.get("id", "0")), 0)
        controls = list(side)
        cancel = next(control for control in controls if control.find("param[@name='id'][@value='7']") is not None)
        details = next(control for control in controls if control.find("param[@name='id'][@value='9']") is not None)
        self.assertEqual(controls[controls.index(cancel) + 1:controls.index(cancel) + 3], [details, status])
        row = ET.parse(TREE / "addons/skin.estuary/xml/Includes.xml").find(
            ".//include[@name='DefaultSimpleListLayout']/definition/itemlayout")
        self.assertTrue(any("CB1.LldvFocusNote" in text for text in row.itertext()))
        lang = (TREE / "addons/resource.language.en_gb/resources/strings.po").read_text(encoding="utf-8")
        self.assertIn('msgctxt "#41203"\nmsgid "YCbCr 4:2:2 · 10 bits"', lang)
        nav = native.findall("control[@id='3']/onright")
        self.assertTrue(any(link.text == "9001" and "CB1.LldvStatus" in link.get("condition", "")
                            for link in nav))

    def test_lldv_preference_label_does_not_use_the_active_format(self):
        source = (TREE / "xbmc/dialogs/DVPlaybackModes.cpp").read_text(encoding="utf-8")
        preference = source.split("std::string CDVPlaybackModes::LldvPreferenceLabel()", 1)[1]
        preference = preference.split("std::string CDVPlaybackModes::SDRGamutLabel()", 1)[0]
        self.assertNotIn("status.active", preference)


    def test_lldv_display_details_use_a_nested_native_viewer(self):
        menu = (TREE / "xbmc/dialogs/DVPlaybackModes.cpp").read_text(encoding="utf-8")
        menu = body(menu, "std::optional<LldvMenuChoice> ChooseLldvFormatInMenu(int saved, bool forCircuit, bool inPlayback)\n")
        self.assertNotIn("41297", menu)
        self.assertIn('dialog->EnableButton(!estuary, 41320);', menu)
        for field in ("LldvDetails", "LldvDetailLabels", "LldvDetailValues"):
            self.assertIn(f'CB1.{field}', menu)
        select = (TREE / "xbmc/dialogs/GUIDialogSelect.cpp").read_text(encoding="utf-8")
        self.assertIn("GetWindow<CGUIDialogTextViewer>(WINDOW_DIALOG_TEXT_VIEWER)", select)
        viewer = ET.parse(TREE / "addons/skin.estuary/xml/DialogTextViewer.xml")
        self.assertIn("$INFO[Window.Property(CB1.LldvDetailValues)]", list(viewer.getroot().itertext()))
        close = next(include for include in viewer.findall(".//include[@content='DefaultDialogButton']")
                     if include.find("param[@name='id'][@value='9901']") is not None)
        self.assertIsNone(close.find("param[@name='height']"))


if __name__ == "__main__":
    unittest.main()
