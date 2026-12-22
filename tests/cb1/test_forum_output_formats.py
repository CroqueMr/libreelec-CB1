"""Exercise accepted native output telemetry and its source/output bindings."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from test_native_curve_receipt import native_telemetry_declarations
from test_native_video_source import TREE, body
from test_process_info_metadata import run, statement


class OutputFormats(unittest.TestCase):
    def test_accepted_ordinary_output_format(self):
        source = (TREE / 'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text()
        code = body(source, 'if (committed &&')
        program = r'''
#include <cassert>
#include <chrono>
#include "VideoProcessingInfo.h"
#include "dvbridge_policy.h"
namespace KODI::UTILS {enum class Eotf {TRADITIONAL_SDR,TRADITIONAL_HDR,PQ,HLG};}
using KODI::UTILS::Eotf;
Eotf eotf; Eotf GetEotf(){return eotf;}
bool IsNativeSDRVideo(){return false;}
bool NativeSDRBT2020Committed(){return false;}
NATIVE_TELEMETRY
struct Cache {
 uint64_t generation=0; VideoProcessingInfo info;
 uint64_t GetVideoProcessingGeneration(){return generation;}
 VideoProcessingInfo GetVideoProcessingInfo(){return info;}
 bool SetVideoProcessingInfo(uint64_t, const VideoProcessingInfo& value){info=value;return true;}
} cache;
struct CServiceBroker {static Cache& GetDataCacheCore(){return cache;}};
namespace DVBRIDGE {
struct StreamTelemetry {static int Read(){return 0;}};
unsigned profile{};
VideoProcessingInfo NativeProcessingInfo(int){VideoProcessingInfo info;info.profile=profile;return info;}
}
struct Drm {bool plus=false;bool HDR10PlusActive(){return plus;}};
int nativeHDR10PlusFallback{};
bool m_studioCapturePending=false;
void accepted(Drm* drm) BODY
int main(){
 Drm drm;
 for(auto [input,output] : {std::pair{Eotf::TRADITIONAL_SDR,VideoOutputType::SDR},
      {Eotf::PQ,VideoOutputType::HDR10},{Eotf::HLG,VideoOutputType::HLG}}){
   eotf=input;++cache.generation;accepted(&drm);assert(cache.info.outputType==output);
  assert(cache.info.output.gamut==DVBRIDGE_GAMUT_UNSET);
 }
 eotf=Eotf::PQ;drm.plus=true;++cache.generation;accepted(&drm);
 assert(cache.info.outputType==VideoOutputType::HDR10Plus);
 nativeHDR10PlusFallback=41337;
 drm.plus=false;accepted(&drm);assert(cache.info.outputType==VideoOutputType::HDR10);
 assert(cache.info.nativeHDR10PlusFallbackLabel==41337);
 drm.plus=true;accepted(&drm);assert(cache.info.nativeHDR10PlusFallbackLabel==0);
 assert(!cache.info.output.flags);
 DVBRIDGE::profile=20;eotf=Eotf::HLG;drm.plus=false;
 m_dvSelection={DVBRIDGE::OutputRoute::Vanilla,41337};
 ++cache.generation;accepted(&drm);
 assert(cache.info.p20FallbackLabel==41337 && cache.info.outputType==VideoOutputType::HLG);
 m_dvSelection.route=DVBRIDGE::OutputRoute::NativeDV;
 ++cache.generation;accepted(&drm);assert(!cache.info.p20FallbackLabel);
 DVBRIDGE::profile=8;m_dvSelection.route=DVBRIDGE::OutputRoute::Vanilla;
 ++cache.generation;accepted(&drm);assert(!cache.info.p20FallbackLabel);
}
'''.replace('NATIVE_TELEMETRY', native_telemetry_declarations()).replace('BODY', code)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary); (root / 'test.cpp').write_text(program)
            policy = Path(os.environ.get('CB1_TEST_ENGINE', str(Path(__file__).resolve().parents[2]/'CB1')))/'src'
            build = subprocess.run(['c++', '-std=c++20', '-I' + str(TREE/'xbmc/cores'),
                                    '-I' + str(policy), str(root/'test.cpp'), '-o', str(root/'test')], capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stderr)
            run = subprocess.run([str(root/'test')], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)

    def test_panel_keeps_input_and_mode_without_redundant_output_row(self):
        repo = Path(__file__).resolve().parents[2]
        xml = ET.parse(repo/'projects/Generic/filesystem/usr/share/kodi/media/cb1/IncludesDVProcessInfo.xml')
        rows = xml.findall(".//include[@name='DVInputFields']/definition/include[@content='DVInfoRow']")
        rows = [{p.get('name'):p.get('value') for p in row.findall('param')} for row in rows]
        headings=xml.findall(".//include[@name='DVProcessLayout']/definition/control/include[@content='DVColumnHeading']")
        self.assertEqual([row.find("param[@name='primary']").get('value') for row in headings],
                         ['$VAR[DVSourceFormat]','$VAR[DVPanelMode]','$VAR[DVOutputFormat]'])
        self.assertFalse(any(row.get('label')=='Output format' for row in rows))
        self.assertIsNotNone(xml.find("variable[@name='DVOutputFormat']"))
        mode=xml.find("variable[@name='DVPanelMode']")
        self.assertIn('Property(DV.Mode)',ET.tostring(mode,encoding='unicode'))

    def test_input_uses_decoded_hlg_when_the_stream_type_is_missing(self):
        repo = Path(__file__).resolve().parents[2]
        xml = ET.parse(repo/'projects/Generic/filesystem/usr/share/kodi/media/cb1/IncludesDVProcessInfo.xml')
        values = xml.findall("variable[@name='DVSourceFormat']/value")
        fallback = values[-2]
        self.assertEqual(fallback.text, 'HLG')
        self.assertEqual(fallback.get('condition'),
                         'String.IsEqual(Window(playerprocessinfo).Property(DV.DecodedHLG),true)')
        self.assertEqual(values[-1].text, 'SDR')
        self.assertEqual(values[-3].text, '$INFO[VideoPlayer.HdrType]')
        program = r'''
#include "cores/VideoProcessingInfo.h"
#include <libavutil/pixfmt.h>
#include <cassert>
#include <string_view>
int main()
{
  VideoProcessingInfo data;
  bool decodedHLG = false;
  const auto SetProperty = [&](std::string_view name, bool value) {
    assert(name == "DV.DecodedHLG");
    decodedHLG = value;
  };
  const auto refresh = [&] { DECODED_HLG };
  data.tags.transfer = AVCOL_TRC_ARIB_STD_B67;
  data.outputType = VideoOutputType::SDR;
  refresh();
  assert(decodedHLG);
  data.profile = 8;
  refresh();
  assert(!decodedHLG);
  data.profile = 0;
  data.tags.transfer = AVCOL_TRC_SMPTE2084;
  data.outputType = VideoOutputType::HLG;
  refresh();
  assert(!decodedHLG);
  data = {};
  refresh();
  assert(!decodedHLG);
}
'''.replace('DECODED_HLG', statement('DV.DecodedHLG'))
        prefix = Path(os.environ['FFMPEG_TEST_PREFIX'])
        run(self, {'test.cpp': program}, ('-I' + str(prefix/'include'),))

    def test_playback_and_studio_categories_have_their_own_names(self):
        settings = ET.parse(TREE / 'system/settings/settings.xml')
        player = settings.find("./section[@id='player']")
        strings = (TREE / 'addons/resource.language.en_gb/resources/strings.po').read_text()
        categories = (('cb1playback', '43800', 'CB1 Playback'),
                      ('cb1profiles', '43801', 'CB1 Profiles & Studio'))
        for category, label, title in categories:
            with self.subTest(category=category):
                self.assertIsNotNone(player.find(f"category[@id='{category}'][@label='{label}']"))
                self.assertIn(f'msgctxt "#{label}"\nmsgid "{title}"', strings)


if __name__ == '__main__':
    unittest.main()
