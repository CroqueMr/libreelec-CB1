"""Check Quick Switch targets, presentation receipts and lab-only Settings actions."""
from pathlib import Path
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

from test_native_video_source import TREE, body


def selector_program():
    ui = (TREE / "xbmc/dialogs/DVPlaybackModes.cpp").read_text()

    def unit(prefix):
        start = ui.index(prefix)
        signature = ui[start:ui.index("{", start)]
        return signature + body(ui, signature)

    target = unit("double CurveTarget(")
    signature = "bool CircuitPresented(CurveCircuit circuit, const VideoProcessingInfo& video)"
    presented = signature + body(ui, signature + "\n{")
    availability = unit("bool CurveCircuitAvailable(")
    avail = availability[:availability.index("  if (circuit==CurveCircuit::Hdr10PlusNative")]
    return '''
#include "cores/VideoPlayer/CB1ToneCurveChoices.h"
#include "cores/VideoProcessingInfo.h"
#include <cassert>
using namespace CB1::ToneCurves;
enum { AVCOL_TRC_SMPTE2084=16, AVCOL_TRC_ARIB_STD_B67=18 };
enum { DVBRIDGE_MODE_STANDARD=1,DVBRIDGE_MODE_HDR10_BASIC=2,DVBRIDGE_MODE_HDR10_EXPERT=3,
       DVBRIDGE_MODE_MASTER_REFERENCE=5,DVBRIDGE_MODE_HDR10PLUS=6 };
struct CDVPlaybackInfo {enum {SDR=32};};
namespace DVBRIDGE { struct OutputPreferences {int expertPeak=1000;}; }
struct Config {int target_nits=1000;};
Config BaseCurveConfig(bool,bool,const DVBRIDGE::OutputPreferences&){return {};}
struct UnavailableLldvTarget {float peak{};};
UnavailableLldvTarget ReadLldvProfileTarget(const DVBRIDGE::OutputPreferences&,bool){return {};}
struct Cache {VideoProcessingInfo value;VideoProcessingInfo GetVideoProcessingInfo() const{return value;}};
struct Win {virtual ~Win()=default;};
namespace KODI::WINDOWING::GBM {struct CWinSystemGbmGLESContext:Win{
  bool gpu=true;bool ToneCurveGPUAvailable()const{return gpu;}
};}
struct CServiceBroker {
  static inline Cache cache;static inline KODI::WINDOWING::GBM::CWinSystemGbmGLESContext win;
  static auto& GetDataCacheCore(){return cache;}static Win* GetWinSystem(){return &win;}
};
'''+unit("bool AdaptiveParent(")+unit("int AdaptiveLabel(")+unit("bool PresetOnly(")+presented+target+'''
#define CB1_HAS_HDR10_AI
#define HAVE_GBM
#define HAS_GLES 3
'''+avail+'''return false;}
int main(){
  static_assert(!AdaptivePresetLab);
  constexpr std::array circuits{CurveCircuit::Hdr10ToDv,CurveCircuit::HlgToDv,CurveCircuit::Hdr10PlusToDv};
  auto& v=CServiceBroker::cache.value;
  v.outputType=VideoOutputType::DolbyVision;v.output.stream=2;v.output.revision=4;
  v.informationGeneration=9;v.output.effective=DVBRIDGE_MODE_STANDARD;v.output.hdr10AI=true;
  for (size_t i=0;i<circuits.size();++i){
    const auto c=circuits[i];
    v.tags.transfer=i==1?AVCOL_TRC_ARIB_STD_B67:AVCOL_TRC_SMPTE2084;v.output.hdr10PlusDV=i==2;
    assert(CurveTarget(c,{})==(LAB ? 10000 : 1000));
    for (auto r:circuits) assert(CircuitPresented(r,v)==(LAB && r==c));
    v.output.nativeCurveGeometry={};assert(!CurveCircuitAvailable(c));
    v.output.nativeCurveGeometry=true;assert(CurveCircuitAvailable(c)==bool(LAB));
    CServiceBroker::win.gpu=false;assert(!CurveCircuitAvailable(c));CServiceBroker::win.gpu=true;
    v.output.lldv.emplace();assert(!CircuitPresented(c,v));v.output.lldv.reset();
  }
}
'''


