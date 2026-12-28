"""Run native-curve draw receipts and HDR10 wire decisions from the shipped C++."""
import unittest

from test_ai_reentry import execute
from test_native_video_source import TREE, body


def native_telemetry_declarations():
    header = (TREE / 'xbmc/windowing/gbm/WinSystemGbmGLESContext.h').read_text()
    circuits = (TREE / 'xbmc/cores/VideoPlayer/CB1ToneCurveLibrary.h').read_text()
    choices = (TREE / 'xbmc/cores/VideoPlayer/CB1ToneCurveChoices.h').read_text()
    return ("namespace CB1::ToneCurves { enum class CurveCircuit " +
            body(circuits, 'enum class CurveCircuit') +
            "; inline constexpr bool IsKodiDefaultPQ(CurveCircuit circuit) " +
            body(choices, 'bool IsKodiDefaultPQ(') + " }\nstruct NativeCurveFrame " +
            body(header, 'struct NativeCurveFrame') + ";\nstd::optional<NativeCurveFrame> m_nativeCurveAccepted;\n"
            "bool lab=false; bool HDR10PlusCurveLab(){return lab;}"
            """
namespace DVBRIDGE { enum class OutputRoute {Vanilla, NativeDV}; }
struct { DVBRIDGE::OutputRoute route{}; int reason{}; } m_dvSelection;
struct CDVPlaybackInfo { static int ReasonLabel(int reason){return reason;} };
""")


