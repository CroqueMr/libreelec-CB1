"""Run persisted Adaptive alias choices and physical-receipt matching from Kodi's sources."""
from pathlib import Path
import json
import subprocess
import tempfile
import unittest

from test_native_video_source import TREE, fixed_tone_peak


class AdaptivePresets(unittest.TestCase):
    def test_profile_reopen_and_live_rollback(self):
        player = TREE / "xbmc" / "cores" / "VideoPlayer"
        source = (player / "DVDCodecs/Video/DVOutputSettings.h").read_text()
        selectors = source[source.index("struct OutputSelectors\n"):source.index("// Caller holds OutputSettingsMutex; no selector-setting callbacks take this lock.")]
        default = source[source.index("inline std::optional<bool> AdaptiveDefault("):source.index("inline void SelectOutputSettings(")]
        bypass = source[source.index("inline std::atomic_bool processingTweaksEnabled"):source.index("inline std::atomic<OutputMode> playbackMode")]
        code = """
#include "CB1ToneCurveLibrary.h"
#include "DVDCodecs/Video/DVOutputTransport.h"
#include "CB1StudioLiveEdit.h"
#include <cassert>
#include <atomic>
#include <mutex>
namespace DVBRIDGE {
enum class HDR10SourceMode { Native };
enum class HLGSourceMode { Native };
enum class SDRSourceMode { Native };
using CurveChoices = decltype(CB1::ToneCurves::Snapshot::assignments);
""" + fixed_tone_peak(source) + """
struct OutputPreferences {
  OutputMode output{};
  OutputTransport transport{};
  HDR10SourceMode hdr10Source{}, hdr10PlusSource{};
  HLGSourceMode hlgSource{};
  SDRSourceMode sdrSource{};
  int method{},lldvFormat{};
  uint64_t revision{1};
  bool hdr10TransportFallback{}, processingTweaks{true};
  CurveChoices curveChoices{};
};
std::mutex& OutputSettingsMutex(){static std::mutex mutex;return mutex;}
""" + bypass + selectors + default + """
}
using namespace CB1::ToneCurves;
using namespace DVBRIDGE;
int main(int argc,char** argv) {
  assert(argc==4);
  Library lib(argv[1]);
  bool authored=std::string(argv[2])=="dv";
  std::string action=argv[3];
  auto c=authored ? CurveCircuit::DvToDvReference : CurveCircuit::Hdr10ToDv;
  const auto saved=lib.ReadPreset(c);
  assert(saved);
  const auto legacy=authored?5:2;
  const auto parent=authored?0:1;
  const auto override=saved->recipe?std::optional{saved->recipe->adaptive()}:std::optional<bool>{};
  if(action=="old") {
    assert(!override && saved->assigned==25);
    assert(AdaptiveDefault(authored,legacy,override)==true && AdaptiveDefault(authored,parent,override)==false);
    if(authored) assert(AdaptiveDefault(true,3,{})==true);
    assert(!AdaptiveDefault(authored,7,override));
    assert(lib.SavePreset(c,PresetChoice::Adaptive())==Result::Ok);
  } else if(action=="temporary") {
    assert(override==true && saved->assigned==25);
    assert(AdaptiveDefault(authored,parent,override)==true);
    auto& active=activeOutputSelectors.emplace();
    active.AdaptiveFor(authored)=true;
    auto recipe=authored?CurveRecipe::AuthoredReference:CurveRecipe::GeneratedReference;
    BeginCurveSwitch(8,0,0,false,0,0,false,recipe);
    active.AdaptiveFor(authored)=false;
    ArmCurveSwitch(27);
    assert(!CurveSwitchMatches(8,27,0,0,CurveRecipe::AuthoredAdaptive,27));
    assert(!CurveSwitchMatches(8,27,0,0,recipe,26));
    assert(!FinishCurveSwitch(8,27,true));
    assert(FinishCurveSwitch(8,27,false) && activeOutputSelectors->AdaptiveFor(authored));
    assert(lib.SavePreset(c,PresetChoice::User(25,4))==Result::Conflict);
  } else if(action=="none") {
    assert(override==true && saved->assigned==25);
    assert(lib.SavePreset(c,{})==Result::Ok);
  } else {
    assert(override==false && saved->assigned==0);
    assert(AdaptiveDefault(authored,legacy,override)==false);
  }
}
"""
        with tempfile.TemporaryDirectory() as working:
            work = Path(working)
            fixture = work / "adaptive.cpp"
            fixture.write_text(code)
            binary = work / "adaptive"
            subprocess.run(["g++", "-std=c++20", "-I", str(player), str(fixture), "-lpcre2-8", "-ltinyxml2", "-o", str(binary)], check=True)
            profile = work / "profile.json"
            profile.write_text(json.dumps({
                "version": 2,
                "curves": [{"id": 25, "revision": 3, "route": 3, "name": "Film", "targetNits": 1000,
                            "points": [[0, 0], [100, 80], [10000, 1000]]}],
                "assignments": {"dv-dv-reference": 25, "hdr10-dv": 25},
            }))
            for source_name in ("dv", "hdr10"):
                for action in ("old", "temporary", "none", "restart"):
                    subprocess.run([binary, profile, source_name, action], check=True)