class GeneratedSelectorTests(unittest.TestCase):
    def test_inherited_generated_curve_respects_product_gate(self):
        runtime = (TREE / "xbmc/cores/VideoPlayer/CB1ToneCurveRuntime.h").read_text()
        signature = "inline std::optional<CurveCircuit> GeneratedDVCircuit(bool plus, bool hlg, DVBRIDGE::HDR10SourceMode mode)"
        program = r'''
#include "cores/VideoPlayer/CB1ToneCurveChoices.h"
#include <cassert>
#include <fstream>
#include <iterator>
namespace DVBRIDGE { enum class HDR10SourceMode { Native=0, ReferenceDV=1, HDR10PlusDV=3 }; }
namespace CB1::ToneCurves {
''' + signature + body(runtime, signature) + r'''
}
using namespace CB1::ToneCurves;
int main(int argc, char** argv) {
  assert(argc == 2);
  const std::string file=argv[1];
  const std::string profile=R"({"version":2,"lastId":1,"curves":[{"id":1,"revision":1,"name":"Saved HDR","route":3,"targetNits":10000,"points":[[0,0],[100,60],[10000,10000]]}],"assignments":{"hdr10-dv":1,"hdr10plus-dv":1,"hlg-dv":1}})";
  std::ofstream(file) << profile;
  Snapshot state;
  assert(Library(file).Read(state));
  using Mode=DVBRIDGE::HDR10SourceMode;
  const std::array requests{GeneratedDVCircuit(false,false,Mode::ReferenceDV),
                            GeneratedDVCircuit(true,false,Mode::HDR10PlusDV),
                            GeneratedDVCircuit(false,true,Mode::ReferenceDV)};
  for (auto circuit : requests) {
    assert(circuit.has_value() == bool(LAB));
    if (circuit) assert(state.Assigned(*circuit) && state.Assigned(*circuit)->id == 1);
  }
  for (auto circuit : {CurveCircuit::Hdr10ToDv,CurveCircuit::Hdr10PlusToDv,CurveCircuit::HlgToDv})
    assert(state.Assigned(circuit) && state.Assigned(circuit)->id == 1);
  assert(!GeneratedDVCircuit(false,false,Mode::Native));
  std::ifstream input(file);
  assert(std::string(std::istreambuf_iterator<char>(input),{}) == profile);
}
'''
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            source, binary = path / "runtime.cpp", path / "runtime"
            source.write_text(program)
            for flag in (0, 1):
                with self.subTest(generated_lab=flag):
                    subprocess.run([
                        "c++", "-std=c++20", "-I" + str(TREE / "xbmc"),
                        f"-DLAB={flag}", f"-DCB1_GENERATED_CURVE_LAB={flag}",
                        str(source), "-lpcre2-8", "-ltinyxml2", "-o", str(binary),
                    ], check=True)
                    subprocess.run([str(binary), str(path / "profile.json")], check=True)

    def test_selector_target_availability_and_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            source = path / "selector.cpp"
            binary = path / "selector"
            source.write_text(selector_program())
            for flag in (0, 1):
                with self.subTest(generated_lab=flag):
                    subprocess.run([
                        "c++", "-std=c++20", "-I" + str(TREE / "xbmc"),
                        f"-DLAB={flag}", f"-DCB1_GENERATED_CURVE_LAB={flag}",
                        str(source), "-o", str(binary),
                    ], check=True)
                    subprocess.run([str(binary)], check=True)

    def test_circuit_profiles_follow_catalogue_and_build_flag(self):
        settings = ET.parse(TREE / "system/settings/settings.xml")
        action = settings.find(".//setting[@id='dvbridge.circuitprofiles']")
        self.assertIsNotNone(action)
        self.assertIsNone(action.find("dependencies"))
        service = (TREE / "xbmc/cores/VideoPlayer/CB1ProcessingService.h").read_text()
        ui = (TREE / "xbmc/dialogs/DVPlaybackModes.cpp").read_text()
        program = r'''
#include "cores/VideoPlayer/CB1ToneCurveChoices.h"
#include <cassert>
using namespace CB1::ToneCurves;
namespace ToneCurves = CB1::ToneCurves;
struct CDVPlaybackModes {
  static auto DefaultDolbyVisionTransport() { return DVBRIDGE::OutputTransport::Auto; }
};
bool Visible(CurveCircuit circuit) VISIBLE
std::vector<PlaybackChoice> CircuitProfileChoices(const nlohmann::json& assignments) CHOICES
int main(){
  nlohmann::json assignments=nlohmann::json::object();
  for(const auto& c:CIRCUITS)if(Visible(c.circuit))assignments[c.key]=0;
  const auto choices=CircuitProfileChoices(assignments);
  assert(choices.size()==assignments.size());
  unsigned generated=0;
  for(const auto& choice:choices){
    assert(choice.circuit && !choice.adaptive && assignments.contains(Describe(*choice.circuit)->key));
    generated+=IsGeneratedDVCurveCircuit(*choice.circuit);
  }
  assert(generated==(LAB?3:0));
}
'''.replace("VISIBLE", body(service, "static bool Visible(")).replace(
            "CHOICES", body(ui, "std::vector<CB1::ToneCurves::PlaybackChoice> CircuitProfileChoices("))
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "menu.cpp"
            binary = Path(directory) / "menu"
            source.write_text(program)
            for flag in (0, 1):
                with self.subTest(generated_lab=flag):
                    subprocess.run(["c++", "-std=c++20", "-I" + str(TREE / "xbmc"),
                                    f"-DLAB={flag}", f"-DCB1_GENERATED_CURVE_LAB={flag}",
                                    str(source), "-o", str(binary)], check=True)
                    subprocess.run([str(binary)], check=True)


if __name__ == "__main__":
    unittest.main()
