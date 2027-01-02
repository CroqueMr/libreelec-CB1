"""Exercise transport restoration on the current and replacement GBM drawables."""
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from test_native_video_source import TREE, body


class NvidiaBufferRestore(unittest.TestCase):
    def test_restore_preserves_target_signal_and_buffer_ownership(self):
        base = TREE / 'xbmc/windowing/gbm'
        window = (base / 'WinSystemGbm.cpp').read_text()
        header = (base / 'WinSystemGbm.h').read_text()
        context = (base / 'WinSystemGbmGLESContext.cpp').read_text()
        selection = (TREE / 'xbmc/cores/VideoPlayer/DVDCodecs/Video/DVOutputSelection.h').read_text()
        surface = (base / 'GBMUtils.cpp').read_text()
        present = body(context, 'void CWinSystemGbmGLESContext::PresentFrame(')
        ordinary = present.split('\n  if (m_dvOrdinaryFrame)\n', 1)[1]
        ordinary = ordinary[:ordinary.index('    if (!submitted)')]
        ordinary = ordinary[ordinary.index('{') + 1:].replace('return;', 'return false;') + '\nreturn submitted;'
        hdr = present.split('  if (m_hdrConversion)\n', 1)[1]
        packed422 = re.search(r'const bool packed422 = [^;]+;', hdr).group()
        hdr = hdr[hdr.index('        auto drm ='):hdr.index('      }\n      else if (asynchronous')]
        end = body(context, 'bool CWinSystemGbmGLESContext::EndDVBridge(')
        captured = body(end, 'if (m_dvState.Captured())')
        immediate = captured[captured.index('    AnnounceCB1Mode(false);'):captured.index('    if (!restored)')]
        signature = re.search(r'bool FlipDVBridgePage\([^;]+;', header).group()
        program = r'''
#include <cassert>
#include <functional>
#include <cstdint>
#include <memory>
#include <mutex>
#include <queue>
#include <string>
#include "cores/VideoPlayer/CB1ToneCurveRoute.h"
#include "windowing/gbm/SDROutputGamut.h"
#include "windowing/gbm/OutputSignal.h"
using KODI::WINDOWING::GBM::HdrReferenceGuard;
using KODI::WINDOWING::GBM::SDRHDMIAMDGuard;
using KODI::WINDOWING::GBM::SDRHDMIExactDepth;
using KODI::WINDOWING::GBM::SDRHDMIYcbcr;
using KODI::WINDOWING::GBM::SDRHDMIColorFormatName;
#include <string_view>
#include <optional>
#include <vector>
struct gbm_bo {unsigned format=1;};
constexpr unsigned DRM_FORMAT_XRGB8888=1,DRM_FORMAT_ARGB8888=2;
constexpr unsigned DRM_MODE_FLAG_INTERLACE=1,DRM_MODE_FLAG_DBLSCAN=2;
enum {DVBRIDGE_GAMUT_BT709,DVBRIDGE_GAMUT_BT2020};
enum {AVCOL_TRC_BT709,AVCOL_PRI_BT709,AVCOL_PRI_BT2020,AVCOL_SPC_BT709,AVCOL_SPC_BT2020_NCL};
struct VideoPicture {int color_transfer{},color_primaries{},color_space{},colorBits{};
 struct {unsigned informationGeneration=1;} doviSourceInfo;};
struct CServiceBroker {
 static CServiceBroker& GetDataCacheCore(){static CServiceBroker service;return service;}
 unsigned GetVideoProcessingGeneration()const{return 1;}
};
unsigned gbm_bo_get_format(gbm_bo* bo){return bo->format;}
unsigned gbm_bo_get_width(gbm_bo*){return 3840;}
unsigned gbm_bo_get_height(gbm_bo*){return 2160;}
struct CResolutionUtils {static bool IsCB1RefreshRate(double){return true;}};
struct DRM {virtual ~DRM()=default;};
inline constexpr int QUIRK_AMD_HDR10_HDMI_AUTO_FORMAT = 4;
struct CDRMAtomic:DRM {
 void RequireNativeHDR10CTAMode(){assert(false);}
 bool StableDPHDR10Rejected() const { return false; }
 bool HasQuirk(int)const{return false;}
 struct Connector {std::string_view GetType()const{return "HDMI-A";}
  const char* HDR10Property(uint64_t)const{return "DVBRIDGE_HDR10_DEEP_COLOR";}
  unsigned GetPropertyId(std::string_view)const{return 0;}
  bool strict=false;bool SupportsProperty(const char* name){return strict && std::string_view(name)=="DVBRIDGE_HDR10_DEEP_COLOR";}
  std::optional<int> GetPropertyEnumValue(const char*,const char*)const{return {};}
  unsigned GetId()const{return 0;}
  uint64_t VideoEpoch()const{return 0;}
  std::optional<uint64_t> GetPropertyValue(const char*)const{return {};}}connector;
 struct Mode {unsigned hdisplay=3840,vdisplay=2160,flags=0,htotal=4400,vtotal=2250,clock=594000;}mode;
 bool stageOK=true,commitOK=true,active=false;unsigned accepted=0,missing=0;
 int stagedHDR=-1,stagedGuard=-1;
 unsigned rejectAttempt=0,activationFailures=0;
 bool modeRejected=false;
 unsigned DVActivationFailures()const{return activationFailures;}
 bool DVActivationModeTestRejected()const{return modeRejected;}
 std::vector<int> attemptedHDR,attemptedGuard;
 gbm_bo* acceptedBuffer=nullptr;
 auto* GetConnector(){return &connector;} auto* GetSelectedMode(){return &mode;}
 bool RestoreHDR10Guard(uint64_t value){return AddProperty(GetConnector(),"DVBRIDGE_HDR10_DEEP_COLOR",value);}
 bool AddProperty(Connector*,const char* name,int value){if(std::string_view(name)=="DVBRIDGE_HDR10_DEEP_COLOR")stagedGuard=value;return true;}
 bool IsActive(){return active;} bool IsSelectedModeCommitted(){return true;}
 void SetActive(bool value){active=value;}
 bool HasPendingCB1Page(){return false;}
 bool FlipPageTransactional(gbm_bo* bo,bool,bool=false){
   if(!bo){++missing;return false;}
   attemptedHDR.push_back(stagedHDR);attemptedGuard.push_back(stagedGuard);stagedGuard=-1;
   stagedHDR=-1;
   if(!commitOK || attemptedHDR.size()==rejectAttempt)return false;
   ++accepted;acceptedBuffer=bo;return true;
 }
 void StageHDR10Plus(int,int,bool required=false){assert(!required);}
 bool LastCommitFellBack()const{assert(false);return false;}
 void SetCB1PresentationPts(double){}
 bool HDR10PlusActive(){return false;}
};
struct CDVBridgeState {
 enum class Backend{KERNEL,NVIDIA};Backend backend=Backend::NVIDIA;bool captured=true;
 bool Captured(){return captured;}Backend CapturedBackend(){return backend;}
 int capturedHDR=461;
 bool Stage(CDRMAtomic& drm,bool restore){if(restore){drm.stagedHDR=capturedHDR;if(drm.connector.strict)drm.stagedGuard=0;}return drm.stageOK;}
 void Restored(){captured=false;}
};
struct Surface {
 struct CGBMSurfaceBuffer {
   gbm_bo buffer;bool available;explicit CGBMSurfaceBuffer(bool available):available(available){}
   gbm_bo* external{};std::shared_ptr<void> lease;
   CGBMSurfaceBuffer(gbm_bo* bo,std::shared_ptr<void> owner)
     :available(true),external(bo),lease(std::move(owner)){}
   gbm_bo* Get(){return external?external:available?&buffer:nullptr;}
 };
 bool m_surface=true;
 std::unique_ptr<CGBMSurfaceBuffer> m_pendingBuffer,m_scanoutBuffer;
 std::queue<std::unique_ptr<CGBMSurfaceBuffer>> m_buffers;
 Surface& GetDevice(){return *this;}Surface& GetSurface(){return *this;}
 gbm_bo* LockTransactionalBuffer() @LOCK@
 gbm_bo* AdoptTransactionalBuffer(gbm_bo* buffer,std::shared_ptr<void> lease) @ADOPT@
 void CompleteTransactionalBuffer(bool presented) @COMPLETE@
 void EndTransactionalMode() @END@
};
constexpr int LOGINFO=0;
namespace DVBRIDGE {
bool BetaExtensiveDiagnosticsEnabled(){return false;}
template<class... T>bool DiagnosticLog(T...){return false;}
struct PlaybackNotification{static void OrdinaryOutputAccepted(bool){}};}
struct Window {
 bool m_packedHDR10TenBit=false;
 bool m_dvActivating=false;
 unsigned m_dvAttemptFailures=0,m_expansionDepth=0;
 std::mutex m_dvCapabilityMutex;
 std::pair<uint64_t,std::string> m_expansionOutput;
 std::pair<uint64_t,std::string> SDRBT2020OutputKey()const{return {7,"HDMI-A"};}
 unsigned HDR10Reference42212Depth()const{return 16;}
 unsigned HDR10Reference42210Depth()const{return 10;}
 std::shared_ptr<const VideoPicture> m_deferredOrdinaryPicture;
 enum class OrdinaryDraw { Deferred, Awaiting, Attempted, Drawn };
 OrdinaryDraw m_deferredOrdinaryDraw=OrdinaryDraw::Deferred;
 Window& GetGfxContext(){return *this;}
 bool IsFullScreenVideo()const{return true;}
 bool CancelDeferredOrdinaryVideo(){assert(false);return false;}
 std::shared_ptr<DRM> m_DRM=std::make_shared<CDRMAtomic>();
 std::shared_ptr<Surface> m_GBM=std::make_shared<Surface>();
 CDVBridgeState m_dvState;bool m_dvStopPending=false,m_sdrConversion=false;
 struct {struct {struct {int gamut=DVBRIDGE_GAMUT_BT709;}sdr;}policy;unsigned hdr10Reference42212{};bool hdr10Reference44412{},hdr10Reference42210{};
   bool expansion=false;
   bool ExpandsSDRToHDR10()const{return expansion;}
   unsigned NextExpansionDepth(unsigned depth12,unsigned depth10)const @NEXT_DEPTH@
 }m_dvSelection;
 unsigned SDRHDMIOutputFormat(bool)const{return 0;}
 uint64_t NativeSDRHDMIFormatGuard(unsigned format)const{assert(!format);return 0;}
 bool SDRBT2020DeepColorSupported()const{return false;}
 bool m_convertedSDRYuv422=false;
 std::optional<uint64_t> ConvertedSDRBT2020Yuv422()const{assert(false);return {};}
 std::optional<uint64_t> SDRBT2020MaxBpc()const{assert(false && "legacy transport must not request a wide-SDR floor");return {};}
 struct {
   bool captured=false;
   unsigned staged=0;
   bool Captured(){return captured;}
   std::optional<uint64_t> Before(const char*)const{assert(false);return {};}
   bool Stage(CDRMAtomic&,bool,std::optional<uint64_t>,std::optional<uint64_t> colorFormat,
              std::optional<uint64_t> wideSDRMaxBpc,uint64_t wideSDRGuard,uint64_t nativeGuard){
     assert(wideSDRGuard==1 && !nativeGuard);
     ++staged;
     assert(!wideSDRMaxBpc && "legacy transport must not assert the AMD guard");
     return !colorFormat;}
 } m_cb1ConnectorState;
 std::optional<bool> m_cb1LimitedRange=true;
 bool m_cb1RestoringPreferences=false,m_hdrConversion=false;
 std::optional<uint64_t> m_cb1BroadcastRange,m_hdr10AutoColorFormat;
 void ApplyColorspace(){}
 std::optional<int> m_queuedColorspace;
 int GetOutputBitDepth(){return 8;}
 void SetHDR(const VideoPicture* picture){
   assert(!picture);
   std::static_pointer_cast<CDRMAtomic>(m_DRM)->stagedHDR=0;
 }
 void SetColorimetry(const VideoPicture* picture){assert(!picture);}
 void SetColorimetryForOutput(const VideoPicture*,bool,std::optional<bool>){assert(false);}
 double m_preparedRenderPts{};
 struct Source {unsigned stream{},picture{};operator unsigned() const{return stream;}};
 Source m_preparedSource{7,1},m_hdr10plusCurveBinding{};
 unsigned m_cb1PageSource{},m_cb1DisplayedSource{},m_hdr10plusCurvePort{};
 uint64_t m_hdr10plusCurveEdid{};double m_preparedSourcePts{};
 void TrackCB1VideoPage(bool pending) @TRACK@
 std::optional<uint64_t>m_hdrDeepColorPrevious;
 enum class PascalHDRMode {None,Conversion,Native};
 PascalHDRMode m_pascalHDRMode=PascalHDRMode::None;
 std::shared_ptr<gbm_bo> BlitNativePascalHDRFrame(){assert(m_pascalHDRMode!=PascalHDRMode::Native);return {};}
 bool NativePacked422()const{return false;}
 bool StageNativeHDR10(bool force){assert(force);return true;}
 void CompleteNativeHDR10(bool accepted){assert(accepted);}
 bool StageNativePascalHDR10(){assert(false);return false;}
 void StageNativeHDR10Plus(){assert(false);}
 struct AlternateScanout {unsigned accepted{};void Presented(){++accepted;}};
 AlternateScanout scanout;AlternateScanout* m_pascalHDRScanout=&scanout, *m_packedHDR=nullptr;
 struct EGL {bool TrySwapBuffers(){return true;}} m_eglContext;
 bool PrepareOrdinaryDVOutput(void*){return true;}
 // No authored native curve is requested by this transport restoration fixture.
 bool CanPresentNativeCurve(){return true;}
 template<class Submit>bool SubmitNativeCurveRestore(CDRMAtomic&,Submit submit){return submit();}
 bool CompleteDVBridgePage(){return true;}bool SupportsDVOutputMode(){return true;}
 bool StageTransportPreferences() @TRANSPORT@
 bool StageCB1ConnectorPreferences(bool restore) @PREFERENCES@
 bool RequeueOutputProperties(){return true;}bool FloatOutputUsable(){return true;}
 void AnnounceCB1Mode(bool){}void CompleteCB1Mode(bool,bool){}
 @SIGNATURE@
 bool SameDrawableRestore(){const bool traceRestore=DVBRIDGE::BetaExtensiveDiagnosticsEnabled(); @IMMEDIATE@ return restored;}
 bool Ordinary(bool rendered){@ORDINARY@}
 bool HDR(std::shared_ptr<gbm_bo> carrier={}){auto* scanout=m_pascalHDRScanout;bool presented=false,asynchronous=false;
   // This fixture exercises the circuit without a curve.
   constexpr bool signalChange=false,guardedCurve=false,authoredHDR10=false;
   @PACKED_422@
   constexpr int gamut=DVBRIDGE_GAMUT_BT709;
   constexpr unsigned sdrFormat=0;
   constexpr unsigned sdrDepth=SDRHDMIExactDepth(sdrFormat);
   constexpr bool sdrYcbcr=SDRHDMIYcbcr(sdrFormat);
   std::optional<int> m_sdrSignal;
   [[maybe_unused]] bool signalRejected=false;
   struct {int hdr10plus=0,informationGeneration=1;bool hdr10plusAccepted=false,requireHDR10Plus=false;Source identity{};double hdr10plusSourcePts{};unsigned hdr10LinkBits{};}submitted;
   bool retryExpansion=false;
   @HDR@
   assert(retryExpansion==(m_expansionDepth!=0));
   return presented;
 }
};
@FLIP@
int main(){
 {
   Window legacy;
   legacy.m_cb1ConnectorState.captured=true;
   legacy.m_sdrConversion=true;
   legacy.m_dvSelection.policy.sdr.gamut=DVBRIDGE_GAMUT_BT2020;
   assert(legacy.StageCB1ConnectorPreferences(false));
   assert(legacy.m_cb1ConnectorState.staged==1);
   assert(legacy.StageCB1ConnectorPreferences(true));
   assert(legacy.m_cb1ConnectorState.staged==2);
 }
 // A desktop resize can restore the transport on the current drawable while stop is pending.
 for(bool stopping:{false,true}){
   for(bool nvidia:{false,true}){
     Window w;
     w.m_dvStopPending=stopping;
     w.m_dvState.backend=nvidia?CDVBridgeState::Backend::NVIDIA:CDVBridgeState::Backend::KERNEL;
     auto drm=std::static_pointer_cast<CDRMAtomic>(w.m_DRM);
     drm->active=true;
     // Reject the second leg of an NVIDIA restart or the sole kernel commit.
     drm->rejectAttempt=nvidia?2:1;
     assert(!w.SameDrawableRestore() && w.m_dvState.Captured());
     assert(w.SameDrawableRestore() && !w.m_dvState.Captured());
     assert(drm->attemptedHDR.size()==(nvidia?4:2));
     for(int metadata:drm->attemptedHDR)
       assert(metadata==(stopping?0:w.m_dvState.capturedHDR));
   }
 }
 for(bool expansion:{false,true})for(bool newFailure:{false,true})for(bool rejected:{false,true}){
   Window w;
   auto drm=std::static_pointer_cast<CDRMAtomic>(w.m_DRM);
   w.m_dvActivating=true;
   w.m_dvSelection.expansion=expansion;
   drm->commitOK=false;
   drm->activationFailures=newFailure?1:0;
   drm->modeRejected=rejected;
   assert(!w.HDR() && w.m_dvState.captured && !w.m_GBM->m_pendingBuffer);
   bool retry=expansion && newFailure && rejected;
   assert(w.m_expansionDepth==(retry?12u:0u));
   assert((w.m_expansionOutput==w.SDRBT2020OutputKey())==retry);
 }
 for(bool hdr:{false,true})for(bool nvidia:{true,false})for(bool active:{false,true})
 for(bool alternate:{false,true}){
   if(alternate&&!hdr)continue;
   auto carrier=alternate?std::make_shared<gbm_bo>():nullptr;
   Window window;auto drm=std::dynamic_pointer_cast<CDRMAtomic>(window.m_DRM);
   window.m_dvState.backend=nvidia?CDVBridgeState::Backend::NVIDIA:CDVBridgeState::Backend::KERNEL;
   drm->active=active;drm->connector.strict=true;
   bool result=hdr?window.HDR(carrier):window.Ordinary(true);
   assert(result && "NVIDIA restoration must not acquire the same GBM buffer twice");
   assert(drm->missing==0 && drm->acceptedBuffer);
   assert(drm->accepted==(nvidia&&active?2u:1u));
   if(hdr) for(int guard:drm->attemptedGuard) assert(guard==1 && "every converted HDR destination commit must retain the strict guard");
   assert(!window.m_GBM->m_pendingBuffer);
   auto& surface=*window.m_GBM;
   assert(drm->acceptedBuffer==(nvidia?surface.m_buffers.back()->Get():surface.m_scanoutBuffer->Get()));
   assert(window.scanout.accepted==(alternate?1u:0u));
   assert(window.m_cb1DisplayedSource==(hdr?window.m_preparedSource:0));
   if(carrier) assert(drm->acceptedBuffer==carrier.get());
   assert(nvidia ? !window.m_dvState.captured : window.m_dvState.captured);
   Window failed;auto fd=std::dynamic_pointer_cast<CDRMAtomic>(failed.m_DRM);
   fd->commitOK=false;
   assert(!(hdr?failed.HDR(carrier):failed.Ordinary(true)) && failed.m_dvState.captured);
   assert(failed.scanout.accepted==0);
   assert(failed.m_cb1DisplayedSource==0 && failed.m_cb1PageSource==0);
   assert(!failed.m_GBM->m_pendingBuffer);
   fd->commitOK=true;
   assert(hdr?failed.HDR(carrier):failed.Ordinary(true));
   if(hdr&&nvidia&&active){
     Window retry;auto rd=std::static_pointer_cast<CDRMAtomic>(retry.m_DRM);
     rd->active=true;rd->connector.strict=true;rd->rejectAttempt=1;
     assert(retry.HDR(carrier));
     assert(rd->attemptedGuard.size()==2);
     for(int guard:rd->attemptedGuard)assert(guard==1);
   }
   Window absent;absent.m_GBM->m_surface=false;
   assert(!(hdr?absent.HDR():absent.Ordinary(true)) && absent.m_dvState.captured);
 }
}
'''
        for marker, value in {
            'NEXT_DEPTH': body(selection, 'unsigned NextExpansionDepth('),
            'LOCK': body(surface, 'gbm_bo* CGBMUtils::CGBMDevice::CGBMSurface::LockTransactionalBuffer('),
            'ADOPT': body(surface, 'gbm_bo* CGBMUtils::CGBMDevice::CGBMSurface::AdoptTransactionalBuffer('),
            'COMPLETE': body(surface, 'void CGBMUtils::CGBMDevice::CGBMSurface::CompleteTransactionalBuffer('),
            'END': body(surface, 'void CGBMUtils::CGBMDevice::CGBMSurface::EndTransactionalMode('),
            'SIGNATURE': signature, 'ORDINARY': ordinary, 'HDR': hdr, 'PACKED_422': packed422,
            'IMMEDIATE': immediate,
            'TRACK': body(context, 'void CWinSystemGbmGLESContext::TrackCB1VideoPage('),
            'TRANSPORT': body(context, 'bool CWinSystemGbmGLESContext::StageTransportPreferences('),
            'PREFERENCES': body(context, 'bool CWinSystemGbmGLESContext::StageCB1ConnectorPreferences('),
            'FLIP': 'bool Window::FlipDVBridgePage' +
                window.split('bool CWinSystemGbm::FlipDVBridgePage', 1)[1].split('{', 1)[0] +
                body(window, 'bool CWinSystemGbm::FlipDVBridgePage('),
        }.items():
            program = program.replace('@' + marker + '@', value)
        with tempfile.TemporaryDirectory(prefix='nvidia-restore-') as temporary:
            code, binary = Path(temporary)/'check.cpp', Path(temporary)/'check'
            code.write_text(program)
            build = subprocess.run(['c++', '-std=c++20', '-fsanitize=address,undefined', '-I' + str(TREE / 'xbmc'),
                                    str(code), '-o', str(binary)], capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stderr)
            run = subprocess.run([str(binary)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
