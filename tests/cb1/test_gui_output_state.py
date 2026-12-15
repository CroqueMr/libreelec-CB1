"""Check Kodi menu output confirmation against a controlled monotonic clock."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest


@unittest.skipUnless(os.environ.get("KODI_NATIVE_SOURCE_TREE"), "matched Kodi source required")
class GuiOutputState(unittest.TestCase):
    def test_video_output_entry_points_share_the_same_handlers(self):
        import xml.etree.ElementTree as ET

        kodi = Path(os.environ["KODI_NATIVE_SOURCE_TREE"])
        xml = ET.parse(kodi / "system/settings/settings.xml")
        playback = xml.find(".//category[@id='cb1playback']/group")
        display = xml.find(".//category[@id='display']")
        refresh = display.find("group/setting[@id='videoscreen.screenmode']/..")
        ids = [row.get("id") for row in refresh.findall("setting")]
        self.assertEqual(ids[ids.index("videoscreen.screenmode") + 1], "dvbridge.guioutputmenu")
        self.assertEqual(playback.find("setting").get("id"), "dvbridge.playbackoutputformats")
        for key in ("dvbridge.outputformats", "dvbridge.playbackoutputformats", "dvbridge.guioutputmenu"):
            settings = xml.findall(f".//setting[@id='{key}']")
            self.assertEqual(len(settings), 1)
            self.assertEqual(settings[0].get("type"), "action")
            self.assertEqual(settings[0].findtext("level"), "0")
            self.assertEqual(settings[0].findtext("requirement"), "HAVE_DVBRIDGE")
            self.assertIn(f'"{key}"', (kodi / "xbmc/settings/Settings.cpp").read_text())
        self.assertIsNotNone(display.find("group/setting[@id='dvbridge.outputformats']"))
        self.assertEqual(len(xml.findall(".//setting[@id='dvbridge.guioutput']")), 1)
        dialog = (kodi / "xbmc/dialogs/DVPlaybackModes.cpp").read_text()
        callbacks = dialog.split("void CDVPlaybackModes::OnSettingAction", 1)[1]
        self.assertRegex(callbacks, r'"dvbridge.outputformats"\s*\|\|\s*setting->GetId\(\)\s*==\s*"dvbridge.playbackoutputformats"\)\)\s*ShowOutputFormats\(\)')
        self.assertIn('ShowNativeGuiOutput(*dialog, false)', callbacks)

    def test_lldv_format_follows_resolved_transport_in_shared_settings(self):
        kodi = Path(os.environ["KODI_NATIVE_SOURCE_TREE"])
        dialog = (kodi / "xbmc/dialogs/DVPlaybackModes.cpp").read_text()
        self.assertEqual(dialog.count("add(LldvFormatItem("), 1)
        self.assertRegex(dialog, r'if \(.*"dvbridge.outputtransport" &&\s*defaults.transport == DVBRIDGE::OutputTransport::LLDV\)\s*add\(LldvFormatItem\(')
        self.assertIn('const auto defaults = DisplayedDefaults(display);', dialog)

    def test_trial_tracks_first_presentation_and_ownership(self):
        kodi = Path(os.environ["KODI_NATIVE_SOURCE_TREE"])
        code = r'''
#include "windowing/gbm/GuiOutputState.h"

#include <cassert>

using namespace KODI::WINDOWING::GBM;
using namespace std::chrono_literals;

int main()
{
  CGuiOutputState state;
  GuiOutputDisplay display{1, 2, {148500}, 3};
  const GuiOutputChoice hdr{GuiOutputFormat::HDR10, 100};
  const GuiOutputChoice hdrRendered{GuiOutputFormat::HDR10, 200};
  const GuiOutputChoice dv{GuiOutputFormat::TVLed, 120};
  assert(CGuiOutputState::Normalize(hdr) == hdrRendered);
  assert(CGuiOutputState::Normalize(dv) == dv);
  assert(!HasAdjustableGuiWhite(GuiOutputFormat::SDR));
  assert(!HasAdjustableGuiWhite(GuiOutputFormat::HDR10));
  assert(HasAdjustableGuiWhite(GuiOutputFormat::TVLed));
  assert(HasAdjustableGuiWhite(GuiOutputFormat::PlayerLed));
  assert(HasAdjustableGuiWhite(GuiOutputFormat::PlayerLedPacked12));
  const GuiOutputChoice invalid{GuiOutputFormat::HDR10, 151};
  const auto start = CGuiOutputState::Clock::time_point{};

  assert(!state.Start(invalid, display, 4, start));
  assert(state.Start(hdr, display, 4, start));
  const auto token = state.Trial()->token;
  assert(!state.Finish(token, true));
  assert(!state.Start(hdr, display, 4, start + 1s));
  assert(!state.Tick(display, 4, false, start + 4s));
  assert(state.Tick(display, 4, false, start + 5s));

  assert(state.Start(hdr, display, 4, start));
  state.Presented(hdr, start + 3s);
  assert(!state.Trial()->presented);
  state.Presented(hdrRendered, start + 4s);
  assert(!state.Finish(token, true));
  state.Presented(hdrRendered, start + 17s);
  assert(!state.Tick(display, 4, false, start + 18s));
  assert(state.Tick(display, 4, false, start + 19s));

  assert(state.Start(hdr, display, 4, start));
  const auto confirmed = state.Trial()->token;
  state.Presented(hdrRendered, start);
  assert(state.Finish(confirmed, true));
  assert(!state.Finish(confirmed, true));

  assert(state.Start(hdr, display, 4, start));
  assert(state.Tick(display, 5, false, start));
  assert(state.Start(hdr, display, 5, start));
  assert(state.Tick(display, 5, true, start));
  assert(state.Start(hdr, display, 5, start));
  auto changed = display;
  ++changed.edid;
  assert(state.Tick(changed, 5, false, start));
  assert(state.Start(hdr, display, 5, start));
  changed = display;
  ++changed.profile;
  assert(state.Tick(changed, 5, false, start));
}
'''
        with tempfile.TemporaryDirectory() as work:
            source = Path(work) / "test.cpp"
            binary = Path(work) / "test"
            source.write_text(code)
            subprocess.run(
                ["c++", "-std=c++20", "-Wall", "-Wextra", "-Werror",
                 "-I", str(kodi / "xbmc"), str(source), "-o", str(binary)],
                check=True,
            )
            subprocess.run([binary], check=True)