class NativeToneCurveReceipt(unittest.TestCase):
    def test_hdr10plus_metadata_and_receipt_follow_native_output(self):
        source=(TREE/'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text()
        header=(TREE/'xbmc/windowing/gbm/WinSystemGbmGLESContext.h').read_text()
        render=body(source,'void CWinSystemGbmGLESContext::PresentFrame(')
        receipt=render[render.index('const auto* curve = m_nativeCurveAccepted'):]
        receipt=receipt[:receipt.index(';')+1]
        metadata=render[render.index('const bool changedPQ ='):]
        metadata=metadata[:metadata.index(';')+1]
        execute(r'''
#include <cassert>
#include <cstdint>
#include <string>
#include <optional>
namespace CB1::ToneCurves {
enum class CurveCircuit {SdrDefault,Hdr10Native,HlgNative,Hdr10PlusKodiDefault,DvKodiDefault,Hdr10PlusNative};
bool IsKodiDefaultPQ(CurveCircuit c){return c==CurveCircuit::Hdr10PlusKodiDefault||c==CurveCircuit::DvKodiDefault;}
bool IsNativePQ(CurveCircuit c){return c==CurveCircuit::Hdr10Native||IsKodiDefaultPQ(c);}
}
using Circuit=CB1::ToneCurves::CurveCircuit;
enum class VideoOutputType {SDR,HLG,HDR10,HDR10Plus};
struct W {
 struct NativeCurveFrame FRAME;
 std::optional<NativeCurveFrame> m_nativeCurveAccepted,m_nativeCurveDraw;
 bool lab=false;bool HDR10PlusCurveLab()const{return lab;}
 const NativeCurveFrame* receipt(uint64_t generation,VideoOutputType outputType)const{ RECEIPT return curve; }
 bool metadataNeeded()const{ METADATA return changedPQ; }
};
int main(){
 W w;w.m_nativeCurveDraw.emplace();auto& draw=*w.m_nativeCurveDraw;
 draw.circuit=Circuit::Hdr10PlusNative;draw.generation=1;draw.curveId=42;draw.profileRevision=13;draw.pixelsChanged=true;
 assert(w.metadataNeeded()); // First regenerated dynamic frame must clear original CLL/FALL.
 assert(!w.receipt(1,VideoOutputType::HDR10Plus)); // Not yet committed.
 w.m_nativeCurveAccepted=draw;
 assert(w.receipt(1,VideoOutputType::HDR10Plus));
 assert(!w.receipt(1,VideoOutputType::HDR10)&&!w.receipt(2,VideoOutputType::HDR10Plus));
 draw.pixelsChanged=false;draw.curveId=draw.profileRevision=0;
 assert(w.metadataNeeded()); // Restore original metadata in the same raw-frame commit.
 w.m_nativeCurveAccepted=draw;assert(!w.metadataNeeded());
 // The lab-off observation records the actual fallback signal, without claiming a profile.
 assert(w.receipt(1,VideoOutputType::HDR10Plus) && w.receipt(1,VideoOutputType::HDR10) && w.receipt(1,VideoOutputType::SDR));
 assert(!w.receipt(1,VideoOutputType::HLG) && !w.receipt(2,VideoOutputType::HDR10));
 w.lab=true;assert(!w.receipt(1,VideoOutputType::HDR10));w.lab=false;
 w.m_nativeCurveAccepted->profileRevision=13;assert(!w.receipt(1,VideoOutputType::SDR));
 w.m_nativeCurveDraw.reset();assert(!w.metadataNeeded());
}
'''.replace('FRAME;',body(header,'struct NativeCurveFrame')+';')
   .replace(' RECEIPT ',receipt).replace(' METADATA ',metadata))

    def test_exact_frame_and_profile_after_the_real_flip(self):
        folder = TREE / 'xbmc/windowing/gbm'
        source = (folder / 'WinSystemGbmGLESContext.cpp').read_text()
        header = (folder / 'WinSystemGbmGLESContext.h').read_text()
        execute(r"""
#include <chrono>
#include <atomic>
#include <cassert>
#include <cstdint>
#include <memory>
#include <optional>
#include <string>
namespace CB1::ToneCurves { enum class CurveCircuit { SdrDefault, Hdr10Native, HlgNative, Hdr10PlusKodiDefault, DvKodiDefault, Hdr10PlusNative, Other };
 bool IsKodiDefaultPQ(CurveCircuit c){return c==CurveCircuit::Hdr10PlusKodiDefault||c==CurveCircuit::DvKodiDefault;}
 bool TracePeakLookahead(){return false;} }
constexpr int LOGINFO=0;
struct CLog { template<class... Args> static void Log(int, Args&&...){assert(false);} };
using Circuit = CB1::ToneCurves::CurveCircuit;
namespace KODI::UTILS { enum class Eotf { TRADITIONAL_SDR, PQ, HLG }; }
using Eotf = KODI::UTILS::Eotf;
namespace KODI::RENDERING::CAPTURE {
 struct AnalyzerKey {uint64_t generation,stream,selection,curve,revision;};
 struct {bool active=false;bool Active()const{return active;}} analyzer;
 auto& VideoAnalyzer(){return analyzer;}
}
namespace DVBRIDGE {
 std::atomic<uint64_t> curveSwitchReceipt{31};
 uint64_t studioRevision{};
 bool StudioDraftMatches(uint64_t gen,uint64_t sel,uint64_t rev){
   return gen==5 && sel!=0 && sel==rev && rev==studioRevision;
 }
 uint64_t requestedId=42, requestedRevision=13;
 bool CurveSwitchMatches(uint64_t, uint64_t revision, uint64_t id, uint64_t profileRevision){
  return curveSwitchReceipt!=revision || (requestedId==id && requestedRevision==profileRevision);}
}
struct Cache { uint64_t generation=5; auto GetVideoProcessingGeneration() const {return generation;} };
struct CServiceBroker { static Cache& GetDataCacheCore(){static Cache c;return c;} };
struct Source {
 bool StaticPQBase(bool dolby)const{return dolby?dv:!dv;}
 uint64_t generation=5, serial=7;bool plus=false,dv=false;
 auto Generation() const{return generation;}auto Serial() const{return serial;}
 bool HDR10Plus() const{return plus;}bool HasDolbyVision() const{return dv;}
};
int receipts=0; bool success=false;
bool FinishOutputCurveSwitch(uint64_t generation,uint64_t revision,bool accepted){
 if(generation!=CServiceBroker::GetDataCacheCore().generation || !revision || revision!=DVBRIDGE::curveSwitchReceipt)return false;
 ++receipts;success=accepted;DVBRIDGE::curveSwitchReceipt=0;return true;
}
struct W {
 struct NativeCurveFrame FRAME;
 struct { Circuit circuit{}; std::chrono::steady_clock::time_point nextRead{}; } m_nativeKodiPQ;
 uint64_t m_plusDraw{};bool m_plusWaiting{};int m_plusBlockedReason{};std::atomic<int> m_plusUIReason{};
 struct { bool packet{}; } m_plusTap;
 bool lab=false;bool HDR10PlusCurveLab()const{return lab;}
 bool NativePlusReady()const{assert(!m_nativeCurveDraw || m_nativeCurveDraw->circuit!=Circuit::Hdr10PlusNative);return true;}
 bool HDR10PlusCurveBlocked(uint64_t,uint64_t)const{assert(false);return false;}
 void BlockHDR10PlusCurve(uint64_t,uint64_t,int){assert(false);}
 int ReadNativeKodiPQReason()const{return 0;}
 struct { bool Captured()const{return false;} } m_dvState;
 bool m_dvFrame{},m_hdrConversion{},m_dvOrdinaryFrame{},m_dvActivating{};
 bool NativeKodiPQReady(uint64_t, Circuit) const{return true;}
 void RecordNativeKodiPQ(NativeCurveFrame&){}
 std::optional<NativeCurveFrame> m_nativeCurveDraw,m_nativeCurveAccepted;
 struct {
  unsigned calls{};
  void Presented(const KODI::RENDERING::CAPTURE::AnalyzerKey& key,uint64_t serial,bool accepted){
   ++calls;
   assert(accepted && serial==7 && key.generation==5 && key.stream==5 &&
          key.selection==32 && key.curve==42 && key.revision==13);
  }
 } m_nativeAnalyzer;
 std::optional<int> m_nativeStudioPeak=1;
 std::shared_ptr<Source> m_videoSourceSideData=std::make_shared<Source>();
 struct { unsigned polls{}; void Poll() { ++polls; } } m_managedStudio;
 bool m_studioCapturePending{}, m_studioCaptureAccepted{};
 bool m_videoFrameRendered{}, m_nativePairReady{}, m_nativeSourceStaged{}, m_dvStopPending{}, m_nativeCurveFrameAbandoned{}; Eotf signal=Eotf::PQ; Eotf GetEotf()const{return signal;}
 void StageNativeToneCurve(uint64_t generation,uint64_t serial,uint64_t selectionRevision,
                           uint64_t curveId,uint64_t profileRevision,const std::string& name,
                           Circuit circuit,bool pixelsChanged,bool curveAvailable,
                           uint64_t resourceRevision=0) STAGE
 bool NativeToneCurveWasAccepted(uint64_t generation,Circuit circuit,uint64_t id,uint64_t profileRevision,
                                uint64_t resourceRevision=0)const WAS
 bool NativeCurveFrameCurrent()const CURRENT
 void AbandonNativeToneCurveFrame() ABANDON
 bool RejectNativeToneCurve(uint64_t generation,uint64_t selectionRevision) REJECT
 void TickGuiOutput(){}
 void BeginFrame(){ BEGIN }
 void Present(int& flips){ PRESENT ++flips; }
 bool CanPresentNativeCurve() CAN
 bool NativeCurveSignalMatches()const SIGNAL
 bool CompleteNativeCurveFrame(bool accepted) COMPLETE
};
int main(){
 W w;
 auto draw=[&](unsigned serial,unsigned selection=31,unsigned id=42,unsigned profile=13,bool changed=true){
   w.StageNativeToneCurve(5,serial,selection,id,profile,"Film",Circuit::Hdr10Native,changed,true);};
 draw(7);assert(!w.m_nativeStudioPeak && !w.NativeToneCurveWasAccepted(5,Circuit::Hdr10Native,42,13));
 assert(!w.CompleteNativeCurveFrame(true)); // Previous GUI still has an old source pointer.
 w.m_nativeSourceStaged=true;
 assert(w.NativeCurveFrameCurrent());
 w.m_videoSourceSideData->serial=8;assert(!w.CompleteNativeCurveFrame(true));
 w.m_videoSourceSideData->serial=7;CServiceBroker::GetDataCacheCore().generation=6;
 assert(!w.CompleteNativeCurveFrame(false));assert(receipts==0);
 CServiceBroker::GetDataCacheCore().generation=5;DVBRIDGE::curveSwitchReceipt=32;
 assert(!w.CompleteNativeCurveFrame(true));assert(receipts==0);
 draw(7,32,42,14);w.m_nativeSourceStaged=true;
 assert(!w.CompleteNativeCurveFrame(true)); // Wrong actual LUT revision.
 assert(w.m_nativeAnalyzer.calls==0);
 KODI::RENDERING::CAPTURE::VideoAnalyzer().active=true;
 draw(7,32);w.m_nativeSourceStaged=true;assert(w.CompleteNativeCurveFrame(true));
 assert(w.m_nativeAnalyzer.calls==1);
 KODI::RENDERING::CAPTURE::VideoAnalyzer().active=false;
 assert(receipts==1 && success && w.m_nativeCurveAccepted->curveId==42);assert(!w.m_nativeCurveDraw && !w.CompleteNativeCurveFrame(true));
 // Handoff returns before player information is published. Only the physical receipt counts.
 int flips=0;
 w.m_nativeStudioPeak=2;w.m_nativePairReady=true;w.BeginFrame();
 assert(!w.m_nativePairReady);w.Present(flips);assert(flips==1 && !w.m_nativeStudioPeak);
 DVBRIDGE::curveSwitchReceipt=91;
 assert(!w.RejectNativeToneCurve(4,91));w.Present(flips);assert(flips==2);
 assert(w.RejectNativeToneCurve(5,91));w.m_nativeSourceStaged=true; // renderer reported no video
 w.m_videoSourceSideData.reset();w.Present(flips);w.Present(flips);assert(flips==2);
 assert(w.m_managedStudio.polls == 4);
 assert(w.NativeToneCurveWasAccepted(5,Circuit::Hdr10Native,42,13));
 w.BeginFrame();w.Present(flips);assert(flips==3); // next GUI-only or restore frame passes normally
 w.AbandonNativeToneCurveFrame();w.Present(flips);assert(flips==3);
 w.BeginFrame();w.Present(flips);assert(flips==4);
 w.m_videoSourceSideData=std::make_shared<Source>();receipts=1;
 assert(w.NativeToneCurveWasAccepted(5,Circuit::Hdr10Native,42,13));
 assert(!w.NativeToneCurveWasAccepted(6,Circuit::Hdr10Native,42,13));
 assert(!w.NativeToneCurveWasAccepted(5,Circuit::SdrDefault,42,13));
 assert(!w.NativeToneCurveWasAccepted(5,Circuit::Hdr10Native,41,13));
 assert(!w.NativeToneCurveWasAccepted(5,Circuit::Hdr10Native,42,14));
 DVBRIDGE::curveSwitchReceipt=33;DVBRIDGE::requestedId=100;DVBRIDGE::requestedRevision=3;
 draw(7,33,100,3,false);w.m_nativeSourceStaged=true; // Real draw of same paused frame.
 assert(w.CompleteNativeCurveFrame(false));assert(receipts==2 && !success && w.m_nativeCurveAccepted->curveId==42);
 assert(w.NativeToneCurveWasAccepted(5,Circuit::Hdr10Native,42,13));
 assert(!w.NativeToneCurveWasAccepted(5,Circuit::Hdr10Native,100,3));
 DVBRIDGE::curveSwitchReceipt=34;DVBRIDGE::requestedId=0;DVBRIDGE::requestedRevision=0;
 draw(7,34,0,0,false);w.m_nativeSourceStaged=true;
 w.signal=Eotf::HLG;assert(!w.NativeCurveSignalMatches());w.signal=Eotf::PQ;
 w.m_videoSourceSideData->plus=true;assert(w.NativeCurveSignalMatches());w.m_videoSourceSideData->plus=false;
 w.m_videoSourceSideData->dv=true;assert(w.NativeCurveSignalMatches());w.m_videoSourceSideData->dv=false;
 assert(w.CompleteNativeCurveFrame(true));assert(receipts==3 && success && !w.m_nativeCurveAccepted->curveId);
 w.StageNativeToneCurve(5,7,35,0,0,"",Circuit::SdrDefault,false,false);
 w.m_nativeSourceStaged=true;assert(!w.NativeCurveSignalMatches());w.signal=Eotf::TRADITIONAL_SDR;assert(w.NativeCurveSignalMatches());
 w.m_nativeCurveDraw.reset();assert(!w.CompleteNativeCurveFrame(true));
 // HDR10 Native remains static PQ when its source carries per-picture Dolby metadata.
 w.signal=Eotf::PQ;draw(7,1,42,13,true);w.m_nativeSourceStaged=true;
 w.m_videoSourceSideData->dv=true;assert(w.CanPresentNativeCurve());w.m_videoSourceSideData->dv=false;
 // HLG admission follows its actual carrier.
 w.signal=Eotf::HLG;
 for(auto signal : {Eotf::PQ,Eotf::TRADITIONAL_SDR,Eotf::HLG}){
   w.signal=signal;
   w.StageNativeToneCurve(5,7,1,50,3,"HLG",Circuit::HlgNative,true,true);
   w.m_nativeSourceStaged=true;
   assert(w.NativeCurveSignalMatches()==(signal==Eotf::HLG));
   if(signal==Eotf::HLG){
      w.m_videoSourceSideData->plus=true;assert(w.NativeCurveSignalMatches());w.m_videoSourceSideData->plus=false;
      w.m_videoSourceSideData->dv=true;assert(w.NativeCurveSignalMatches());w.m_videoSourceSideData->dv=false;
      assert(w.CanPresentNativeCurve());
      w.CompleteNativeCurveFrame(true);assert(w.NativeToneCurveWasAccepted(5,Circuit::HlgNative,50,3));
   } else assert(!w.CanPresentNativeCurve());
 }
 // Ordinary Kodi HLG->SDR may continue, its curve is unavailable.
 w.signal=Eotf::TRADITIONAL_SDR;
 w.StageNativeToneCurve(5,7,1,0,0,"",Circuit::HlgNative,false,false);
 w.m_nativeSourceStaged=true;assert(w.CanPresentNativeCurve());
 w.CompleteNativeCurveFrame(true);assert(!w.m_nativeCurveAccepted->curveAvailable);
 // No switch is armed at Kodi startup. The default revision is 1.
 w.StageNativeToneCurve(5,7,1,0,0,"",Circuit::Hdr10Native,false,false);
 w.m_nativeSourceStaged=true;assert(w.CanPresentNativeCurve());
 assert(!w.CompleteNativeCurveFrame(true) && w.m_nativeCurveAccepted->generation==5 &&
        w.m_nativeCurveAccepted->selectionRevision==1 && !w.m_nativeCurveAccepted->curveAvailable);
 // HDR10 played on an SDR display. Only None is admissible, even with an identity LUT.
 DVBRIDGE::curveSwitchReceipt=36;DVBRIDGE::requestedId=50;DVBRIDGE::requestedRevision=3;
 draw(7,36,50,3,false);w.m_nativeSourceStaged=true;
 assert(!w.CanPresentNativeCurve() && !success && !w.m_nativeCurveDraw);
 // Inherited profile refused by renderer, pending transaction now targets None.
 DVBRIDGE::curveSwitchReceipt=37;DVBRIDGE::requestedId=0;DVBRIDGE::requestedRevision=0;
 w.StageNativeToneCurve(5,7,37,0,0,"",Circuit::Hdr10Native,false,false);
 w.m_nativeSourceStaged=true;CServiceBroker::GetDataCacheCore().generation=6;
 assert(!w.CanPresentNativeCurve());
 CServiceBroker::GetDataCacheCore().generation=5;
 assert(w.CanPresentNativeCurve() && w.CompleteNativeCurveFrame(true) && success &&
        !w.m_nativeCurveAccepted->curveId && !w.m_nativeCurveAccepted->curveAvailable);
 // The same saved profile may be rebuilt for different source mastering or runtime config.
 w.signal=Eotf::PQ;
 w.StageNativeToneCurve(5,7,1,42,13,"Film",Circuit::Hdr10Native,true,true,100);
 w.m_nativeSourceStaged=true;assert(w.CanPresentNativeCurve());
 w.CompleteNativeCurveFrame(true);
 assert(w.NativeToneCurveWasAccepted(5,Circuit::Hdr10Native,42,13,100));
 w.StageNativeToneCurve(5,7,1,42,13,"Film",Circuit::Hdr10Native,true,true,101);
 w.m_nativeSourceStaged=true;assert(w.CanPresentNativeCurve());
 assert(!w.NativeToneCurveWasAccepted(5,Circuit::Hdr10Native,42,13,101));
 w.CompleteNativeCurveFrame(false);
 assert(w.NativeToneCurveWasAccepted(5,Circuit::Hdr10Native,42,13,100));
 assert(!w.NativeToneCurveWasAccepted(5,Circuit::Hdr10Native,42,13,101));
 w.StageNativeToneCurve(5,7,1,42,13,"Film",Circuit::Hdr10Native,true,true,101);
 w.m_nativeSourceStaged=true;assert(w.CanPresentNativeCurve());
 w.CompleteNativeCurveFrame(true);
 assert(w.NativeToneCurveWasAccepted(5,Circuit::Hdr10Native,42,13,101));
 assert(!w.NativeToneCurveWasAccepted(5,Circuit::Hdr10Native,42,13,100));
 // Stale read-only HDR10+ observations must not veto an ordinary movie frame.
 w.StageNativeToneCurve(5,8,1,0,0,"",Circuit::Hdr10PlusNative,false,false);
 w.m_nativeStudioPeak=1;
 assert(w.CanPresentNativeCurve() && !w.m_nativeCurveDraw && !w.m_nativeStudioPeak);
 // A stale edited profile must still be rejected, even when the lab is off.
 w.StageNativeToneCurve(5,8,1,42,13,"Film",Circuit::Hdr10PlusNative,true,true);
 assert(!w.CanPresentNativeCurve());
 // The lab-on switch remains strict even for an unmodified draw.
 w.lab=true;w.StageNativeToneCurve(5,8,1,0,0,"",Circuit::Hdr10PlusNative,false,false);
 assert(!w.CanPresentNativeCurve());
 // A volatile revision must be owned by the native Studio session, never an
 // invented persisted profile ID.
 DVBRIDGE::studioRevision=102;
 draw(7,101,0,101,true);w.m_nativeSourceStaged=true;
 assert(!w.NativeCurveFrameCurrent());
 draw(7,102,0,102,true);w.m_nativeSourceStaged=true;
 assert(w.NativeCurveFrameCurrent());
 w.CompleteNativeCurveFrame(true);
 assert(w.NativeToneCurveWasAccepted(5,Circuit::Hdr10Native,0,102));
}
""".replace('FRAME;', body(header, 'struct NativeCurveFrame')+';')
   .replace(' STAGE', ' '+body(source,'void CWinSystemGbmGLESContext::StageNativeToneCurve('))
   .replace(' WAS',' '+body(source,'bool CWinSystemGbmGLESContext::NativeToneCurveWasAccepted('))
   .replace(' CURRENT',' '+body(source,'bool CWinSystemGbmGLESContext::NativeCurveFrameCurrent('))
   .replace(' ABANDON',' '+body(header,'void AbandonNativeToneCurveFrame('))
   .replace(' REJECT',' '+body(source,'bool CWinSystemGbmGLESContext::RejectNativeToneCurve('))
   .replace(' BEGIN',body(source,'bool CWinSystemGbmGLESContext::BeginRender(')[1:].split('#ifdef CB1_HAS_HDR10_AI')[0])
   .replace(' PRESENT',body(source,'void CWinSystemGbmGLESContext::PresentFrame(')[1:].split('// Keep the last scanout')[0].replace('#ifdef HAVE_DVBRIDGE',''))
   .replace(' CAN',' '+body(source,'bool CWinSystemGbmGLESContext::CanPresentNativeCurve('))
   .replace(' SIGNAL',' '+body(source,'bool CWinSystemGbmGLESContext::NativeCurveSignalMatches('))
   .replace(' COMPLETE',' '+body(source,'bool CWinSystemGbmGLESContext::CompleteNativeCurveFrame(')))

    def test_hdr10_static_candidate_lifetime_and_source_restore(self):
        folder = TREE / 'xbmc/windowing/gbm'
        source = (folder / 'WinSystemGbm.cpp').read_text()
        header = (folder / 'WinSystemGbm.h').read_text()
        execute(r"""
#include <cassert>
#include <cstdint>
#include <cstring>
#include <memory>
#include <optional>
#include <string_view>
#include <utility>
namespace KODI::UTILS { enum class Eotf { PQ, SDR }; }
struct hdr_output_metadata { struct {unsigned max_cll{}, max_fall{}, max_display_mastering_luminance{1000}, eotf{2};}hdmi_metadata_type1; };
struct CDRMPropertyBlob {
 static inline unsigned alloc=0;static inline bool fail=false;
 unsigned id{};CDRMPropertyBlob()=default;CDRMPropertyBlob(int fd,const void*,size_t){
 assert(fd==7);if(!fail)id=20+(++alloc);}
 bool IsValid()const{return id!=0;}unsigned Get()const{return id;}
 CDRMPropertyBlob(CDRMPropertyBlob&& a):id(std::exchange(a.id,0)){}
 auto& operator=(CDRMPropertyBlob&& a){id=std::exchange(a.id,0);return *this;}
};
struct DRM { unsigned onWire=9; auto* GetConnector(){return this;}
 unsigned GetPropertyValue(std::string_view name){assert(name=="HDR_OUTPUT_METADATA");return onWire;}
 int GetFileDescriptor(){return 7;}
};
struct VideoSourceSideData { struct Light {unsigned MaxCLL,MaxFALL;};std::optional<Light> light;
 auto StaticLight()const{return light ? &*light : nullptr;} };
struct W { std::optional<hdr_output_metadata> m_hdrWire;CDRMPropertyBlob m_hdrBlob;
 unsigned m_queuedHdrMetadata{};
 KODI::UTILS::Eotf m_eotf=KODI::UTILS::Eotf::PQ;
 std::shared_ptr<DRM> m_DRM=std::make_shared<DRM>();
 struct NativeCurveHDR HDR;
 bool PrepareNativeCurveHDR(const VideoSourceSideData& source,bool pixelsChanged,NativeCurveHDR& candidate)const PREPARE
 void AcceptNativeCurveHDR(NativeCurveHDR& candidate) ACCEPT
};
int main(){
 W w; VideoSourceSideData s; s.light={{1543,397}}; W::NativeCurveHDR invalid;
 assert(!w.PrepareNativeCurveHDR(s,true,invalid));w.m_hdrBlob.id=9;w.m_queuedHdrMetadata=9;
 w.m_hdrWire.emplace();auto& p=w.m_hdrWire->hdmi_metadata_type1;p.max_cll=1543;p.max_fall=397;
 W::NativeCurveHDR neutral;assert(w.PrepareNativeCurveHDR(s,false,neutral)&&!neutral.id);
 assert(CDRMPropertyBlob::alloc==0); // A neutral profile emits the original packet.
 CDRMPropertyBlob::fail=true;W::NativeCurveHDR fail;assert(!w.PrepareNativeCurveHDR(s,true,fail));
 CDRMPropertyBlob::fail=false;W::NativeCurveHDR rejected;assert(w.PrepareNativeCurveHDR(s,true,rejected));
 assert(rejected.wire.hdmi_metadata_type1.max_cll==0&&rejected.wire.hdmi_metadata_type1.max_fall==0);
 assert(rejected.wire.hdmi_metadata_type1.max_display_mastering_luminance==1000&&rejected.wire.hdmi_metadata_type1.eotf==2);
 assert(w.m_hdrBlob.Get()==9&&w.m_hdrWire->hdmi_metadata_type1.max_cll==1543); // Failed flip did not promote.
 W::NativeCurveHDR accepted;assert(w.PrepareNativeCurveHDR(s,true,accepted));w.m_DRM->onWire=accepted.id;
 w.AcceptNativeCurveHDR(accepted);assert(w.m_queuedHdrMetadata==w.m_DRM->onWire&&w.m_hdrWire->hdmi_metadata_type1.max_cll==0);
 const auto old=CDRMPropertyBlob::alloc;W::NativeCurveHDR stable;assert(w.PrepareNativeCurveHDR(s,true,stable)&&!stable.id&&CDRMPropertyBlob::alloc==old);
 s.light={{821,146}};W::NativeCurveHDR none;assert(w.PrepareNativeCurveHDR(s,false,none));
 assert(none.wire.hdmi_metadata_type1.max_cll==821&&none.wire.hdmi_metadata_type1.max_fall==146);
 w.AcceptNativeCurveHDR(none);s.light.reset();W::NativeCurveHDR absent;assert(w.PrepareNativeCurveHDR(s,false,absent));
 assert(absent.wire.hdmi_metadata_type1.max_cll==0&&absent.wire.hdmi_metadata_type1.max_fall==0);

}
""".replace('HDR;',body(header,'struct NativeCurveHDR')+';')
   .replace(' PREPARE',' '+body(source,'bool CWinSystemGbm::PrepareNativeCurveHDR('))
   .replace(' ACCEPT',' '+body(source,'void CWinSystemGbm::AcceptNativeCurveHDR(')))
