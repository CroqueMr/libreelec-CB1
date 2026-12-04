"""Exercise the shipped Studio circuit receipt owner with accepted and stale video pages."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_video_source import TREE, body


class StudioCircuitSwitchTests(unittest.TestCase):
    def test_native_managed_receipts_and_owner_scoped_rollback(self):
        source = (TREE / "xbmc/dialogs/DVPlaybackModes.cpp").read_text()
        owner = source[source.index("using PlaybackChoice ="):source.index("const PlaybackChoice* PresentedChoice(")]
        settle = "void CDVPlaybackModes::ServiceStudioCircuitSwitch() " + body(
            source, "void CDVPlaybackModes::ServiceStudioCircuitSwitch()")
        # CircuitPresented has a forward declaration earlier in the dialog.
        route = source[source.index("bool CircuitPresented(CurveCircuit circuit, const VideoProcessingInfo& video)\n{"):
                       source.index("void NotifyCurveSwitchFailure(")]
        program = r'''
#include <atomic>
#include <cassert>
#include <chrono>
#include <memory>
#include <mutex>
#include "cores/VideoPlayer/CB1ToneCurveChoices.h"
#include "cores/VideoPlayer/DVDCodecs/Video/DVPlaybackInfo.h"
#include "cores/VideoProcessingInfo.h"
#include "dvbridge_policy.h"
using namespace CB1::ToneCurves;
enum class StreamHdrType { HDR_TYPE_NONE, HDR_TYPE_HDR10, HDR_TYPE_HDR10PLUS, HDR_TYPE_HLG,
                           HDR_TYPE_DOLBYVISION, HDR_TYPE_COUNT };
constexpr int AVCOL_TRC_SMPTE2084 = 16, AVCOL_TRC_ARIB_STD_B67 = 18;
bool AdaptiveParent(CurveCircuit) { return false; }
int AdaptiveLabel(CurveCircuit) { return 0; }
ROUTE
namespace DVBRIDGE {
struct OutputSelectors {int selector{}; bool operator==(const OutputSelectors&) const = default;};
std::optional<OutputSelectors> activeOutputSelectors;
struct Pending {uint64_t revision{};};
std::optional<Pending> pendingCurveSwitch;
struct Edit {bool access=true;bool AccessAllowed() const{return access;}} studioEdit;
uint64_t frameOutputRevision{},studioOwnerEpoch{};
std::atomic_bool studioWakeRequested{};
std::mutex& OutputSettingsMutex(){static std::mutex m;return m;}
void CancelCurveSwitch(){pendingCurveSwitch.reset();}
unsigned publications{};
void FrameOutputSettings(){++publications;}
}
struct LldvMenuChoice {int preference{};uint32_t connector{};uint64_t edid{};unsigned transportBit{};};
OWNER
struct Player {uint64_t serial=7;bool playing=true;bool IsPlayingVideo()const{return playing;}
  uint64_t PlaybackOpenSerial()const{return serial;}};
using CApplicationPlayer = Player;
auto player = std::make_shared<Player>();
struct Apps {template<class T>auto GetComponent(){return player;}} apps;
struct Cache {uint64_t generation=8;VideoProcessingInfo video;
  uint64_t GetVideoProcessingGeneration()const{return generation;}
  VideoProcessingInfo GetVideoProcessingInfo()const{return video;}} cache;
struct CServiceBroker {static auto& GetDataCacheCore(){return cache;}
  static auto& GetAppComponents(){return apps;}};
struct CDVPlaybackModes {
  static inline StreamHdrType source=StreamHdrType::HDR_TYPE_DOLBYVISION;
  static StreamHdrType SourceType(){return source;}
  static void ServiceStudioCircuitSwitch();
};
SETTLE
int main(){
  using namespace DVBRIDGE;
  const auto reset=[&](CurveSource input, int output, int method=0){
    studioCircuit={}; auto& tx=studioCircuit;
    tx.choice=*FindPlaybackChoice(input,output,method); tx.state="pending";
    tx.serial=player->serial=7; tx.generation=cache.generation=8;
    tx.source=CDVPlaybackModes::source; tx.revision=frameOutputRevision=11; tx.owner=studioOwnerEpoch=5;
    tx.previous={1};tx.candidate={2};activeOutputSelectors=tx.candidate;
    tx.deadline=CircuitClock::now()+std::chrono::seconds(8);
    pendingCurveSwitch.reset();studioEdit.access=true;publications=0;
    cache.video={};auto& v=cache.video;v.informationGeneration=8;
    v.output.stream=20;v.output.picture=99;v.output.revision=110;v.output.selectionRevision=11;
  };
  const auto tick=[] {CDVPlaybackModes::ServiceStudioCircuitSwitch();};
  auto& v=cache.video;auto& tx=studioCircuit;
  reset(CurveSource::Hdr10,0);
  v.outputType=VideoOutputType::HDR10;
  v.output.flags=CDVPlaybackInfo::HDR10;
  v.output.renderingCircuit=41310;
  assert(ChoicePresented(tx.choice,v));
  v.output.renderingCircuit=42629;
  assert(!ChoicePresented(tx.choice,v));
  reset(CurveSource::Sdr,7);
  v.outputType=VideoOutputType::HDR10;
  v.output.renderingCircuit=42629;
  assert(ChoicePresented(tx.choice,v));
  v.output.renderingCircuit=42603;
  assert(!ChoicePresented(tx.choice,v));
  reset(CurveSource::Dv,2);v.outputType=VideoOutputType::SDR;
  v.output.nativeCurveCircuit=int(CurveCircuit::DvKodiDefault);
  v.output.selectionRevision=10;tick();assert(tx.state=="pending");
  v.output.selectionRevision=11;v.output.picture=0;tick();assert(tx.state=="pending");
  v.output.picture=99;tick();assert(tx.state=="presented"&&tx.picture==99&&tx.stream==20);
  reset(CurveSource::Hlg,0);v.outputType=VideoOutputType::SDR;
  v.output.nativeCurveCircuit=int(CurveCircuit::HlgNative);tick();assert(tx.state=="presented");
  reset(CurveSource::Hdr10Plus,5);v.outputType=VideoOutputType::HDR10;
  v.output.nativeCurveCircuit=int(CurveCircuit::Hdr10PlusNative);tick();assert(tx.state=="pending");
  v.outputType=VideoOutputType::HDR10Plus;tick();assert(tx.state=="presented");
  reset(CurveSource::Dv,1,2);v.outputType=VideoOutputType::HDR10Plus;v.profile=5;
  tick();assert(tx.state=="pending");v.output.flags=CDVPlaybackInfo::HDR10PLUS;
  tick();assert(tx.state=="presented");
  reset(CurveSource::Dv,7);tx.lldv=LldvMenuChoice{1,17,50,4};
  v.outputType=VideoOutputType::DolbyVision;v.output.lldv.emplace();
  v.output.lldv->connectorId=17;v.output.lldv->transportBit=4;v.output.lldv->edidGeneration=49;
  tick();assert(tx.state=="pending");v.output.lldv->edidGeneration=50;tick();assert(tx.state=="presented");
  reset(CurveSource::Hlg,1);tx.reprime=true;v.outputType=VideoOutputType::DolbyVision;
  v.output.hdr10AI=true;v.output.effective=DVBRIDGE_MODE_STANDARD;v.tags.transfer=AVCOL_TRC_ARIB_STD_B67;
  ++cache.generation;++v.informationGeneration;pendingCurveSwitch=Pending{11};
  tick();assert(tx.state=="pending"&&tx.generation==9);pendingCurveSwitch.reset();
  tick();assert(tx.state=="presented");
  reset(CurveSource::Dv,4);pendingCurveSwitch=Pending{11};tx.deadline={};
  tick();assert(tx.state=="refused"&&activeOutputSelectors==tx.previous&&!pendingCurveSwitch&&publications==1);
  reset(CurveSource::Dv,4);studioEdit.access=false;
  tick();assert(tx.state=="refused"&&activeOutputSelectors==tx.previous);
  reset(CurveSource::Dv,4);++cache.generation;
  tick();assert(tx.state=="obsolete"&&activeOutputSelectors==tx.previous);
  reset(CurveSource::Dv,4);++player->serial;
  tick();assert(tx.state=="obsolete"&&activeOutputSelectors==tx.candidate&&!publications);
  reset(CurveSource::Dv,4);++frameOutputRevision;++studioOwnerEpoch;
  tick();assert(tx.state=="obsolete"&&activeOutputSelectors==tx.candidate&&!publications);
}
'''.replace("ROUTE", route).replace("OWNER", owner).replace("SETTLE", settle)
        root = Path(__file__).resolve().parents[2]
        engine = Path(os.environ.get("CB1_TEST_ENGINE", root / "CB1"))
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)
            (path / "test.cpp").write_text(program)
            subprocess.run(["c++", "-std=c++20", "-I"+str(TREE / "xbmc"), "-I"+str(engine / "src"),
                            str(path / "test.cpp"), "-o", str(path / "test")], check=True)
            subprocess.run([str(path / "test")], check=True)
