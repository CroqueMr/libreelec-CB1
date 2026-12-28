"""HDR10 conversion requires a guarded link that can carry at least 10 bpc."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

from test_native_video_source import SELECTOR_PICTURE, TREE, body


class HDR10LinkDepthTests(unittest.TestCase):
    def test_explicit_44412_needs_the_matched_carrier_and_a_36_bit_sink(self):
        src = (TREE/'xbmc/windowing/gbm/WinSystemGbmEGLContext.cpp').read_text()
        code = r'''
#include <cassert>
#include <optional>
#include <string_view>
#include <utility>
enum class HDR10Packing { Y422, Y444, Expand422, Y444AB48, Expand422AB48 };
enum { DRM_FORMAT_XVYU12_16161616=1, DRM_FORMAT_ABGR16161616=2 };
namespace KODI::UTILS { enum class Colorimetry { BT2020_YCC }; }
struct Fixture {
  const Fixture *m_DRM=this;
  int layout=0, formats=0, maxBpc=12;
  bool dc36=true, hdtv=true, y444=true, plugged=true;
  const Fixture *GetConnector()const {return this;}
  const Fixture *GetDisplayInfo()const {return this;}
  const Fixture *GetGuiPlane()const {return this;}
  const Fixture *GetVideoPlane()const {return nullptr;}
  const Fixture &GetDisplayHDRCapabilities()const {return *this;}
  bool SupportsHDR10()const {return hdtv;}
  bool SupportsColorimetry(KODI::UTILS::Colorimetry)const {return true;}
  bool SupportsHDMI44412Bit()const {return dc36;}
  bool SupportsFormat(int f)const {return formats&f;}
  bool SupportsYCbCr444()const {return y444;}
  bool SupportsYCbCr422()const {return false;}
  bool SupportsHDMI10Bit(bool)const {return true;}
  bool IsConnected()const {return plugged;}
  std::string_view GetType()const {return "HDMI-A";}
  int GetEffectiveMaxBpc(int)const {return maxBpc;}
  unsigned GetPropertyId(const char*)const {return 0;}
  bool HasLldvRgb10Scanout()const {return false;}
  const char* HDR10Property(unsigned)const {return "DVBRIDGE_HDR10_DEEP_COLOR";}
  unsigned HDR10Y422ScanoutDepth()const {return 0;}
  std::optional<bool> IsPropertyImmutable(const char*)const {return false;}
  std::optional<std::pair<unsigned,unsigned>> GetRangePropertyLimits(const char*)const
  {return std::pair{8u,12u};}
  int GetPropertyEnumValue(std::string_view key,std::string_view name)const {
    if(key=="Colorspace")return 1;
    if(key!="DVBRIDGE_HDR10_DEEP_COLOR")return 0;
    if(name=="YCbCr 4:4:4 10 bits")return 3;
    if(name=="YCbCr 4:4:4 12 bits AB48" && layout==2)return 5;
    if(name=="YCbCr 4:4:4 12 bits XV36" && layout==1)return 5;
    return 0;
  }
  HDR10Packing HDR10Y444Packing(bool expand)const @PACK@
  bool SupportsNativeHDR10Format(unsigned selection)const @CHECK@
};
int main(){
  for(int layout : {0,1,2})for(int formats : {0,1,2,3}){
    Fixture f;
    f.layout=layout; f.formats=formats;
    assert(f.SupportsNativeHDR10Format(0) && f.SupportsNativeHDR10Format(1));
    assert(f.SupportsNativeHDR10Format(4)==bool(layout&formats));
    if (layout && (layout&formats)) {
      assert(f.HDR10Y444Packing(true)==(layout==1?HDR10Packing::Expand422:HDR10Packing::Expand422AB48));
      assert(f.HDR10Y444Packing(false)==(layout==1?HDR10Packing::Y444:HDR10Packing::Y444AB48));
    }
    f.dc36=false; assert(!f.SupportsNativeHDR10Format(4)); f.dc36=true;
    f.y444=false; assert(!f.SupportsNativeHDR10Format(4)); f.y444=true;
    f.maxBpc=10; assert(!f.SupportsNativeHDR10Format(4)); f.maxBpc=12;
    f.plugged=false; assert(!f.SupportsNativeHDR10Format(4));
  }
}
'''.replace('@PACK@',body(src,'::HDR10Y444Packing(')).replace(
            '@CHECK@',body(src,'::SupportsNativeHDR10Format('))
        with tempfile.TemporaryDirectory() as work:
            exe=Path(work)/'check'
            subprocess.run(['g++','-std=c++20','-Wall','-Wextra','-Werror','-x','c++','-','-o',exe],
                           input=code,text=True,check=True)
            subprocess.run([exe],check=True)

    def test_startup_rejects_depth_before_timing_and_audio_setup(self):
        source = (TREE / 'xbmc/cores/VideoPlayer/VideoPlayer.cpp').read_text()
        video = body(source, 'bool CVideoPlayer::OpenVideoStream(')
        guard = body(video, 'if (!p20 && window && (mode == DVBRIDGE_MODE_HDR10_BASIC')
        self.assertIn('window->GetDVOutputCapabilities(nullptr, true).HDR10DepthLimited()', video)
        self.assertIn('OutputReason::HDR10LinkDepthTooLow', guard)
        self.assertLess(video.index(guard), video.index('SetVideoResolution('))
        self.assertIn('m_errorDetail = CDVPlaybackInfo::ReasonLabel(reason);', guard)
        self.assertIn('m_bAbortRequest = true;', guard)
        defaults = body(source, 'void CVideoPlayer::OpenDefaultStreams(')
        self.assertLess(defaults.index('if (m_bAbortRequest)'), defaults.index('// open audio stream'))
    def test_hdr10_circuits_require_deep_color_when_hdmi_depth_is_known(self):
        headers = TREE / 'xbmc/cores/VideoPlayer/DVDCodecs/Video'
        info = (headers / 'DVPlaybackInfo.h').read_text()
        settings = (headers / 'DVOutputSettings.h').read_text()
        selection = (headers / 'DVOutputSelection.h').read_text()
        repo = Path(__file__).resolve().parents[2]
        engine = Path(os.environ.get('CB1_TEST_ENGINE', str(repo / 'CB1')))
        program = r'''
#include <array>
#include <atomic>
#include <bit>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <memory>
#include <mutex>
#include <optional>
#include <string>
#define HAVE_DVBRIDGE
#include "cores/VideoPlayer/CB1LegacyCircuits.h"
#include "cores/VideoPlayer/DVDCodecs/Video/DVProfile20.h"
#include "utils/SDROutputGamut.h"
extern "C" {
#include "dvbridge_policy.h"
#include "cb1_cmv40.h"
}
#include "utils/DVBridgePresentation.h"
// Link-depth scenarios never attach a custom curve.
namespace CB1::Processing { struct Config : dvbridge_curve_config {}; }
struct Settings {
  int GetInt(const char*) { return 0; }
  double GetNumber(const char*) { return 0; }
  bool GetBool(const char*) { return false; }
  Settings* GetSettings() { return this; }
};
struct CServiceBroker {static auto& GetDataCacheCore(){struct Cache{uint64_t GetVideoProcessingGeneration(){return 0;}};static Cache cache;return cache;}

  static Settings* GetSettingsComponent() { static Settings settings; return &settings; }
};
namespace DVBRIDGE { uint64_t NextRevision() { return 1; } }
@INFO@
#include "cores/VideoPlayer/DVDCodecs/Video/DVOutputTransport.h"
#include "utils/DVBridgeEdid.h"
#include "cores/VideoPlayer/CB1StudioLiveEdit.h"
@SETTINGS@
enum class StreamHdrType {HDR_TYPE_NONE,HDR_TYPE_HDR10,HDR_TYPE_HDR10PLUS,
                          HDR_TYPE_HLG,HDR_TYPE_DOLBYVISION};
@PICTURE@
@SELECTION@
int main()
{
  using namespace DVBRIDGE;
  OutputCapabilities caps{};
  caps.sourceKnown = caps.isDV = caps.hdr10 = caps.nativeDV = caps.processingKnown = true;
  for (auto& mode : caps.processing)
    mode.usable = true;
  OutputPreferences prefs{};
  prefs.output = OutputMode::HDR10;
  prefs.expertPeak = 1000;
  prefs.expertGamut = 2;
  for (int method : {0, 1})
  {
    prefs.method = method;
    for (unsigned depth : {0u, 8u, 10u, 12u})
    {
      caps.hdr10MaxBpc = depth;
      const auto result = SelectOutput(prefs, caps);
      if (depth == 8)
        assert(result.route == OutputRoute::Vanilla && result.reason == OutputReason::HDR10LinkDepthTooLow);
      else
        assert(result.route == OutputRoute::HDR10 && result.reason == OutputReason::None);
    }
  }
  caps.hdr10MaxBpc = 8;
  for (auto mode : {OutputMode::Standard, OutputMode::MasterReference})
  {
    prefs.output = mode;
    const auto result = SelectOutput(prefs, caps);
    assert(result.route == OutputRoute::NativeDV && dvbridge_mode_native_reference(result.policy.mode));
  }
}
'''
        program = program.replace('@INFO@', info).replace('@SETTINGS@', '\n'.join(
            line for line in settings.splitlines() if not line.startswith('#include')))
        program = program.replace('@PICTURE@', SELECTOR_PICTURE)
        program = program.replace('@SELECTION@', '\n'.join(
            line for line in selection.splitlines() if not line.startswith('#include')))
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / 'test'
            built = subprocess.run(['c++', '-std=c++20', '-I' + str(TREE / 'xbmc'),
                '-I' + str(engine / 'src'), '-x', 'c++', '-', '-o', str(binary)],
                input=program, capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            run = subprocess.run([str(binary)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
    def test_wide_sdr_does_not_change_never_wide_hdr10_depth(self):
        gbm = TREE / "xbmc/windowing/gbm"
        effective = body((gbm / "WinSystemGbm.cpp").read_text(),
                         "uint64_t CWinSystemGbm::GetEffectiveMaxBpc(")
        methods = [body((gbm / f"WinSystemGbm{api}Context.cpp").read_text(),
                        f"void CWinSystemGbm{api}Context::RefreshHDR10LinkDepth()")
                   for api in ("GL", "GLES")]
        self.assertEqual(methods[0], methods[1])
        gui = body((gbm / "WinSystemGbmEGLContext.cpp").read_text(),
                   "bool CWinSystemGbmEGLContext::GuiDolbyMatchesConnector()")
        scanout_guards = []
        for api in ("GL", "GLES"):
            source = (gbm / f"WinSystemGbm{api}Context.cpp").read_text()
            scanout = body(source, f"bool CWinSystemGbm{api}Context::PrepareHDR10Scanout(")
            start = scanout.index("  if (!connector")
            scanout_guards.append(scanout[start:scanout.index("  std::string driverVersion;", start)])
        self.assertEqual(scanout_guards[0], scanout_guards[1])
        program = r"""
