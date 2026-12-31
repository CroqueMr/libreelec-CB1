"""GUI optimization is automatic; obsolete saved switches cannot change policy."""
from pathlib import Path
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

from test_native_video_source import TREE, fixed_tone_peak


class OptionalGUITests(unittest.TestCase):
    def test_no_gui_preference_or_revision_state_remains(self):
        source=(TREE/'xbmc/cores/VideoPlayer/DVDCodecs/Video/DVOutputSettings.h').read_text()
        preferences=source.split('struct OutputPreferences',1)[1].split('inline std::mutex&',1)[0]
        enums=source.split('enum class HDR10SourceMode',1)[1].split('// Decoder ingress',1)[0]
        program=r'''
#include <atomic>
#include <bit>
#include <cmath>
#include <cstdint>
#include "cores/VideoPlayer/DVDCodecs/Video/DVOutputTransport.h"
#include "utils/DVBridgeLldv.h"
using DVBRIDGE::DisplayTarget;
using DVBRIDGE::OutputMode;
using DVBRIDGE::OutputTransport;
using DVBRIDGE::SDR_LLDV;
using DVBRIDGE::HDR10_LLDV;
using DVBRIDGE::HDR10PLUS_LLDV;
using DVBRIDGE::HLG_LLDV;
using DVBRIDGE::ConvertedPlayerLed;
enum class HDR10SourceMode ENUMS
#include <array>
using CurveChoices=std::array<uint64_t,8>;
#include "utils/SDROutputGamut.h"
#include "cores/VideoPlayer/CB1StudioLiveEdit.h"
FIXED_TONE_PEAK
struct OutputPreferences PREFS
#include <cassert>
int main(){
 OutputPreferences a,b;assert(a.SameValues(b));
 assert(a.l5Policy==1);
 a.optimizedDV=false;assert(!a.SameValues(b));
 assert(a.output==b.output && a.method==b.method && a.masterIPT==b.masterIPT);
 b.optimizedDV=false;assert(a.SameValues(b));
 a.optimizedDV=true;assert(!a.SameValues(b));
}
'''.replace('ENUMS',enums).replace('PREFS',preferences).replace('FIXED_TONE_PEAK', fixed_tone_peak(source))
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'check.cpp').write_text(program)
            built=subprocess.run(['c++','-std=c++20','-I'+str(TREE/'xbmc'),str(root/'check.cpp'),'-o',str(root/'check')],capture_output=True,text=True)
            self.assertEqual(built.returncode,0,built.stderr)
            ran=subprocess.run([str(root/'check')],capture_output=True,text=True)
            self.assertEqual(ran.returncode,0,ran.stderr)
        settings=ET.parse(TREE/'system/settings/settings.xml').getroot()
        option=settings.find(".//setting[@id='dvbridge.optimizedgui']")
        self.assertIsNone(option)
        self.assertNotIn('optimizedGUI',source)
        self.assertNotIn('encodedActiveArea',source)
        self.assertNotIn('GetBool("dvbridge.optimizedgui")',source)
        self.assertNotIn('GetBool("dvbridge.encodedactivearea")',source)
        option=settings.find(".//setting[@id='dvbridge.l5policy']")
        self.assertEqual(option.findtext("default"), "1")
        self.assertEqual([(o.get("label"),o.text) for o in option.findall("constraints/options/option")],
                         [("43929","0"),("43928","1"),("43930","2")])
        self.assertIsNone(option.find("dependencies"))
        self.assertIn('{"dolby","dvbridge.l5policy","live"}',
                      (TREE/'xbmc/dialogs/DVPlaybackModes.cpp').read_text())
        for api in ('GL','GLES'):
            native=(TREE/f'xbmc/windowing/gbm/WinSystemGbm{api}Context.cpp').read_text()
            self.assertNotIn('importGeometry.ignore_l5 =',native)
            self.assertNotIn('geometry.ignore_l5 =',native)
            self.assertNotIn('preferences.encodedActiveArea',native)

if __name__=='__main__':unittest.main()
