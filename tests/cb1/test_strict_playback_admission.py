"""Requested circuits keep pending distinct from actual engine failure."""
from test_native_video_source import TREE, body
from test_ai_reentry import execute
import unittest


class StrictPlaybackAdmissionTests(unittest.TestCase):
    def test_error_consumer_uses_the_source_selector_and_not_the_independent_dv_default(self):
        source=body((TREE/'xbmc/cores/VideoPlayer/VideoPlayerVideo.cpp').read_text(),
                    'bool CVideoPlayerVideo::HandleDVPlaybackFailure(')
        consume=body((TREE/'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text(),
                     'DVBRIDGE::OutputReason CWinSystemGbmGLESContext::ConsumeDVPlaybackFailure(')
        execute(r'''
#include <cassert>
#include <memory>
#include <mutex>
#include <string>
#define HAS_GLES 3
#define CWinSystemGbmDVContext CWinSystemGbmGLESContext  // Kodi's GL/GLES context alias
constexpr int LOGERROR=1;
namespace DVBRIDGE {
enum class OutputMode{Standard,Disabled};enum class HDR10SourceMode{Native,ReferenceDV};enum class OutputReason{None,ActivationFailed,SourceIneligible,NoPlayerLedTransport};
struct Binding{int stream=1,revision=2;bool Valid()const{return true;}};using SourceBinding=Binding;
struct Preferences{OutputMode output=OutputMode::Disabled;HDR10SourceMode hdr10Source=HDR10SourceMode::ReferenceDV;unsigned revision=1;};
inline Preferences prefs;inline Preferences FrameOutputSettings(bool=false,bool=false){return prefs;}
struct PlaybackNotification{static void RenderingUnavailable(OutputReason){}};

}
struct CDVPlaybackInfo {
 static const char* Reason(DVBRIDGE::OutputReason){return "test-reason";}
 static int ReasonLabel(DVBRIDGE::OutputReason reason) {
   return reason == DVBRIDGE::OutputReason::SourceIneligible ? 40844 : 40846;
 }
};
enum class StreamHdrType{HDR_TYPE_NONE,HDR_TYPE_DOLBYVISION,HDR_TYPE_HDR10,HDR_TYPE_HDR10PLUS,HDR_TYPE_HLG};
struct VideoPicture{DVBRIDGE::Binding doviSourceBinding;struct{int profile=0;}doviSourceInfo;StreamHdrType hdrType=StreamHdrType::HDR_TYPE_HDR10;std::string stereoMode;struct {size_t size=0; size_t Size()const{return size;}}doviMetadata;};
struct Base{virtual ~Base()=default;};
namespace KODI::WINDOWING::GBM {struct CWinSystemGbmGLESContext:Base{
 std::mutex m_dvCapabilityMutex;DVBRIDGE::Binding m_dvFatalBinding;bool m_dvFatalConsumed=false;
 DVBRIDGE::OutputReason m_dvFatalReason=DVBRIDGE::OutputReason::ActivationFailed;unsigned m_dvFatalPolicy=0;
 struct Capabilities{int lldvUnavailableLabel=41300;};
 Capabilities GetDVOutputCapabilities(const VideoPicture*) const{return {};}
 DVBRIDGE::OutputReason ConsumeDVPlaybackFailure(DVBRIDGE::SourceBinding binding,unsigned selectionRevision) CONSUME
};}
KODI::WINDOWING::GBM::CWinSystemGbmGLESContext window;
struct CServiceBroker{static Base* GetWinSystem(){return &window;}};
struct CLog{template<class... T>static void Log(T...){}};
struct CDVDMsg{enum{PLAYER_ABORT};};
struct CDVDMsgInt{CDVDMsgInt(int,int label):m_value(label){}int m_value;};
struct CDVDMsgBool{CDVDMsgBool(int,bool){}};
struct Worker{struct{int aborts=0,label=0;void Put(std::shared_ptr<CDVDMsgInt> msg){++aborts;label=msg->m_value;}void Put(std::shared_ptr<CDVDMsgBool>){++aborts;}}m_messageParent;
 bool HandleDVPlaybackFailure(const VideoPicture* picture) HANDLE
};
int main(){VideoPicture picture;Worker worker;
 for(auto family:{StreamHdrType::HDR_TYPE_HDR10,StreamHdrType::HDR_TYPE_HDR10PLUS,StreamHdrType::HDR_TYPE_HLG}){
  picture.hdrType=family;window.m_dvFatalConsumed=false;
  assert(worker.HandleDVPlaybackFailure(&picture));assert(!worker.HandleDVPlaybackFailure(&picture));
 }
 assert(worker.m_messageParent.aborts==3&&worker.m_messageParent.label==40846);
 window.m_dvFatalReason=DVBRIDGE::OutputReason::SourceIneligible;
 window.m_dvFatalConsumed=false;
 DVBRIDGE::prefs.output=DVBRIDGE::OutputMode::Standard;
 picture.hdrType=StreamHdrType::HDR_TYPE_DOLBYVISION;
 assert(worker.HandleDVPlaybackFailure(&picture) && worker.m_messageParent.label==41224);
 window.m_dvFatalConsumed=false;
 picture.doviMetadata.size=32;
 assert(worker.HandleDVPlaybackFailure(&picture) && worker.m_messageParent.label==40844);
 window.m_dvFatalConsumed=false;window.m_dvFatalReason=DVBRIDGE::OutputReason::NoPlayerLedTransport;
 assert(worker.HandleDVPlaybackFailure(&picture) && worker.m_messageParent.label==41300);
 window.m_dvFatalConsumed=false;DVBRIDGE::prefs.output=DVBRIDGE::OutputMode::Standard;
 picture.hdrType=StreamHdrType::HDR_TYPE_DOLBYVISION;picture.stereoMode="left_right";
 assert(!worker.HandleDVPlaybackFailure(&picture));picture.stereoMode.clear();
 picture.hdrType=StreamHdrType::HDR_TYPE_NONE;assert(!worker.HandleDVPlaybackFailure(&picture));
 DVBRIDGE::prefs.output=DVBRIDGE::OutputMode::Disabled;
 DVBRIDGE::prefs.hdr10Source=DVBRIDGE::HDR10SourceMode::Native;window.m_dvFatalConsumed=false;
 assert(!worker.HandleDVPlaybackFailure(&picture)); // An explicit native choice never consumes an old circuit failure.
 picture.hdrType=StreamHdrType::HDR_TYPE_DOLBYVISION;assert(!worker.HandleDVPlaybackFailure(&picture));
}
'''.replace('CONSUME',consume).replace('HANDLE',source))

    def test_error_detail_reaches_the_existing_dialog(self):
        player = (TREE/'xbmc/cores/VideoPlayer/VideoPlayer.cpp').read_text()
        exit_player = body(player, 'void CVideoPlayer::OnExit(')
        self.assertIn('cb->OnPlayBackError(errorDetail)', exit_player)
        self.assertIn('m_errorDetail = 0;', body(player, 'void CVideoPlayer::Prepare('))
        application = TREE/'xbmc/application'
        callback = (application/'ApplicationPlayerCallback.cpp').read_text()
        self.assertIn('GUI_MSG_PLAYBACK_ERROR, 0, 0, detail', callback)
        detailed = body(callback, 'void CApplicationPlayerCallback::OnPlayBackError(int detail)')
        self.assertIn('if (detail != 0)', detailed)
        self.assertLess(detailed.index('if (detail != 0)'), detailed.index('SendThreadMessage(msg)'))
        self.assertLess(detailed.index('OnPlayBackStopped();'), detailed.index('SendThreadMessage(msg)'))
        handling = (application/'ApplicationMessageHandling.cpp').read_text()
        self.assertIn('detail != 0 ? detail : 16027', handling)
        self.assertIn('Dolby Vision picture metadata is missing or unusable.',
                      (TREE/'addons/resource.language.en_gb/resources/strings.po').read_text())

    def test_failed_ai_engine_aborts_without_completing_native_output(self):
        queue=body((TREE/'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text(),
                   'bool CWinSystemGbmGLESContext::PrepareHDR10AIQueue(')
        execute(r'''
#include <cassert>
#include <memory>
#include <mutex>
#include <span>
#include <vector>
#include <optional>
#include <cstdint>
#define CB1_HAS_HDR10_AI
enum {CB1_AI_READY,CB1_AI_PENDING,CB1_AI_INCOMPATIBLE};constexpr int LOGWARNING=1;
constexpr const char* CB1_L1L3_BUNDLE_DIR="unused";

namespace CB1::ToneCurves {
constexpr int CUSTOM_SDR=6,CUSTOM_HDR10=7;
struct RunningCurves {
 static RunningCurves Get(){return {};}
 int PreviewMode(bool,const char*) const{return 0;}
 const char* PreviewFile() const{return "";}
};
}

namespace DVBRIDGE {
enum class OutputRoute{Vanilla,NativeDV};enum class OutputReason{None,ActivationFailed,ProcessingPending,NoDVTransport,InsufficientAIMemory};
enum class HDR10SourceMode{Native,ReferenceDV,HDR10PlusDV,SDR};
struct SourceBinding{int stream=1,revision=2,picture=3;bool operator==(const SourceBinding&)const=default;};
struct Preferences{HDR10SourceMode hdr10Source=HDR10SourceMode::ReferenceDV;int revision=4;
 auto HLGMode()const{return hdr10Source;}
 auto HDR10Mode(bool)const{return hdr10Source;}
};
Preferences prefs;auto FrameOutputSettings(bool,bool){return prefs;}
struct Caps{bool sourceKnown=true,isHDR10=true,isHLG=false,hdr10PlusSource=false,nativeDV=true,stereoSource=false,processingKnown=true;};
struct Selection{OutputRoute route=OutputRoute::NativeDV;int policy=1;OutputReason reason{};};
using OutputSelection=Selection;
Selection SelectOutput(const Preferences& p,const Caps& c){if(p.hdr10Source==HDR10SourceMode::Native)return {OutputRoute::Vanilla,0,{}};
 if(c.stereoSource)return {OutputRoute::Vanilla,1,OutputReason::NoDVTransport};
 if(!c.processingKnown)return {OutputRoute::Vanilla,1,OutputReason::ProcessingPending};
 if(!c.nativeDV)return {OutputRoute::Vanilla,1,OutputReason::NoDVTransport};return {};}
unsigned DiagnosticNowMs(){return 1000;}template<class... T>void DiagnosticLog(T...){}
bool AwaitingCurveSwitch(unsigned){return false;}
struct PlaybackNotification{static void HDR10Recovery(){}};
struct GeneratedCurveSelection {uint64_t generation,revision,stream,binding,circuit,profile,profileRevision;bool operator==(const GeneratedCurveSelection&)const=default;};
bool GeneratedRecoveryPending(uint64_t,uint64_t){assert(false);return false;}
bool BeginGeneratedProbation(GeneratedCurveSelection,bool){assert(false);return false;}
uint64_t MasterFramePeriodNs(double){assert(false);return 0;}
}
namespace CB1 {struct GeneratedCurveAdmission{enum class Phase{Draw};};}
namespace CB1::ToneCurves {
std::optional<int> GeneratedDVCircuit(bool,bool,DVBRIDGE::HDR10SourceMode){assert(false);return {};}
}
struct Curve{uint64_t profile_id{},profile_revision{};};
bool cb1_hdr10_ai_curve_identity(const Curve*){assert(false);return false;}
struct Cache {double GetVideoFps(){assert(false);return 0;}};
struct CServiceBroker {static Cache& GetDataCacheCore(){static Cache c;return c;}};
struct HDR10AISource{enum class Decision{Wait,Native,Prepare,Ignore};};
struct cb1_ai_result{};
enum class StreamHdrType{HDR_TYPE_HDR10,HDR_TYPE_HDR10PLUS,HDR_TYPE_HLG};
struct VideoPicture{StreamHdrType hdrType=StreamHdrType::HDR_TYPE_HDR10;struct{int profile=0;uint64_t informationGeneration=1;}doviSourceInfo;DVBRIDGE::SourceBinding doviSourceBinding;};
struct CDVBridgeGLES{
 struct Layer{DVBRIDGE::SourceBinding binding;double pts=0;};
 enum class FrameStatus{Pending,Ready,Reused,Failed,Unsupported};
 static inline HDR10AISource::Decision decision=HDR10AISource::Decision::Wait;
 bool CommittedHDR10AI(){return true;}
 bool FinishGeneratedAdmission(bool){assert(false);return false;} // Already committed, no prime.
 FrameStatus PrepareHDR10AIFrame(const Layer&,int,const DVBRIDGE::Preferences&,const cb1_ai_result&,int){return FrameStatus::Ready;}
 struct Context{
  bool Initialize(bool){return true;}bool StopHDR10AI(){return true;}
  auto PrepareHDR10AIQueue(std::span<const Layer>,const DVBRIDGE::Preferences&,const char*,unsigned,bool,cb1_ai_result*,bool,unsigned long,int){return decision;}
  struct Admission {bool cadence=false;double period=0;CB1::GeneratedCurveAdmission::Phase phase=CB1::GeneratedCurveAdmission::Phase::Draw;};
  Admission GeneratedAdmission(){return {};}
  const Curve* ActiveHDR10AICurve(){assert(false);return nullptr;}
  Context& HDR10AI(){return *this;}void RecordStatus(const char*,int){}
  auto Preparation(DVBRIDGE::SourceBinding,int,unsigned){return decision;}
  struct MetricsType{int pictures=0,gpu_submissions=0,readback_bytes=0,inferences=0;};auto Metrics()const{return MetricsType{};}
  const char* DiagnosticStage()const{return "engine";}int DiagnosticStatus()const{return CB1_AI_INCOMPATIBLE;}
  bool AwaitingPresentation()const{return false;}bool Committed()const{return false;}int LastSubmitted()const{return 0;}
 };
};
struct Window{
 std::mutex m_dvCapabilityMutex;DVBRIDGE::Caps caps;DVBRIDGE::SourceBinding m_aiActivation;
 int m_aiPolicy=4,m_aiSelectionPolicy=4,m_dvImportGeometry=0;struct{int policy=1;}m_dvSelection;
 std::optional<DVBRIDGE::GeneratedCurveSelection> m_generatedOwner;
 bool m_generatedPage=false;
 bool m_generatedPhysical=false,m_generatedQualified=false;
 uint64_t m_generatedModel{},m_generatedEnd{};
 struct{void Begin(uint64_t,uint64_t){assert(false);}}m_generatedCadence;
 uint64_t GeneratedNow(){assert(false);return 0;}
 bool FinishGeneratedCadence(bool,const char*){assert(false);return false;}
 bool m_aiActive=false,m_aiReady=false,m_aiFallback=false,m_dvOrdinaryFrame=false,m_dvEndPending=false,m_dvStopPending=false,m_dispReset=false,m_dvFatalConsumed=false;
 DVBRIDGE::OutputReason m_dvFatalReason=DVBRIDGE::OutputReason::None;
 bool RejectGeneratedDVCurve(auto&&...){return false;}
 void RecordDVPlaybackFailure(DVBRIDGE::OutputReason reason,auto){if(!m_dvFatalConsumed)m_dvFatalReason=reason;}
 std::shared_ptr<CDVBridgeGLES::Context>m_dvContext=std::make_shared<CDVBridgeGLES::Context>();
 std::shared_ptr<CDVBridgeGLES>m_dvBridge=std::make_shared<CDVBridgeGLES>();
 bool waitingEdid{};bool WaitForCommittedTVLedEdid(auto&&){return waitingEdid;}
 auto GetDVOutputCapabilities(const VideoPicture*,const DVBRIDGE::Preferences&){return caps;}
 bool PrepareDVOutputFrame(const VideoPicture&){return true;}bool BeginDVBridge(){return true;}
 bool PrepareHDR10AIQueue(const VideoPicture& picture,std::span<const CDVBridgeGLES::Layer> queue,bool end,bool paused,unsigned long presentationDeadline) QUEUE
};
int main(){using D=HDR10AISource::Decision;std::vector<CDVBridgeGLES::Layer> queue(1);VideoPicture picture;
 for(bool hlg:{false,true}){Window w;w.caps.isHLG=hlg;w.caps.isHDR10=!hlg;
  w.m_generatedPage=true;w.m_generatedEnd=2;
  CDVBridgeGLES::decision=D::Prepare;assert(!w.PrepareHDR10AIQueue(picture,queue,false,false,0));
  w.m_generatedPage=false;
  CDVBridgeGLES::decision=D::Wait;assert(!w.PrepareHDR10AIQueue(picture,queue,false,false,0));assert(w.m_dvFatalReason==DVBRIDGE::OutputReason::None);
  CDVBridgeGLES::decision=D::Prepare;assert(w.PrepareHDR10AIQueue(picture,queue,false,false,0));
  CDVBridgeGLES::decision=D::Native;assert(!w.PrepareHDR10AIQueue(picture,queue,false,false,0));
  assert(w.m_dvFatalReason==DVBRIDGE::OutputReason::ActivationFailed);
  assert(!w.PrepareHDR10AIQueue(picture,queue,false,false,0));
 }
 // The TV dropped its EDID for a moment: hold the picture, and record no failure.
 Window away;away.caps.nativeDV=false;away.waitingEdid=true;assert(!away.PrepareHDR10AIQueue(picture,queue,false,false,0));
 assert(away.m_dvFatalReason==DVBRIDGE::OutputReason::None);
 Window unavailable;unavailable.caps.nativeDV=false;assert(!unavailable.PrepareHDR10AIQueue(picture,queue,false,false,0));
 assert(unavailable.m_dvFatalReason==DVBRIDGE::OutputReason::NoDVTransport);
 Window stereo;stereo.caps.stereoSource=true;assert(stereo.PrepareHDR10AIQueue(picture,queue,false,false,0));
 assert(stereo.m_dvFatalReason==DVBRIDGE::OutputReason::None);
 Window importing;importing.caps.processingKnown=false;assert(!importing.PrepareHDR10AIQueue(picture,queue,false,false,0));
 assert(importing.m_dvFatalReason==DVBRIDGE::OutputReason::None);
 DVBRIDGE::prefs.hdr10Source=DVBRIDGE::HDR10SourceMode::Native;Window native;
 assert(native.PrepareHDR10AIQueue(picture,queue,false,false,0));assert(native.m_dvFatalReason==DVBRIDGE::OutputReason::None);
}
'''.replace('QUEUE',queue))

    def test_master_headroom_and_ai_readiness_never_replace_the_requested_circuit(self):
        source=(TREE/'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text()
        method=body(source,'DVBRIDGE::OutputSelection CWinSystemGbmGLESContext::SelectedDVOutput(const VideoPicture* picture,')
        # These scenarios exercise RC1 admission after the new curve route is
        # ruled out. The curve predicate and its four source families have their
        # own test independently of the native-DV/AI assertions below.
        curve_gate = "if (picture && AcceptsBaseToneCurve(*picture, caps))"
        block = body(method, curve_gate)
        start = method.index(curve_gate)
        end = method.index(block, start) + len(block)
        method = (method[:start] + "if (picture) assert(!AcceptsBaseToneCurve(*picture, caps));" +
                  method[end:])
        gate_signature = ("static bool AcceptsBaseToneCurve(const VideoPicture& picture,\n"
                          "                                 const DVBRIDGE::OutputCapabilities& caps)")
        admission = gate_signature + body(source, gate_signature)
        execute(r'''
#include <cassert>
#include <mutex>
#include <string>
#define CB1_HAS_HDR10_AI
#include "cores/VideoPlayer/DVDCodecs/Video/DVProfile20.h"
constexpr int DVBRIDGE_MODE_MASTER_REFERENCE=5,DVBRIDGE_MODE_STANDARD=1,DVBRIDGE_MODE_SDR=7,DVBRIDGE_MODE_PLAYER_LED=8,DVBRIDGE_MODE_HDR10_EXPERT=3;
namespace DVBRIDGE {
enum class OutputRoute{Vanilla,NativeDV,HDR10};enum class OutputReason{None,ActivationFailed,ProcessingPending};
enum class HDR10SourceMode{ReferenceDV,HDR10PlusDV};
struct Binding{int stream=1,revision=2;bool Valid()const{return true;}bool operator==(const Binding&)const=default;};
struct OutputCapabilities{bool stereoSource=false,nativeDV=true,hdr10=true,isHDR10=false,isHLG=false,isDV=true,hdr10PlusSource=false;
 struct{bool usable=true;OutputReason reason{};}processing[9];};
struct OutputPreferences{int revision=3;bool allowMasterFallback=true,hdr10Reference42212=false,hdr10Reference44412=false,hdr10Reference42210=false;auto HDR10Mode(bool)const{return HDR10SourceMode::ReferenceDV;}};
struct OutputSelection{OutputRoute route=OutputRoute::Vanilla;struct{int mode=0;bool master_ipt=false;}policy;OutputReason reason{};unsigned hdr10Reference42212{};bool hdr10Reference44412{},hdr10Reference42210{};};
OutputSelection SelectOutput(const OutputPreferences&,const OutputCapabilities&){return {OutputRoute::NativeDV,{DVBRIDGE_MODE_MASTER_REFERENCE,true}};}
using SourceBinding=Binding;
}
enum class StreamHdrType { HDR_TYPE_NONE, HDR_TYPE_HDR10, HDR_TYPE_HDR10PLUS, HDR_TYPE_DOLBYVISION };
struct VideoPicture {
 DVBRIDGE::Binding doviSourceBinding;
 struct{DVBRIDGE::Binding Binding()const{return {};}const void* Data()const{return this;}}doviMetadata;
 struct{unsigned profile=7;bool p20Dolby=false;}doviSourceInfo;
 std::string stereoMode;
 StreamHdrType hdrType=StreamHdrType::HDR_TYPE_DOLBYVISION;
};
CURVE_ADMISSION
struct Window{
 DVBRIDGE::Binding m_dvImportBinding;int m_dvImportGeneration=0;
 struct {int generation=0;} m_dvCapabilities;bool m_dvImportUsable=true;
 std::mutex m_dvCapabilityMutex;int m_dvActivationStream=1,m_dvActivationPolicy=3;
 unsigned m_expansionDepth{};
 std::pair<uint64_t,std::string> m_expansionOutput;
 bool m_dvNativeFailed=false,m_dvHDR10Failed=false,m_dvSDRFailed=false,m_dvPlayerLedFailed=false;
 DVBRIDGE::OutputReason m_dvActivationReason=DVBRIDGE::OutputReason::None;
 struct{bool Active(int,int,int)const{return true;}}m_masterSafety;
 bool m_aiReady=false,m_aiFallback=false;DVBRIDGE::Binding m_aiActivation;int m_aiPolicy=3;
 unsigned HDR10Reference42210Depth()const{assert(false && "Master Reference cannot request HDR10 output depth");return 0;}
 unsigned HDR10Reference42212Depth()const{assert(false && "Master Reference cannot request HDR10 output depth");return 0;}
 DVBRIDGE::OutputSelection Select(const VideoPicture* picture,const DVBRIDGE::OutputPreferences& preferences,DVBRIDGE::OutputCapabilities& caps) METHOD
};
int main(){Window w;VideoPicture picture;DVBRIDGE::OutputPreferences preferences;DVBRIDGE::OutputCapabilities caps;
 auto selected=w.Select(&picture,preferences,caps);assert(selected.policy.mode==DVBRIDGE_MODE_MASTER_REFERENCE);
 picture.doviSourceInfo.profile=20;
 selected=w.Select(&picture,preferences,caps);assert(selected.route==DVBRIDGE::OutputRoute::Vanilla);
 picture.doviSourceInfo.p20Dolby=true;
 assert(w.Select(&picture,preferences,caps).route==DVBRIDGE::OutputRoute::NativeDV);
 caps.stereoSource=true;
 assert(w.Select(&picture,preferences,caps).route==DVBRIDGE::OutputRoute::Vanilla);
 caps.stereoSource=false;
 ++picture.doviSourceBinding.revision;
 assert(w.Select(&picture,preferences,caps).route==DVBRIDGE::OutputRoute::Vanilla);
 --picture.doviSourceBinding.revision;
 caps.isHDR10=caps.hdr10PlusSource=true;caps.isDV=false;
 picture.doviSourceInfo.profile=0;picture.hdrType=StreamHdrType::HDR_TYPE_HDR10PLUS;
 selected=w.Select(&picture,preferences,caps);
 assert(selected.route==DVBRIDGE::OutputRoute::Vanilla&&selected.reason==DVBRIDGE::OutputReason::ProcessingPending);
 w.m_aiReady=true;selected=w.Select(&picture,preferences,caps);assert(selected.route==DVBRIDGE::OutputRoute::NativeDV);
 w.m_aiFallback=true;selected=w.Select(&picture,preferences,caps);
 assert(selected.route==DVBRIDGE::OutputRoute::Vanilla&&selected.reason==DVBRIDGE::OutputReason::ActivationFailed);
 w.m_aiActivation.stream=2;selected=w.Select(&picture,preferences,caps);
 assert(selected.reason==DVBRIDGE::OutputReason::ProcessingPending); // An old failure cannot cross source identity.
}
'''.replace('METHOD',method).replace('CURVE_ADMISSION',admission))

    def test_unavailable_source_failure_and_kodi_default_are_independent(self):
        source=body((TREE/'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text(),
                    'bool CWinSystemGbmGLESContext::PrepareDVOutputFrame(')
        start=source.index('  const auto& source = picture.doviSourceInfo;')
        error=source[start:source.index('  if (!PollRejectedDVSurface())',start)]
        wait_start = source.index('  const bool awaitingFEL')
        wait = source[wait_start:source.index('  {\n    const auto masterBinding', wait_start)]
        execute(r'''
#include <cassert>
#include <mutex>
#include <string>

namespace CB1::ToneCurves {
constexpr int CUSTOM_SDR=6,CUSTOM_HDR10=7;
struct RunningCurves {
 static RunningCurves Get(){return {};}
 int PreviewMode(bool,const char*) const{return 0;}
 const char* PreviewFile() const{return "";}
};
}

namespace DVBRIDGE {
enum class OutputMode{Disabled,Standard,MasterReference};enum class HDR10SourceMode{Native,ReferenceDV,SDR};
enum class SDRSourceMode{Native,HDR10,DolbyVision,CurveSDR=6,CurveHDR10=7};
enum class OutputRoute{Vanilla,DV,HDR10};
enum class OutputReason{None,SourceIneligible,ProcessingPending,ActivationFailed,NoHDR10Transport,InsufficientAIMemory};
struct PlaybackNotification{static void ReportAIMemoryFallback(){}};
}
enum class StreamHdrType{HDR_TYPE_NONE,HDR_TYPE_HDR10};
struct Window{
 struct{DVBRIDGE::OutputMode output=DVBRIDGE::OutputMode::Standard;bool allowMasterFallback=false;
 bool hdr10TransportFallback=false;unsigned revision=1;
 DVBRIDGE::HDR10SourceMode hdr10Source=DVBRIDGE::HDR10SourceMode::ReferenceDV;DVBRIDGE::SDRSourceMode sdrSource=DVBRIDGE::SDRSourceMode::Native;}preferences;
 struct{bool sourceKnown=true,isDV=true,isHDR10=false,isHLG=false,isSDR=false,processingKnown=true,stereoSource=false;}capabilities;
 struct{struct{int profile=7,compatibility=1;bool el=false;unsigned informationGeneration=1;}doviSourceInfo;bool doviEnhancement=false;std::string strDVELType;StreamHdrType hdrType=StreamHdrType::HDR_TYPE_HDR10;}picture;
 struct{DVBRIDGE::OutputRoute route=DVBRIDGE::OutputRoute::Vanilla;
 DVBRIDGE::OutputReason reason=DVBRIDGE::OutputReason::ActivationFailed;}m_dvSelection;
 std::mutex m_dvCapabilityMutex;bool m_dvFatalConsumed=false;DVBRIDGE::OutputReason m_dvFatalReason{};
 void RecordDVPlaybackFailure(DVBRIDGE::OutputReason reason,unsigned){if(!m_dvFatalConsumed)m_dvFatalReason=reason;}
 bool acceptsCurve=false,pendingCurve=false,refusedCurve=false;
 bool AcceptsBaseToneCurve(const auto&,const auto&){return acceptsCurve;}
 bool FinishOutputCurveSwitch(unsigned generation,unsigned revision,bool presented){
  assert(generation==picture.doviSourceInfo.informationGeneration && revision==preferences.revision && !presented);
  refusedCurve=pendingCurve;pendingCurve=false;return refusedCurve;
 }
 std::string deferredReason;
 bool Prepare(){
  const auto& selection = m_dvSelection;
  const auto deferred = [&](const char* reason){deferredReason=reason;return true;};
  WAIT
  ERROR return true;
 }
};
int main(){using namespace DVBRIDGE;
 for(int family=0;family<3;++family){Window w;w.capabilities.isDV=family==0;w.capabilities.isHDR10=family==1;w.capabilities.isHLG=family==2;
  if(family)w.preferences.output=OutputMode::Disabled; // Independent DV selector cannot mask HDR/HLG failure.
  assert(!w.Prepare()&&w.m_dvFatalReason==OutputReason::ActivationFailed);
  Window pending;pending.m_dvSelection.reason=OutputReason::ProcessingPending;assert(pending.Prepare());
  Window native;native.preferences.output=OutputMode::Disabled;native.preferences.hdr10Source=HDR10SourceMode::Native;
  native.capabilities=w.capabilities;assert(native.Prepare());
 }
 // A terminal custom SDR admission refusal must restore the live predecessor.
 Window custom;custom.capabilities.isDV=false;custom.capabilities.isSDR=true;
 custom.picture.hdrType=StreamHdrType::HDR_TYPE_NONE;
 custom.preferences.sdrSource=SDRSourceMode::CurveHDR10;
 custom.acceptsCurve=custom.pendingCurve=true;
 assert(custom.Prepare() && custom.refusedCurve && !custom.pendingCurve && custom.deferredReason=="curve-output-refused");
 Window retry;retry.capabilities=custom.capabilities;retry.picture=custom.picture;retry.preferences=custom.preferences;
 retry.acceptsCurve=retry.pendingCurve=true;retry.m_dvSelection.reason=OutputReason::ProcessingPending;
 assert(retry.Prepare() && retry.pendingCurve && !retry.refusedCurve && retry.deferredReason=="curve-preview-admission");
 Window unknown;unknown.capabilities.sourceKnown=false;assert(unknown.Prepare());
 Window stereo;stereo.capabilities.stereoSource=true;stereo.m_dvSelection.reason=OutputReason::SourceIneligible;
 assert(stereo.Prepare()&&stereo.m_dvFatalReason==OutputReason::None);
 Window fel;
 fel.preferences.hdr10TransportFallback=true;
 fel.picture.strDVELType="FEL";
 fel.picture.doviSourceInfo.el=true;
 fel.m_dvSelection.reason=OutputReason::SourceIneligible;
 assert(fel.Prepare() && fel.deferredReason=="output-await-fel");
 fel.picture.doviEnhancement=true;
 fel.deferredReason.clear();
 fel.m_dvSelection={OutputRoute::HDR10,OutputReason::None};
 assert(fel.Prepare() && fel.deferredReason.empty());
 fel.picture.doviEnhancement=false;
 fel.m_dvSelection={OutputRoute::Vanilla,OutputReason::NoHDR10Transport};
 assert(!fel.Prepare() && fel.m_dvFatalReason==OutputReason::NoHDR10Transport);
}
'''.replace('ERROR',error).replace('WAIT',wait))

if __name__=='__main__':unittest.main()