#include <optional>
#include <algorithm>
#include <array>
#include <string>
#include <cstdint>
#include <utility>
#include <cassert>
using std::uint64_t;
constexpr std::array<uint64_t,4> MAX_BPC_VALUES{0,8,10,12};
constexpr auto MAX_BPC="max bpc";
constexpr auto SDR_BT2020_DEEP_COLOR="CB1_SDR_BT2020_DEEP_COLOR";
constexpr auto SDR_HDMI_FORMAT="CB1_SDR_HDMI_FORMAT";
constexpr auto HDR10_DEEP_COLOR="DVBRIDGE_HDR10_DEEP_COLOR";
struct Connector {
  bool guard=false, packedHDR10=false, deepColor=true;
  std::string type="HDMI-A";
  uint64_t limit=16, current=8, hdr10Guard=0, sdrFormat=0;
  std::string GetType() const { return type; }
  bool SupportsProperty(const char* name) const { return std::string(name)!=HDR10_DEEP_COLOR || deepColor; }
  std::optional<uint64_t> GetPropertyValue(std::string s) const
  {
    if (s==SDR_BT2020_DEEP_COLOR) return guard;
    if (s==SDR_HDMI_FORMAT) return sdrFormat;
    if (s==HDR10_DEEP_COLOR) return hdr10Guard;
    return current;
  }
  std::optional<uint64_t> GetPropertyEnumValue(std::string property, std::string label) const
  {
    if (property==HDR10_DEEP_COLOR && label=="YCbCr 4:2:2 12 bits packed" && packedHDR10)
      return 2;
    return {};
  }
  std::optional<std::pair<uint64_t,uint64_t>> GetRangePropertyLimits(const char*) const
  { return std::pair<uint64_t,uint64_t>{8,limit}; }
};
struct DRM { Connector c; Connector* GetConnector() { return &c; } };
using CDRMAtomic = DRM;
struct Snapshot {
  bool owns=true;
  bool Owns(DRM&) const { return owns; }
  std::optional<uint64_t> before; bool wasWide=false, hadFormat=false;
  bool Captured() const { return before.has_value(); }
  std::optional<uint64_t> Before(std::string s) const {
    if (!Captured()) return {};
    if (s==SDR_BT2020_DEEP_COLOR) return wasWide;
    if (s==SDR_HDMI_FORMAT) return hadFormat;
    return before;
  }
};
struct Win {
  struct Handle {
    DRM* ptr;
    DRM* get() const { return ptr; }
    DRM* operator->() const { return ptr; }
    explicit operator bool() const { return ptr; }
  };
  DRM drm; Handle m_DRM{&drm}; Snapshot m_cb1ConnectorState,m_dvState,m_guiDolbyState;
  struct { unsigned connector=1, edid=2; } m_guiOutputDisplay;
  std::pair<unsigned,unsigned> GuiConnectorEpoch() const { return {1,2}; }
  bool GuiDolbyMatchesConnector() const @MATCH@
  int m_maxBpc=0; bool m_maxBpcFallback=false; uint64_t m_hdr10MaxBpc=0;
  bool m_hdr10Y44412Capable=false;
  bool SupportsNativeHDR10Format(unsigned selection) const {assert(selection==4);return false;}
  bool SDRBT2020DeepColorSupported() const { return true; }
  std::optional<uint64_t> DefaultMaxBpc() const { return 8; }
  uint64_t GetEffectiveMaxBpc(std::optional<uint64_t> restored={}) const @EFFECTIVE@
  void RefreshHDR10LinkDepth() @REFRESH@
  bool HasPascalConnector() {
    const auto* connector = drm.GetConnector();
@PASCAL_CONNECTOR@
    return true;
  }
};
int main() {
  // The GUI temporarily uses an 8-bit Dolby carrier at film admission.
  for (auto depth : {10u,12u}) {
    Win gui;
    gui.m_guiDolbyState.before=depth;
    gui.RefreshHDR10LinkDepth(); assert(gui.m_hdr10MaxBpc==depth);
    gui.m_guiDolbyState.owns=false;
    gui.RefreshHDR10LinkDepth(); assert(gui.m_hdr10MaxBpc==8);
    gui.m_guiDolbyState.owns=true;
    gui.m_guiOutputDisplay.edid++;
    gui.RefreshHDR10LinkDepth(); assert(gui.m_hdr10MaxBpc==8);
    gui.m_guiOutputDisplay.edid--;
    gui.m_guiOutputDisplay.connector++;
    gui.RefreshHDR10LinkDepth(); assert(gui.m_hdr10MaxBpc==8);
    gui.m_guiOutputDisplay.connector--;
    gui.m_maxBpc=1;
    gui.RefreshHDR10LinkDepth(); assert(gui.m_hdr10MaxBpc==8);
    gui.m_maxBpc=0; gui.drm.c.limit=8;
    gui.RefreshHDR10LinkDepth(); assert(gui.m_hdr10MaxBpc==8);
    gui.drm.c.limit=16; gui.m_dvState.before=8;
    gui.RefreshHDR10LinkDepth(); assert(gui.m_hdr10MaxBpc==8);
    gui.m_dvState.before.reset(); gui.m_guiDolbyState.wasWide=true;
    gui.RefreshHDR10LinkDepth(); assert(gui.m_hdr10MaxBpc==8);
    gui.m_guiDolbyState.wasWide=false; gui.m_guiDolbyState.hadFormat=true;
    gui.RefreshHDR10LinkDepth(); assert(gui.m_hdr10MaxBpc==8);
    gui.m_guiDolbyState.hadFormat=false; gui.drm.c.type="DP";
    gui.RefreshHDR10LinkDepth(); assert(gui.m_hdr10MaxBpc==depth);
    gui.drm.c.deepColor=false;
    gui.RefreshHDR10LinkDepth(); assert(gui.m_hdr10MaxBpc==0);
  }
  Win w;
  w.m_cb1ConnectorState.before=8; w.m_maxBpc=2;
  w.RefreshHDR10LinkDepth(); assert(w.m_hdr10MaxBpc==10);
  w.m_cb1ConnectorState.before.reset(); w.m_maxBpc=0;
  w.drm.c.guard=true; w.drm.c.current=10;
  w.RefreshHDR10LinkDepth(); assert(w.m_hdr10MaxBpc==8);
  w.drm.c.guard=false; w.drm.c.sdrFormat=5;
  w.RefreshHDR10LinkDepth(); assert(w.m_hdr10MaxBpc==8);
  w.drm.c.sdrFormat=0; w.drm.c.current=8;
  w.m_dvState.before=10; w.m_dvState.wasWide=true; w.m_cb1ConnectorState.before=8;
  w.RefreshHDR10LinkDepth(); assert(w.m_hdr10MaxBpc==8);
  w.m_dvState.before.reset();
  w.m_cb1ConnectorState.before=12;
  w.drm.c.hdr10Guard=2;
  w.RefreshHDR10LinkDepth(); assert(w.m_hdr10MaxBpc==8);
  w.drm.c.packedHDR10=true;
  w.RefreshHDR10LinkDepth(); assert(w.m_hdr10MaxBpc==12);
  w.drm.c.hdr10Guard=0;
  w.RefreshHDR10LinkDepth(); assert(w.m_hdr10MaxBpc==8);
  w.drm.c.type="DP";
  assert(w.HasPascalConnector());
  w.RefreshHDR10LinkDepth(); assert(w.m_hdr10MaxBpc==8);
  w.m_maxBpc=2;
  w.RefreshHDR10LinkDepth(); assert(w.m_hdr10MaxBpc==10);
  w.drm.c.deepColor=false;
  assert(!w.HasPascalConnector());
  w.RefreshHDR10LinkDepth(); assert(w.m_hdr10MaxBpc==0);
  w.drm.c.deepColor=true;
  w.drm.c.type="eDP";
  assert(!w.HasPascalConnector());
  w.RefreshHDR10LinkDepth(); assert(w.m_hdr10MaxBpc==0);
}
""".replace("@MATCH@", gui).replace("@EFFECTIVE@", effective).replace("@REFRESH@", methods[0]).replace("@PASCAL_CONNECTOR@", scanout_guards[0])
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / "wide-hdr-depth"
            result = subprocess.run(["c++", "-std=c++20", "-x", "c++", "-", "-o", str(binary)],
                                    input=program, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            subprocess.run([str(binary)], check=True)
