"""Execute the real atomic commit/retirement with rejected SDR transitions."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from test_native_video_source import TREE, body


class SDRRestoreTests(unittest.TestCase):
    def test_retryable_native_restore_does_not_become_a_gpu_rollback_failure(self):
        source = (TREE / 'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text()
        present = body(source, 'void CWinSystemGbmGLESContext::PresentFrame(')
        ordinary = present[present.index('\n  if (m_dvOrdinaryFrame)\n'):
                           present.index('  if (PresentPlayerLedFrame())')]
        prepare = body(source, 'bool CWinSystemGbmGLESContext::PrepareDVOutputFrame(')
        guard = prepare[prepare.index('  if (m_dvRollbackFailed || !RecoverDVActivation())'):
                        prepare.index('  ResetDVActivation(&picture);')]
        program = r'''
#include <cassert>
#include <cerrno>
#include <cstdint>
#include <memory>
#include <mutex>
#include <optional>
#include <string>
#include <map>
#include <vector>
#include <chrono>
#include "windowing/gbm/TVLedEdidRecovery.h"
using KODI::WINDOWING::GBM::CTVLedEdidRecovery;
using namespace std::chrono_literals;
struct CLog{template<class...T>static void Log(T...){}};
constexpr int DVBRIDGE_DV_IDLE=0,DVBRIDGE_DV_FAILED=3,AVCOL_TRC_GAMMA22=4,AVCOL_TRC_SMPTE2084=16;
constexpr int DVBRIDGE_MODE_PLAYER_LED=8;
constexpr int LOGINFO=0;
namespace DVBRIDGE {
 bool BetaExtensiveDiagnosticsEnabled(){return false;}
 uint64_t DiagnosticNowMs(){return 1;}
 struct OutputPreferences{uint64_t revision=1;};
 OutputPreferences FrameOutputSettings(){return {};}
 template<class... T>bool DiagnosticLog(T...){return false;}
 enum class OutputRoute{Vanilla,NativeDV,HDR10,SDR,PlayerLed};
 enum class OutputReason{None,ProcessingPending,RestoreFailed,ActivationFailed,TVLedModeRejected};
 struct StreamTelemetry{
  struct Value{struct{OutputReason reason=OutputReason::None;}transaction;};
  static Value Read(){return {};}
  template<class... T>static void NativeFailure(T...){}
  static void PublishNativePending(unsigned){}static void ClearOutput(){}
 };
 struct PlaybackNotification{static void OrdinaryOutputAccepted(bool){}};
}
struct CServiceBroker{struct Cache{unsigned generation=1;unsigned GetVideoProcessingGeneration(){return generation;} void ClearPresentedTestImage(){}
 Cache& GetWindowManager(){return *this;}void MarkDirty(){}};
 static Cache* GetGUI(){return &GetDataCacheCore();}
 static Cache& GetDataCacheCore(){static Cache c;return c;}};
struct DRM{virtual ~DRM()=default;};
struct CDRMAtomic:DRM{
 bool activating=false;
 void SetDVActivationPending(bool pending){activating=pending;}
 bool accept=false;unsigned commits=0,failures=0;
 bool StableDPHDR10Rejected() const { return false; }
 std::map<std::string,uint64_t> request;
 std::vector<std::map<std::string,uint64_t>> attempts;
 CDRMAtomic* GetConnector(){return this;}bool SupportsProperty(const char*){return true;}
 bool RestoreHDR10Guard(uint64_t value){return AddProperty(GetConnector(),"DVBRIDGE_HDR10_DEEP_COLOR",value);}
 bool AddProperty(void*,const char* name,uint64_t value){request[name]=value;return true;}
 void AllowModeset(){}
 unsigned DVActivationFailures(){return failures;}int DVActivationError(){return EINVAL;}
 void FailDVActivation(int){++failures;}void ResetDVActivation(){failures=0;}bool CanRetryDVActivation(bool){return true;}bool DVActivationModeTestRejected(){return false;}
 bool FlipPageTransactional(void*,bool){++commits;attempts.push_back(request);request.clear();return accept;}
};
struct CDVBridgeState{enum class Backend{KERNEL,NVIDIA};bool captured=true;
 bool Captured(){return captured;}
 bool Stage(CDRMAtomic&drm,bool restore){assert(restore);return drm.AddProperty(&drm,"DV",0);}
 Backend CapturedBackend(){return Backend::KERNEL;}void Restored(){captured=false;}};
struct Context{bool fence=true;int status=DVBRIDGE_DV_IDLE;
 bool FenceLastUse(){return fence;}int Poll(){return status;}};
struct Bridge{void Cancel(){}void Reset(){}bool PlayerLed()const{return false;}
 bool RebindOutputSurface(bool,bool,unsigned,bool packed422){assert(!packed422);return true;}};
struct gbm_bo;
struct Surface{Surface& GetDevice(){return *this;}Surface& GetSurface(){return *this;}
 void* LockTransactionalBuffer(){return this;}void CompleteTransactionalBuffer(bool){}
 gbm_bo* AdoptTransactionalBuffer(gbm_bo*,std::shared_ptr<void>){assert(false);return nullptr;}
 void EndTransactionalMode(){}};
struct Picture{int color_transfer=16;struct{unsigned informationGeneration=1;}doviSourceInfo;};
struct Window{
 CTVLedEdidRecovery m_tvLedEdidRecovery;
 struct {void Set(std::chrono::milliseconds){}} m_lldvEdidRefresh;
 CTVLedEdidRecovery::Result PollTVLedEdid(){return CTVLedEdidRecovery::Result::Failed;}
 bool CanPresentNativeCurve(){return true;}
 bool CompleteNativeCurveFrame(bool){return false;}
 template<class F>bool SubmitNativeCurveRestore(CDRMAtomic&,F submit){return submit();}
 bool RecoverPlayerLedSwitch(){return false;}
 bool m_cb1RestoringPreferences=false;
 bool m_dvOrdinaryFrame=true,m_dvOrdinaryHDR=false,m_dvStopPending=false,m_dvRollbackFailed=false;
 enum class OrdinaryDraw { Deferred, Awaiting, Attempted, Drawn };
 OrdinaryDraw m_deferredOrdinaryDraw{OrdinaryDraw::Deferred};
 std::shared_ptr<const Picture> m_deferredOrdinaryPicture;
 bool fullscreen=true;Window&GetGfxContext(){return *this;}bool IsFullScreenVideo(){return fullscreen;}
 void DeferOrdinaryVideo(std::shared_ptr<const Picture> picture) @DEFER@
 void MarkDeferredOrdinaryVideoAttempted(const Picture& picture) @ATTEMPT@
 void MarkDeferredOrdinaryVideoDrawn(const Picture& picture) @DRAWN@
 bool CancelDeferredOrdinaryVideo() @CANCEL@
 void BeginDeferredOrdinaryVideo() @BEGIN_DEFERRED@
 bool m_dvActivating=false,m_dvRecoveryPending=false,m_dvSuperseded=false,m_dvRejectedSurface=false;
 bool m_sdrBT2020Rejected=false,m_failedHDR10SetupRestore=false;
 bool m_hdr10Reference42212Rejected=false;
 bool m_dvPriorHDRConversion=false,m_dvPriorSDRConversion=false,m_dvPriorGuiCompositing=false;
 bool m_hdrConversion=false,m_sdrConversion=false,m_dvFatalConsumed=false,m_dvFallbackActive=false;
 enum class PascalHDRMode {None,Conversion,Native};
 PascalHDRMode m_pascalHDRMode=PascalHDRMode::None,m_priorPascalHDRMode=PascalHDRMode::None;
 void SelectPascalHDRMode(PascalHDRMode mode){m_pascalHDRMode=mode;}
 struct PascalHDRScanout{void Presented(){assert(false);}}* m_pascalHDRScanout=nullptr, *m_packedHDR=nullptr;
 std::shared_ptr<gbm_bo> BlitNativePascalHDRFrame(){assert(m_pascalHDRMode!=PascalHDRMode::Native);return {};}
 bool NativePacked422()const{return false;}
 bool StageNativeHDR10(bool force){assert(force);return true;}
 void CompleteNativeHDR10(bool accepted){assert(accepted);}
 bool StageNativePascalHDR10(){assert(false);return false;}
 void StageNativeHDR10Plus(){assert(false);}
 unsigned HDR10Framebuffer()const{return 0;}
 unsigned GetOutputBitDepth()const{return 10;}
 bool m_dvNativeFailed=false,m_dvHDR10Failed=false,m_dvSDRFailed=false,m_dvPlayerLedFailed=false;
 bool pending=true,complete=true,bind=true,restore=false;unsigned restores=0;
 unsigned m_dvAttemptFailures=0,m_dvFailedStream=0,m_dvFailedPolicy=0;
 unsigned m_dvActivationStream=1,m_dvActivationPolicy=1,m_hdr10SessionStream=1;
 float m_dvPriorGuiSDRGamma=2.4f;std::shared_ptr<int> m_videoSourceSideData;
 std::mutex m_dvCapabilityMutex;
 void RecordDVPlaybackFailure(DVBRIDGE::OutputReason reason,uint64_t selectionRevision){
  assert(reason==DVBRIDGE::OutputReason::RestoreFailed && selectionRevision==0);
  if(!m_dvFatalConsumed)m_dvFatalReason=reason;
 }
 DVBRIDGE::OutputReason m_dvActivationReason{},m_dvFatalReason{};
 DVBRIDGE::OutputRoute m_dvRejectedRoute{};
 struct{DVBRIDGE::OutputRoute route=DVBRIDGE::OutputRoute::Vanilla;
 DVBRIDGE::OutputReason reason=DVBRIDGE::OutputReason::None;}m_dvSelection;
 std::optional<int>m_hdr10Signal,m_hdr10Session,m_hdr10BasicSignal,m_hdrDeepColorPrevious;
 std::optional<int>m_dvConfiguredOutput,m_dvPriorConfiguredOutput;
 std::optional<uint64_t>m_queuedHdrMetadata,m_queuedColorspace;
 std::shared_ptr<DRM>m_DRM=std::make_shared<CDRMAtomic>();
 std::shared_ptr<Surface>m_GBM=std::make_shared<Surface>();
 std::unique_ptr<Context>m_dvContext=std::make_unique<Context>();
 std::unique_ptr<Bridge>m_dvBridge=std::make_unique<Bridge>();
 CDVBridgeState m_dvState;
 struct EGL{Window*w;bool TrySwapBuffers(){return true;}bool BindPriorOutputSurface(){return w->bind;}}m_eglContext{this};
 bool HasPendingDVOutputSurface(){return pending;}
 bool CompleteDVOutputSurface(bool){if(!complete)return false;pending=false;return true;}
 bool ConfigureGuiCompositing(int,float){return true;}
 bool EndDVBridge(){++restores;if(!restore)return false;m_dvState.Restored();return true;}
 void AnnounceCB1Mode(bool){}void CompleteCB1Mode(bool,bool){}
 void CompleteCB1ConnectorRestore(){}void PublishVideoSource(bool,const std::shared_ptr<int>&){}
 struct { unsigned frames=0;void Presented(){++frames;} } m_hdmiTrace;
 void SetColorimetry(const Picture*p,bool=false){m_queuedColorspace=p?9:0;
  auto drm=std::dynamic_pointer_cast<CDRMAtomic>(m_DRM);drm->AddProperty(drm.get(),"Colorspace",*m_queuedColorspace);}
 bool SetHDR(const Picture*p){m_queuedHdrMetadata=p?12:0;
  auto drm=std::dynamic_pointer_cast<CDRMAtomic>(m_DRM);drm->AddProperty(drm.get(),"HDR_OUTPUT_METADATA",*m_queuedHdrMetadata);return p;}
 void SetGuiCompositing(int){}
 bool StageCB1ConnectorPreferences(bool){
  auto drm=std::dynamic_pointer_cast<CDRMAtomic>(m_DRM);
  return drm->AddProperty(drm.get(),"max bpc",12) && drm->AddProperty(drm.get(),"Broadcast RGB",3);
 }
 bool RequeueOutputProperties() @REQUEUE@
 bool PrepareOrdinaryDVOutput(const Picture* picture) @ORDINARY_PREPARE@
 bool FlipDVBridgePage(CDVBridgeState&,bool,bool,bool,void*){assert(false);return false;}
 bool m_convertedSDRYuv422=false;
 bool RejectDVOutputSurface() @REJECT@
 bool PollRejectedDVSurface() @POLL@
 bool RecoverDVActivation() @RECOVER@
 bool Prepare(){Picture picture;auto deferred=[](const char*){return false;};@GUARD@ return true;}
 void Present(bool rendered){@ORDINARY@}
};
int main(int argc,char**argv){
 assert(argc==2);std::string scenario=argv[1];Window w;
 auto drm=std::dynamic_pointer_cast<CDRMAtomic>(w.m_DRM);
 if(scenario=="deferred-retry"){
  auto picture=std::make_shared<Picture>();w.fullscreen=false;
  w.DeferOrdinaryVideo(picture);w.Present(true);
  assert(drm->commits==0 && !w.m_dvStopPending);
  w.BeginDeferredOrdinaryVideo();w.MarkDeferredOrdinaryVideoAttempted(*picture);w.Present(true);
  assert(drm->commits==0 && !w.m_dvStopPending);
  Picture different;w.MarkDeferredOrdinaryVideoDrawn(different);w.Present(true);
  assert(drm->commits==0);
  w.MarkDeferredOrdinaryVideoDrawn(*picture);w.Present(true);
  assert(drm->commits==1 && w.m_deferredOrdinaryPicture && w.m_dvOrdinaryFrame);
  w.BeginDeferredOrdinaryVideo();w.MarkDeferredOrdinaryVideoAttempted(*picture);w.Present(true);
  assert(drm->commits==1);
  w.MarkDeferredOrdinaryVideoDrawn(*picture);drm->accept=true;w.Present(true);
  assert(drm->commits==2 && !w.m_deferredOrdinaryPicture && !w.m_dvOrdinaryFrame);
 }else if(scenario=="deferred-cancel" || scenario=="deferred-stale"){
  auto picture=std::make_shared<Picture>();w.DeferOrdinaryVideo(picture);
  w.BeginDeferredOrdinaryVideo();w.m_videoSourceSideData=std::make_shared<int>(1);
  if(scenario=="deferred-stale"){
   w.MarkDeferredOrdinaryVideoDrawn(*picture);CServiceBroker::GetDataCacheCore().generation=2;
  }else w.fullscreen=false; // The windowed controller went away before the real retry.
  w.Present(true);assert(!drm->commits && w.m_dvStopPending && !w.m_videoSourceSideData);
  w.BeginDeferredOrdinaryVideo();assert(!w.m_deferredOrdinaryPicture && w.m_dvStopPending);
  drm->accept=true;w.Present(true);assert(drm->commits==1 && !w.m_dvOrdinaryFrame);
 }else if(scenario=="missing-drm"){
  w.m_DRM.reset();w.Present(true);
  assert(w.m_dvOrdinaryFrame && w.pending && w.m_dvState.captured && !w.Prepare());
  assert(drm->commits==0 && !w.m_dvRollbackFailed);
 }else if(scenario=="live-retry" || scenario=="stop-retry"){
  Picture picture;w.m_dvOrdinaryFrame=false;w.m_hdrDeepColorPrevious=5;
  assert(w.PrepareOrdinaryDVOutput(&picture));
  w.m_dvStopPending=scenario=="stop-retry";
  w.Present(true);w.Present(true);drm->accept=true;w.Present(true);
  assert(drm->attempts.size()==3);
  for(const auto&attempt:drm->attempts){
   assert(attempt.contains("DV") && attempt.at("DV")==0 && "Retry lost the native DV-disable intent");
   assert(attempt.at("HDR_OUTPUT_METADATA")==uint64_t(scenario=="stop-retry"?0:12));
   assert(attempt.at("Colorspace")==uint64_t(scenario=="stop-retry"?0:9));
   assert(attempt.at("DVBRIDGE_HDR10_DEEP_COLOR")==5);
   assert(attempt.at("max bpc")==12 && attempt.at("Broadcast RGB")==3);
  }
  assert(w.Prepare() && !w.m_dvOrdinaryFrame);
 }else if(scenario=="ordinary" || scenario=="stop" || scenario=="completion"){
  w.m_dvStopPending=scenario=="stop";
  w.Present(true);w.Present(true);
  assert(w.m_dvOrdinaryFrame && w.pending && w.m_dvState.captured);
  assert(!w.Prepare() && "An unaccepted native restore cannot admit a successor");
  drm->accept=true;
  if(scenario=="completion"){
   w.complete=false;w.Present(true);
   assert(w.m_dvOrdinaryFrame && w.pending && !w.Prepare());w.complete=true;
  }
  w.Present(true);
  assert(!w.m_dvOrdinaryFrame && !w.m_dvStopPending && !w.pending && !w.m_dvState.captured);
  assert(w.Prepare() && "Accepted ordinary restore poisoned later playback");
 }else if(scenario=="recovery"){
  w.m_dvOrdinaryFrame=false;w.pending=false;w.m_dvRecoveryPending=true;
  w.m_dvActivating=true;
  drm->SetDVActivationPending(true);
  assert(!w.Prepare() && w.m_dvRecoveryPending && w.m_dvState.captured);
  assert(w.m_dvActivating && drm->activating);
  w.restore=true;
  assert(w.Prepare() && !w.m_dvRecoveryPending && !w.m_dvState.captured);
  assert(!w.m_dvActivating && !drm->activating);
  assert(w.restores==2 && "Rejected restoration must retry through its original owner");
 }else{
  w.m_dvOrdinaryFrame=false;w.m_dvActivating=true;
  if(scenario=="fence")w.m_dvContext->fence=false;
  if(scenario=="rebind")w.bind=false;
  if(scenario=="poll")w.m_dvContext->status=DVBRIDGE_DV_FAILED;
  w.m_convertedSDRYuv422=true;
  assert(!w.RejectDVOutputSurface() && w.m_dvRollbackFailed);
  assert(!w.m_convertedSDRYuv422);
  w.m_dvContext->fence=true;w.bind=true;w.m_dvContext->status=DVBRIDGE_DV_IDLE;
  w.restore=true;drm->accept=true;
  assert(!w.Prepare() && w.m_dvRollbackFailed && w.m_dvRejectedSurface);
  assert(w.restores==0 && "A genuine failed GPU retirement must remain blocked");
 }
}
'''
        for token, signature in (
                ('@REJECT@', 'bool CWinSystemGbmGLESContext::RejectDVOutputSurface()'),
                ('@POLL@', 'bool CWinSystemGbmGLESContext::PollRejectedDVSurface()'),
                ('@RECOVER@', 'bool CWinSystemGbmGLESContext::RecoverDVActivation()')):
            program = program.replace(token, body(source, signature))
        for token, signature in (
                ('@DEFER@', 'void CWinSystemGbmGLESContext::DeferOrdinaryVideo('),
                ('@ATTEMPT@', 'void CWinSystemGbmGLESContext::MarkDeferredOrdinaryVideoAttempted('),
                ('@DRAWN@', 'void CWinSystemGbmGLESContext::MarkDeferredOrdinaryVideoDrawn('),
                ('@CANCEL@', 'bool CWinSystemGbmGLESContext::CancelDeferredOrdinaryVideo('),
                ('@BEGIN_DEFERRED@', 'void CWinSystemGbmGLESContext::BeginDeferredOrdinaryVideo(')):
            program = program.replace(token, body(source, signature))
        program = program.replace('@GUARD@', guard).replace('@ORDINARY@', ordinary)
        program = program.replace('@ORDINARY_PREPARE@', body(
            source, 'bool CWinSystemGbmGLESContext::PrepareOrdinaryDVOutput('))
        program = program.replace('@REQUEUE@', body(
            (TREE/'xbmc/windowing/gbm/WinSystemGbm.cpp').read_text(),
            'bool CWinSystemGbm::RequeueOutputProperties()'))
        with tempfile.TemporaryDirectory(prefix='native-restore-reentry-') as temporary:
            root = Path(temporary)
            code, binary = root / 'check.cpp', root / 'check'
            code.write_text(program)
            built = subprocess.run(['c++', '-std=c++20', '-Wall', '-Wextra', '-Werror',
                                    '-fsanitize=address,undefined', '-I'+str(TREE/'xbmc'), str(code), '-o', str(binary)],
                                   capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            for scenario in ('ordinary', 'stop', 'completion', 'recovery', 'fence', 'rebind', 'poll',
                             'live-retry', 'stop-retry', 'missing-drm', 'deferred-retry', 'deferred-cancel', 'deferred-stale'):
                with self.subTest(scenario=scenario):
                    run = subprocess.run([str(binary), scenario], capture_output=True, text=True)
                    self.assertEqual(run.returncode, 0, run.stdout + run.stderr)

    def test_stop_successor_survives_resize_rejection_and_idle_gui_retries(self):
        source = (TREE / 'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text()
        present = body(source, 'void CWinSystemGbmGLESContext::PresentFrame(')
        wake_start = present.index('  if (auto drm = std::dynamic_pointer_cast<CDRMAtomic>(m_DRM);')
        wake = present[wake_start:present.index('#ifdef HAVE_DVBRIDGE', wake_start)]
        ordinary = present[present.index('\n  if (m_dvOrdinaryFrame)\n'):
                           present.index('  if (PresentPlayerLedFrame())')]
        stage = body(source, 'bool CWinSystemGbmGLESContext::PrepareOrdinaryDVOutput(')
        stop = body(source, 'bool CWinSystemGbmGLESContext::StopDVBridgePlayback()')
        destroy = body(source, 'bool CWinSystemGbmGLESContext::DestroyWindow()')
        retry = 'if (m_dvStopPending && !m_dvOrdinaryFrame)' + body(
            present, 'if (m_dvStopPending && !m_dvOrdinaryFrame)')
        program = r'''
#include <cassert>
#include <memory>
#include <optional>
#include <cstdint>
#include <mutex>
struct CModeChangeHold {enum class Kind{NONE,STOP};Kind Holding(){return Kind::NONE;}
 bool Commits(uint64_t){return true;}void Cancel(){}};
struct VideoPicture{int color_transfer=16;};
struct Services {unsigned dirty=0;Services& GetWindowManager(){return *this;}
 void MarkDirty(){++dirty;}};
struct CServiceBroker {static Services* GetGUI(){static Services value;return &value;}
 struct Cache{unsigned GetVideoProcessingGeneration(){return 1;}void ClearPresentedTestImage(){}};static Cache& GetDataCacheCore(){static Cache c;return c;}};
constexpr int LOGINFO=0;
namespace DVBRIDGE {
 bool BetaExtensiveDiagnosticsEnabled(){return false;}
 template<class... T>bool DiagnosticLog(T...){return false;}
 uint64_t DiagnosticNowMs(){return 0;}
 enum class OutputReason {None,ProcessingPending};
 enum class OutputRoute {Vanilla,NativeDV,PlayerLed};
 struct PlaybackNotification{
  static inline unsigned accepted=0;
  static void OrdinaryOutputAccepted(bool ok){accepted+=ok;}
 };
 struct StreamTelemetry{static void ClearOutput(){}};
}
struct DRM{virtual ~DRM()=default;};
struct CDRMAtomic:DRM{
 bool pending=true,stageOK=true;int reject=0,commits=0;
 bool IsSDRRestorePending(){return pending;}
 void SetCB1TimingPeriod(uint64_t){}
 void* GetConnector(){return this;}
 bool RestoreHDR10Guard(uint64_t value){return AddProperty(GetConnector(),"DVBRIDGE_HDR10_DEEP_COLOR",value);}
 bool AddProperty(void*,const char*,uint64_t){return true;}
 bool FlipPageTransactional(void*,bool){++commits;if(reject){--reject;return false;}pending=false;return true;}
};
struct CDVBridgeState{enum class Backend{KERNEL,NVIDIA};
 unsigned stages=0;bool captured=true;Backend CapturedBackend(){return Backend::KERNEL;}
 bool Captured(){return captured;}bool Stage(CDRMAtomic& drm,bool){++stages;return drm.stageOK;}
 void Restored(){captured=false;}};
struct gbm_bo;
struct Surface{
 Surface& GetDevice(){return *this;}Surface& GetSurface(){return *this;}
 void* LockTransactionalBuffer(){return this;}void CompleteTransactionalBuffer(bool){}
 gbm_bo* AdoptTransactionalBuffer(gbm_bo*,std::shared_ptr<void>){assert(false);return nullptr;}
 void EndTransactionalMode(){}
};
struct CWinSystemGbmEGLContext{
 int m_preparedCapture{}; std::weak_ptr<int> m_nativeTestImage; bool m_captureActive{};
 bool destroyOK=true;bool DestroyWindow(){return destroyOK;}
};
struct CWinSystemGbmGLESContext:CWinSystemGbmEGLContext{
 struct {void Stop(bool){}} m_tvLedEdidRecovery;
 bool CanPresentNativeCurve(){return true;}
 bool CompleteNativeCurveFrame(bool){return false;}
 template<class F>bool SubmitNativeCurveRestore(CDRMAtomic&,F submit){return submit();}
 struct {DVBRIDGE::OutputReason reason=DVBRIDGE::OutputReason::None;
   DVBRIDGE::OutputRoute route=DVBRIDGE::OutputRoute::Vanilla;}m_dvSelection;
 bool m_cb1RestoringPreferences=false;
 bool m_dvOrdinaryFrame=true,m_dvOrdinaryHDR=false,m_dvStopPending=true,rollback=false;
 struct DeferredPicture{struct{unsigned informationGeneration=0;}doviSourceInfo;};
 std::shared_ptr<const DeferredPicture> m_deferredOrdinaryPicture;
 enum class OrdinaryDraw { Deferred, Awaiting, Attempted, Drawn };
 OrdinaryDraw m_deferredOrdinaryDraw{OrdinaryDraw::Deferred};
 auto&GetGfxContext(){return *this;}bool IsFullScreenVideo(){return true;}
 bool CancelDeferredOrdinaryVideo(){assert(false);return false;}
 unsigned rejects=0,gui=0,swaps=0;
 unsigned colorClears=0,hdrClears=0;
 std::mutex m_dvCapabilityMutex;int m_masterSafety=0;
 unsigned m_masterFramePeriodNs=0,m_previousSourceStream=0,m_previousSourcePts=0;
 bool m_continuousFrameEligible=false;CModeChangeHold m_modeHold;
 std::shared_ptr<DRM> m_DRM=std::make_shared<CDRMAtomic>();
 std::shared_ptr<Surface> m_GBM=std::make_shared<Surface>();
 struct EGL{unsigned* count;bool TrySwapBuffers(){++*count;return true;}}m_eglContext{&swaps};
 CDVBridgeState m_dvState;
 std::optional<uint64_t> m_hdrDeepColorPrevious;
 std::optional<int> m_hdr10Session,m_hdr10BasicSignal,m_hdr10Signal;
 unsigned m_hdr10SessionStream=1;int m_videoSourceSideData=0;
 struct Bridge{void Reset(){} bool PlayerLed() const {return false;}};std::unique_ptr<Bridge> m_dvBridge;
 enum class PascalHDRMode {None,Conversion,Native};
 PascalHDRMode m_pascalHDRMode=PascalHDRMode::None;
 void SelectPascalHDRMode(PascalHDRMode mode){m_pascalHDRMode=mode;}
 struct PascalHDRScanout{void Presented(){assert(false);}};
 std::unique_ptr<PascalHDRScanout> m_pascalHDRScanout,m_packedHDR,m_reference444;
 std::shared_ptr<gbm_bo> BlitNativePascalHDRFrame(){assert(m_pascalHDRMode!=PascalHDRMode::Native);return {};}
 bool NativePacked422()const{return false;}
 bool StageNativeHDR10(bool force){assert(force);return true;}
 void CompleteNativeHDR10(bool accepted){assert(accepted);}
 bool StageNativePascalHDR10(){assert(false);return false;}
 void StageNativeHDR10Plus(){assert(false);}
 void AnnounceCB1Mode(bool){}void CompleteCB1Mode(bool,bool){}
 bool surfacePending=false,surfaceOK=true,endOK=true,retireOK=true;
 unsigned outputRefused=0;
 bool CompleteDVOutputSurface(bool){if(!surfaceOK)return false;surfacePending=false;return true;}
 void PublishVideoSource(bool,int){}
 struct { unsigned frames=0;void Presented(){++frames;} } m_hdmiTrace;
 bool FlipDVBridgePage(CDVBridgeState&,bool,bool,bool,void*){return false;}
 void SetColorimetry(const VideoPicture* picture,bool=false){if(!picture)++colorClears;}
 bool SetHDR(const VideoPicture* picture){if(!picture){++hdrClears;
   std::dynamic_pointer_cast<CDRMAtomic>(m_DRM)->pending=true;}return picture!=nullptr;}
 void SetGuiCompositing(int value){gui=value;}
 bool RejectDVOutputSurface(){++rejects;return false;}
 bool RequeueOutputProperties(){return true;}
 bool StageCB1ConnectorPreferences(bool){return true;}
 void CompleteCB1ConnectorRestore(){}
 bool PrepareOrdinaryDVOutput(const VideoPicture* picture) STAGE
 bool HoldCB1Stop(){return false;}bool HasPendingDVOutputSurface(){return surfacePending;}
 bool SetVideoOutput(const VideoPicture*){if(outputRefused){--outputRefused;return false;}m_dvState.captured=false;return true;}
 void TraceHDMI(bool){}
 bool StopDVBridgePlayback() @STOP_BODY@
 // GPU/EGL retirement does not itself perform the native SDR request.
 bool EndDVBridge(){if(!endOK)return false;m_dvState.Restored();return true;}
 bool RetireDVContext(){return retireOK;}
 void ObserveDVImport(int,int,bool){}
 bool DestroyWindow() @DESTROY_BODY@
 void Present(bool rendered){WAKE @RETRY_BODY@ ORDINARY}
};
int main(){
 CWinSystemGbmGLESContext window;
 auto drm=std::dynamic_pointer_cast<CDRMAtomic>(window.m_DRM);
 window.Present(false);assert(CServiceBroker::GetGUI()->dirty==1 && !window.swaps);
 drm->reject=2;
 for(int i=0;i<2;++i){window.Present(true);
  assert(window.m_dvOrdinaryFrame && window.m_dvStopPending && !window.rollback && !window.rejects);
 }
 window.Present(true);
 assert(!window.m_dvOrdinaryFrame && !window.m_dvStopPending && !drm->pending && drm->commits==3);
 assert(window.m_dvState.stages==3);
 assert(window.m_hdmiTrace.frames==0); // Restoring the GUI is not a video presentation.
 assert(DVBRIDGE::PlaybackNotification::accepted==1);
 // A temporary ordinary frame must restore normally without reporting a fallback
 // while the selected processing route is still being probed.
 CWinSystemGbmGLESContext probing;
 probing.m_dvSelection.reason=DVBRIDGE::OutputReason::ProcessingPending;
 probing.Present(true);
 assert(!probing.m_dvOrdinaryFrame && !probing.m_dvStopPending);
 assert(DVBRIDGE::PlaybackNotification::accepted==1);
 const auto dirty=CServiceBroker::GetGUI()->dirty;window.Present(false);
 assert(CServiceBroker::GetGUI()->dirty==dirty);
 CWinSystemGbmGLESContext staged;
 auto stagedDRM=std::dynamic_pointer_cast<CDRMAtomic>(staged.m_DRM);stagedDRM->stageOK=false;
 staged.Present(true);
 assert(staged.m_dvOrdinaryFrame && staged.m_dvStopPending && !staged.rollback);
 stagedDRM->stageOK=true;staged.Present(true);
 assert(!staged.m_dvStopPending && !staged.rollback);
 CWinSystemGbmGLESContext transition;transition.m_dvStopPending=false;
 auto td=std::dynamic_pointer_cast<CDRMAtomic>(transition.m_DRM);td->reject=1;
 transition.Present(true);assert(transition.rejects==1 && !transition.rollback);
 CWinSystemGbmGLESContext recovered;
 recovered.m_dvStopPending=recovered.m_dvOrdinaryFrame=false;recovered.gui=16;
 auto rd=std::dynamic_pointer_cast<CDRMAtomic>(recovered.m_DRM);rd->pending=false;
 assert(recovered.StopDVBridgePlayback());
 assert(!recovered.m_dvState.Captured() && !recovered.m_dvStopPending);
 assert(rd->pending && recovered.gui==0 && recovered.colorClears==1 && recovered.hdrClears==1);

 // A delayed stop survives replacement of the drawable before its next GUI frame.
 CWinSystemGbmGLESContext resized;
 resized.m_dvOrdinaryFrame=resized.m_dvStopPending=false;
 auto resizedDRM=std::dynamic_pointer_cast<CDRMAtomic>(resized.m_DRM);
 resizedDRM->pending=false;resized.outputRefused=1;
 assert(!resized.StopDVBridgePlayback() && resized.m_dvStopPending);
 assert(resized.DestroyWindow());
 assert(resized.m_dvStopPending && "Window recreation discarded an unfinished SDR stop");
 resized.Present(false);
 assert(!resized.m_dvStopPending && resized.hdrClears==1 && resized.colorClears==1);
 assert(resizedDRM->pending);
 const auto beforeWake=CServiceBroker::GetGUI()->dirty;resized.Present(false);
 assert(CServiceBroker::GetGUI()->dirty==beforeWake+1);

 // Cancelling a staged successor on resize also retains the original stop.
 CWinSystemGbmGLESContext successor;
 successor.surfacePending=true;successor.surfaceOK=false;
 assert(!successor.DestroyWindow() && successor.m_dvStopPending);
 successor.surfaceOK=true;assert(successor.DestroyWindow());
 assert(!successor.m_dvOrdinaryFrame && successor.m_dvStopPending);
 successor.Present(false);
 assert(successor.hdrClears==1 && successor.colorClears==1 && !successor.m_dvStopPending);

 // Failed teardown is retryable; successful active-video resize is not a stop.
 for(int failure=0;failure<3;++failure){
  CWinSystemGbmGLESContext failed;
  failed.m_dvOrdinaryFrame=false;
  if(failure==0)failed.endOK=false;
  if(failure==1)failed.retireOK=false;
  if(failure==2)failed.destroyOK=false;
  assert(!failed.DestroyWindow() && failed.m_dvStopPending);
  failed.endOK=failed.retireOK=failed.destroyOK=true;
  assert(failed.DestroyWindow() && failed.m_dvStopPending);
  failed.Present(false);assert(failed.hdrClears==1 && !failed.m_dvStopPending);
 }
 CWinSystemGbmGLESContext activeResize;
 activeResize.m_dvOrdinaryFrame=activeResize.m_dvStopPending=false;
 std::dynamic_pointer_cast<CDRMAtomic>(activeResize.m_DRM)->pending=false;
 assert(activeResize.DestroyWindow() && !activeResize.m_dvStopPending);
 activeResize.Present(false);assert(!activeResize.hdrClears && !activeResize.colorClears);
}
'''.replace('STAGE', stage).replace('WAKE', wake).replace('ORDINARY', ordinary).replace('@STOP_BODY@', stop).replace('@DESTROY_BODY@', destroy).replace('@RETRY_BODY@', retry)
        with tempfile.TemporaryDirectory(prefix='sdr-stop-') as temporary:
            root = Path(temporary)
            code, binary = root / 'check.cpp', root / 'check'
            code.write_text(program)
            built = subprocess.run(['c++', '-std=c++20', '-fsanitize=address,undefined',
                                    str(code), '-o', str(binary)], capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            run = subprocess.run([str(binary)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)

    def test_rejected_restore_is_retried_and_new_hdr_supersedes_it(self):
        source = (TREE / 'xbmc/windowing/gbm/drm/DRMAtomic.cpp').read_text()
        header = (TREE / 'xbmc/windowing/gbm/drm/DRMAtomic.h').read_text()
        methods = ''
        for signature in ('bool CDRMAtomic::DrmAtomicCommit(',
                          'void CDRMAtomic::FinishRequest(',
                          'void CDRMAtomic::RecordDPHDR10Rejection(',
                          'int CDRMAtomic::TestAtomicFrame('):
            start = source.index(signature)
            methods += source[start:source.index('{', start)] + body(source, signature) + '\n'
        prepare = ('{return true;}' if 'bool CDRMAtomic::PrepareSDRRestore(' not in source
                   else body(source, 'bool CDRMAtomic::PrepareSDRRestore('))
        pending = ('{}' if 'void SetSDRRestorePending(' not in header
                   else body(header, 'void SetSDRRestorePending('))
        add = body(source, 'bool CDRMAtomic::AddProperty(')
        program = r'''
#include <cassert>
#include <cerrno>
#include <cstring>
#include <cstdint>
#include <deque>
#include <map>
#include <memory>
#include <optional>
#include <string>
#include <utility>
#include <vector>
#include <unistd.h>
#include <xf86drmMode.h>
constexpr int LOGERROR=1,LOGINFO=2,LOGWARNING=3,LOGWINDOWING=4,QUIRK_NEEDSPRIMARY=8;
struct CLog {
 static inline unsigned nativeErrors=0;
 template<class... T>static void Log(T...){}
 template<class... T>static void LogF(int,const char* message,T...){
  if(std::strstr(message,"atomic commit failed"))++nativeErrors;
 }
};
namespace DVBRIDGE {
 bool BetaExtensiveDiagnosticsEnabled(){return false;}
 template<class... T>bool DiagnosticLog(T...){return false;}
 bool DiagnosticsEnabled(){return false;}
 template<class... T>void DiagnosticEssentialLog(T...){}
 enum class OverlayStage {Commit};
 struct OverlayTimer {
  explicit OverlayTimer(OverlayStage){}
  void Finish(){errno=EIO;} // Logging may overwrite errno after an atomic commit.
 };
}
uint64_t DVNowMs(){return 1;} uint64_t DVNowNs(){return 1;}
void CollectDVKernelLog(){}
struct CApplicationPlayer {bool HasVisibleOverlay(){return false;}};
struct Services {
 Services& GetWindowManager(){return *this;} bool HasVisibleControls(){return false;}
 bool CanLogComponent(int){return false;}
 template<class T>T* GetComponent(){static T value;return &value;}
};
struct CServiceBroker {
 static Services* GetGUI(){static Services value;return &value;}
 static Services& GetLogging(){return *GetGUI();}
 static Services& GetAppComponents(){return *GetGUI();}
};
uint8_t vsif[27]={0x46,0xd0,0,2};
drmModePropertyBlobRes retained{47,sizeof(vsif),vsif};
drmModePropertyBlobPtr drmModeGetPropertyBlob(int,uint32_t id){return id==47 ? &retained : nullptr;}
void drmModeFreePropertyBlob(drmModePropertyBlobPtr p){assert(p==&retained);}
struct Object {
 int id=1; bool metadata=true; std::map<std::string,uint64_t> cache;
 std::string type="HDMI-A";
 const std::string& GetType() const{return type;}
 int GetId()const{return id;} int GetCrtcId()const{return id;}
 const char* HDR10Property() const {
  return cache.count("CB1_HDR10_422") ? "CB1_HDR10_422" : "DVBRIDGE_HDR10_DEEP_COLOR";
 }
 bool SupportsProperty(const char* name)const{return std::string(name)!="HDR_OUTPUT_METADATA" || metadata;}
 std::optional<uint64_t> GetPropertyValue(const char* name)const{
  auto it=cache.find(name);return it==cache.end()?std::optional<uint64_t>{}:it->second;
 }
 std::optional<uint64_t> GetPropertyEnumValue(const char*,const char* name)const{
  assert(std::string(name)=="Default");return 0;
 }
};
using CDRMCrtc=Object;using CDRMPlane=Object;using CDRMObject=Object;
bool rejectProperty=false;
struct CDRMPropertyBlob {
 unsigned id=0;CDRMPropertyBlob()=default;
 CDRMPropertyBlob(int,const void*,size_t):id(100){}
 bool IsValid()const{return id!=0;} unsigned Get()const{return id;}
};
struct Request {
 std::map<Object*,std::map<std::string,uint64_t>> values;
 std::optional<drmModeModeInfo> signalMode;std::optional<bool> hdr10plus;
 std::optional<uint64_t> requestedDV;bool hdr10plusRequired{},sdrRestore=false,allowNativeHDR10Fallback{},nativeHDR10CTA{};
 static inline bool rejectFramebuffer=false;
 Request* Get(){return this;}
 bool AddProperty(Object* object,const char* name,uint64_t value){
  if(rejectProperty && std::string(name)=="HDR_OUTPUT_METADATA")return false;
  if(rejectFramebuffer && std::string(name)=="FB_ID")return false;
  values[object][name]=value;return true;
 }
 void CacheProperties(){for(auto& [object,props]:values)for(auto& [key,value]:props)object->cache[key]=value;}
 void LogAtomicRequest(){} static void LogAtomicDiff(Request*,Request*){}
};
bool rejectTest=false,rejectCommit=false;unsigned realCommits=0;
Object* legacyHDMI=nullptr;
unsigned depthTests=0;
int atomicErrno=EBUSY, signedTestError=0, signedCommitError=0;
std::map<std::string,uint64_t> signal;
int drmModeAtomicCommit(int,Request* request,int flags,void*){
 const bool test=flags&DRM_MODE_ATOMIC_TEST_ONLY;
 if(legacyHDMI && test){
  ++depthTests;
  const auto& props=request->values.at(legacyHDMI);
  assert(props.at("HDR_OUTPUT_METADATA")==99 && props.at("Colorspace")==9);
  if(props.at("DVBRIDGE_HDR10_DEEP_COLOR"))return -EINVAL;
 }
 if(test?rejectTest:rejectCommit){
  errno=atomicErrno;
  const int signedError=test?signedTestError:signedCommitError;
  return signedError?signedError:-1;
 }
 if(!(flags&DRM_MODE_ATOMIC_TEST_ONLY)){
  ++realCommits;
  for(auto& [object,props]:request->values)for(auto& [key,value]:props)signal[key]=value;
 }
 return 0;
}
struct CDRMAtomic {
 using CDRMAtomicRequest=Request;
 Object connector,crtc,plane;
 Object* m_connector=&connector;Object* m_crtc=&crtc;Object* m_old_crtc=nullptr;
 Object* m_gui_plane=&plane;Object* m_video_plane=nullptr;
 std::vector<std::unique_ptr<Object>> m_planes;
 bool m_committedNativeHDR10CTA{};
 drmModeModeInfo mode{},m_committedMode{};drmModeModeInfo* m_mode=&mode;
 unsigned m_width=3840,m_height=2160;int m_fd=1,m_inFenceFd=-1,m_outFenceFd=-1;
 bool m_dvRestoring=false,m_dvActivating=false,m_active=true,m_propertyFailure=false;
 bool m_dvCommitReported=false,m_dvLastCommitRestore=false,m_signalDirty=false,m_hdr10plusActive=false;
 uint32_t m_guiHDRBlob=0;
 void RecordGuiHDR(uint32_t blob,uint64_t){m_guiHDRBlob=blob;}
 bool m_sdrRestorePending=false,m_sdrRestoreFailed=false;
 bool m_commitFellBack=false,m_colorRangeTransition=false,m_lastPageBusy=false;
 bool m_lastFlipNonBlocking=false;
 std::optional<uint64_t> m_sdrRestoreColorspace;
 int m_cb1TimingInput=-1;uint64_t m_cb1SubmittedNs=0;
 struct Failures {
  void Failed(int,bool=false){} template<class... T>bool Record(T...){return false;}
  bool Recovered(uint64_t){return false;}unsigned Count(){return 0;}unsigned Recoveries(){return 0;}
 }m_dvRetry,m_dvFailures;
 unsigned m_dpHDR10Failures{};
 int activationError{};
 void FailDVActivation(int error){activationError=error;}
 void RecordDPHDR10Rejection(int);
 std::deque<std::unique_ptr<Request>> m_atomicRequestQueue;Request* m_req=nullptr;
 CDRMAtomic(){m_atomicRequestQueue.emplace_back(std::make_unique<Request>());m_req=m_atomicRequestQueue.back().get();}
 bool AddProperty(Object* object,const char* name,uint64_t value) @ADD_BODY@
 bool HasQuirk(int)const{return false;}const drmModeModeInfo* GetDVTransportMode(){return m_mode;}
 void ReportDVFailure(const char*,int){}void ReportDVCommit(const char*){}void ReportSignalState(){}
 bool inheritedHdr10Plus=false;
 unsigned initialVrrAttempts=0;
 bool PrepareHDR10Plus(int& flags,bool& bound){
  bound=inheritedHdr10Plus;
  if(bound)flags &= ~DRM_MODE_ATOMIC_NONBLOCK;
  return true;
 }
 bool TryCommitInitialVrr(int){++initialVrrAttempts;return false;}
 bool RemoveRejectedHDR10Plus(int&){return false;}
 void AcceptHDR10Plus(bool){assert(false);}
 void SetSDRRestorePending(bool pending) PENDING
 bool PrepareSDRRestore(int& flags) PREPARE
 bool DrmAtomicCommit(int,int,bool,bool,bool=false,bool* = nullptr);
 int TestAtomicFrame(int&,bool);void FinishRequest(bool);
};
METHODS
int main(int argc,char** argv){
 assert(argc==2);int scenario=std::stoi(argv[1]);
 CDRMAtomic drm;
 if(scenario==36){
  // The committed mode, not the initial request, determines queue depth.
  assert(drm.DrmAtomicCommit(42,DRM_MODE_ATOMIC_NONBLOCK,true,false));
  assert(drm.m_lastFlipNonBlocking);
  rejectCommit=true;
  assert(!drm.DrmAtomicCommit(42,0,true,false));
  assert(drm.m_lastFlipNonBlocking);
  rejectCommit=false;
  assert(drm.DrmAtomicCommit(0,0,false,true));
  assert(!drm.m_lastFlipNonBlocking);
  assert(drm.DrmAtomicCommit(42,DRM_MODE_ATOMIC_NONBLOCK,true,false));
  assert(drm.m_lastFlipNonBlocking);
  drm.inheritedHdr10Plus=true;
  assert(drm.DrmAtomicCommit(42,DRM_MODE_ATOMIC_NONBLOCK,true,false));
  assert(!drm.m_lastFlipNonBlocking);
  return 0;
 }
 if(scenario==37 || scenario==38){
  drm.mode.clock=297000;
  const auto code=scenario==37 ? 4u : 2u;
  drm.connector.cache["CB1_HDR10_422"]=signal["CB1_HDR10_422"]=code;
  signal["HDR_OUTPUT_METADATA"]=17;
  rejectTest=true;
  assert(!drm.DrmAtomicCommit(42,DRM_MODE_ATOMIC_ALLOW_MODESET,true,false));
  assert(realCommits==0 && signal["CB1_HDR10_422"]==code);
  rejectTest=false;
  assert(drm.DrmAtomicCommit(42,DRM_MODE_ATOMIC_ALLOW_MODESET,true,false));
  assert(realCommits==1 && signal.at("CB1_HDR10_422")==0 && !drm.m_sdrRestorePending);
  assert(!signal.count("DVBRIDGE_HDR10_DEEP_COLOR") && signal["HDR_OUTPUT_METADATA"]==0);
  return 0;
 }
 if(scenario>=31){
  // Replay the 4K23.976 native start and DV handoff on a depth-limited HDMI link.
  const bool handoff=scenario!=31;
  legacyHDMI=&drm.connector;
  drm.m_committedMode.clock=drm.mode.clock=296703;
  drm.m_colorRangeTransition=true;
  drm.m_dvRestoring=handoff;
  drm.AddProperty(legacyHDMI,"HDR_OUTPUT_METADATA",99);
  drm.AddProperty(legacyHDMI,"Colorspace",9);
  drm.AddProperty(legacyHDMI,"DVBRIDGE_HDR10_DEEP_COLOR",1);
  drm.m_req->allowNativeHDR10Fallback=scenario!=33;
  rejectCommit=scenario==34;
  rejectTest=scenario==35;
  atomicErrno=EINVAL;
  signal["FB_ID"]=41;
  const bool accepted=drm.DrmAtomicCommit(42,DRM_MODE_ATOMIC_ALLOW_MODESET,true,false,handoff);
  assert(accepted==(scenario<=32));
  assert(depthTests==(scenario==33?1:2));
  assert(!drm.m_req->allowNativeHDR10Fallback);
  assert(realCommits==(accepted?1:0) && signal["FB_ID"]==(accepted?42:41));
  if(accepted){
   assert(signal.at("HDR_OUTPUT_METADATA")==99 && signal.at("Colorspace")==9);
   assert(signal.at("DVBRIDGE_HDR10_DEEP_COLOR")==0 && !drm.m_commitFellBack);
  }
  return 0;
 }
 if(scenario>=24){
  drm.mode.clock=594000;
  const char* key="NV_HDMI_VSIF_METADATA";
  const uint64_t id=scenario==28 ? 48 : 47;
  drm.connector.cache[key]=signal[key]=id;
  if(scenario==25)vsif[3]=3;
  if(scenario==26)vsif[26]=1;
  if(scenario==27)retained.length=4;
  if(scenario==29)drm.m_committedMode.clock=594000;
  if(scenario==30){
   rejectTest=true;
   assert(!drm.DrmAtomicCommit(42,DRM_MODE_ATOMIC_ALLOW_MODESET,true,false));
   assert(signal[key]==id && drm.connector.cache[key]==id);
   rejectTest=false;
  }
  assert(drm.DrmAtomicCommit(42,DRM_MODE_ATOMIC_ALLOW_MODESET,true,false));
  const uint64_t expected=(scenario==24 || scenario==30) ? 0 : id;
  assert(signal[key]==expected && drm.connector.cache[key]==expected);
  return 0;
 }
 if(scenario==20){
  // The optional VRR reset must be attempted even when a prior owner left HDR10+ metadata.
  drm.mode.clock=594000;
  drm.inheritedHdr10Plus=true;
  assert(drm.DrmAtomicCommit(42,DRM_MODE_ATOMIC_ALLOW_MODESET,true,false));
  assert(drm.initialVrrAttempts==1 && realCommits==1);
  assert(drm.DrmAtomicCommit(42,DRM_MODE_ATOMIC_ALLOW_MODESET,true,false));
  assert(drm.initialVrrAttempts==1 && realCommits==2);
  return 0;
 }
 if(scenario==21){
  drm.mode.clock=594000;
  rejectTest=true;
  assert(!drm.DrmAtomicCommit(42,DRM_MODE_ATOMIC_ALLOW_MODESET,true,false));
  assert(drm.initialVrrAttempts==1 && realCommits==0 && !drm.m_commitFellBack);
  rejectTest=false;
  assert(drm.DrmAtomicCommit(42,DRM_MODE_ATOMIC_ALLOW_MODESET,true,false));
  assert(drm.initialVrrAttempts==2 && realCommits==1);
  return 0;
 }
 if(scenario==22){
  drm.connector.type="DP";
  drm.mode.clock=594000;
  drm.connector.cache["DVBRIDGE_HDR10_DEEP_COLOR"]=signal["DVBRIDGE_HDR10_DEEP_COLOR"]=1;
  signal["HDR_OUTPUT_METADATA"]=17;
  signal["Colorspace"]=9;
  rejectTest=true;
  assert(!drm.DrmAtomicCommit(42,DRM_MODE_ATOMIC_ALLOW_MODESET,true,false));
  assert(realCommits==0 && signal["HDR_OUTPUT_METADATA"]==17);
  rejectTest=false;
  assert(drm.DrmAtomicCommit(42,DRM_MODE_ATOMIC_ALLOW_MODESET,true,false));
  assert(realCommits==1 && signal["DVBRIDGE_HDR10_DEEP_COLOR"]==0 &&
         signal["HDR_OUTPUT_METADATA"]==0 && signal["Colorspace"]==0 && !drm.m_sdrRestorePending);
  return 0;
 }
 if(scenario>=12){
  constexpr int modeFlags=DRM_MODE_ATOMIC_ALLOW_MODESET;
  bool formatRejected=false;
  rejectTest=scenario!=15 && scenario!=16;
  rejectCommit=scenario==15;
  atomicErrno=scenario==12 || scenario==15 || scenario==16 || scenario==17 ? EINVAL :
      scenario==13 ? EOPNOTSUPP : EBUSY;
  if(scenario==16)Request::rejectFramebuffer=true;
  if(scenario==18)signedTestError=-EOPNOTSUPP; // errno remains EBUSY
  if(scenario==19){signedTestError=-ENOMEM;atomicErrno=EINVAL;}
  if(scenario==17){
   drm.connector.cache["CB1_LLDV_FORMAT"]=signal["CB1_LLDV_FORMAT"]=1;
  }
  assert(!drm.DrmAtomicCommit(42,modeFlags,true,false,true,&formatRejected));
  assert(formatRejected==(scenario==12 || scenario==13 || scenario==18));
  assert(realCommits==0);
  return 0;
 }
 if(scenario>=10){
  // The previous Kodi process exited without restoring the kernel transport.
  const char* transport=scenario==10 ? "DVBRIDGE_DV_STANDARD_LAB" : "CB1_LLDV_FORMAT";
  drm.mode.clock=594000;
  drm.connector.cache[transport]=signal[transport]=1;
  rejectTest=true;
  assert(!drm.DrmAtomicCommit(42,DRM_MODE_ATOMIC_ALLOW_MODESET,true,false));
  assert(realCommits==0 && signal[transport]==1);
  rejectTest=false;
  assert(drm.DrmAtomicCommit(42,DRM_MODE_ATOMIC_ALLOW_MODESET,true,false));
  assert(realCommits==1 && signal[transport]==0 && drm.connector.cache[transport]==0);
  assert(drm.m_committedMode.clock==594000 && !drm.m_sdrRestorePending);
  return 0;
 }
 // An accepted HDR movie is the independent physical starting state.
 drm.AddProperty(drm.m_connector,"HDR_OUTPUT_METADATA",17);
 drm.AddProperty(drm.m_connector,"Colorspace",9);
 drm.AddProperty(drm.m_connector,"DVBRIDGE_HDR10_DEEP_COLOR",1);
 assert(drm.DrmAtomicCommit(42,0,true,false));
 assert(signal["HDR_OUTPUT_METADATA"]==17);
 const auto movie=signal;
 drm.SetSDRRestorePending(true);
 drm.AddProperty(drm.m_connector,"HDR_OUTPUT_METADATA",0);
 drm.AddProperty(drm.m_connector,"Colorspace",0);
 if(scenario==0)rejectTest=true;
 if(scenario==1)rejectCommit=true;
 if(scenario==2)rejectProperty=true;
 if(scenario<=2){
  assert(!drm.DrmAtomicCommit(42,0,true,false) && "A refused SDR transition must not reuse the HDR request");
  assert(signal==movie && drm.m_sdrRestorePending);
  rejectTest=rejectCommit=rejectProperty=false;
  // No new SetHDR/stop call: the next native presentation must retry by itself.
  assert(drm.DrmAtomicCommit(42,0,true,false));
  assert(signal["HDR_OUTPUT_METADATA"]==0 && signal["Colorspace"]==0);
  assert(signal["DVBRIDGE_HDR10_DEEP_COLOR"]==0);
  assert(!drm.m_sdrRestorePending);
 }else if(scenario==3){
  rejectCommit=true;assert(!drm.DrmAtomicCommit(42,0,true,false));rejectCommit=false;
  // A newly admitted movie overrides the previous stop's SDR intent and properties.
  drm.SetSDRRestorePending(false);
  drm.AddProperty(drm.m_connector,"HDR_OUTPUT_METADATA",29);
  drm.AddProperty(drm.m_connector,"Colorspace",9);
  assert(drm.DrmAtomicCommit(42,0,true,false));
  assert(signal["HDR_OUTPUT_METADATA"]==29 && signal["Colorspace"]==9);
 }else if(scenario==4){
  // Repeated stop, then an idle GUI commit with no new framebuffer.
  drm.SetSDRRestorePending(true);
  assert(drm.DrmAtomicCommit(0,0,false,false));
  assert(signal["HDR_OUTPUT_METADATA"]==0 && !drm.m_sdrRestorePending);
  drm.SetSDRRestorePending(true);assert(drm.DrmAtomicCommit(0,0,false,false));
  assert(signal["HDR_OUTPUT_METADATA"]==0 && !drm.m_sdrRestorePending);
 }else if(scenario==5){
  for(int i=0;i<3;++i){rejectTest=true;assert(!drm.DrmAtomicCommit(42,0,true,false));}
  assert(drm.m_sdrRestorePending && signal==movie);
  rejectTest=false;assert(drm.DrmAtomicCommit(42,0,true,false));
  assert(!drm.m_sdrRestorePending && signal["HDR_OUTPUT_METADATA"]==0);
 }else if(scenario==6){
  for(unsigned i=0;i<64;++i){
   drm.SetSDRRestorePending(false);
   drm.AddProperty(drm.m_connector,"HDR_OUTPUT_METADATA",100+i);
   drm.AddProperty(drm.m_connector,"Colorspace",9);
   assert(drm.DrmAtomicCommit(42,0,true,false));
   assert(signal["HDR_OUTPUT_METADATA"]==100+i && signal["Colorspace"]==9);
   drm.SetSDRRestorePending(true);
   rejectTest=(i%2)==0;rejectCommit=!rejectTest;
   assert(!drm.DrmAtomicCommit(42,0,true,false) && drm.m_sdrRestorePending);
   assert(signal["HDR_OUTPUT_METADATA"]==100+i);
   rejectTest=rejectCommit=false;
   assert(drm.DrmAtomicCommit(42,0,true,false));
   assert(!drm.m_sdrRestorePending && signal["HDR_OUTPUT_METADATA"]==0);
  }
 }else if(scenario==7){
  // New HDR before the queued stop has had any commit attempt.
  drm.SetSDRRestorePending(false);
  drm.AddProperty(drm.m_connector,"HDR_OUTPUT_METADATA",29);
  drm.AddProperty(drm.m_connector,"Colorspace",9);
  assert(drm.DrmAtomicCommit(42,0,true,false));
  assert(signal["HDR_OUTPUT_METADATA"]==29 && signal["Colorspace"]==9);
 }else if(scenario==8){
  rejectCommit=true;assert(!drm.DrmAtomicCommit(42,0,true,false));
  // The successor is SDR transfer with BT.2020 primaries, not an SDR GUI.
  drm.AddProperty(drm.m_connector,"Colorspace",9);
  assert(!drm.DrmAtomicCommit(42,0,true,false));
  rejectCommit=false;
  assert(drm.DrmAtomicCommit(42,0,true,false));
  assert(signal["HDR_OUTPUT_METADATA"]==0 && signal["Colorspace"]==9);
 }else if(scenario==9){
  rejectCommit=true;
  for(int i=0;i<3;++i)assert(!drm.DrmAtomicCommit(42,0,true,false));
  assert(CLog::nativeErrors==0 && "SDR retries use the single pending warning, not a per-frame native error");
  rejectCommit=false;assert(drm.DrmAtomicCommit(42,0,true,false));
  assert(signal["HDR_OUTPUT_METADATA"]==0);
 }else if(scenario==23){
  drm.connector.type="DP";
  drm.connector.cache["DVBRIDGE_HDR10_DEEP_COLOR"]=1;
  assert(drm.DrmAtomicCommit(42,0,true,false,true));
  rejectTest=true; signedTestError=-EINVAL;
  assert(!drm.DrmAtomicCommit(42,0,true,false,true));
  assert(drm.m_dpHDR10Failures==1 && !drm.activationError);
  rejectTest=false; rejectCommit=true; signedCommitError=-EOPNOTSUPP;
  assert(!drm.DrmAtomicCommit(42,0,true,false,true));
  assert(drm.m_dpHDR10Failures==2 && drm.activationError==EOPNOTSUPP);
 }
}
'''.replace('PENDING', pending).replace('PREPARE', prepare).replace('METHODS', methods).replace('@ADD_BODY@', add)
        with tempfile.TemporaryDirectory(prefix='sdr-restore-') as temporary:
            root = Path(temporary)
            code, binary = root / 'check.cpp', root / 'check'
            code.write_text(program)
            built = subprocess.run(['c++', '-std=c++20', '-I/usr/include/libdrm',
                                    '-fsanitize=address,undefined', str(code), '-o', str(binary)],
                                   capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            for scenario in range(39):
                with self.subTest(scenario=scenario):
                    run = subprocess.run([str(binary), str(scenario)], capture_output=True, text=True)
                    self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
