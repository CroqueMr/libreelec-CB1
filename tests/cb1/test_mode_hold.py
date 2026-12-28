"""Held display changes notify around commits, including refused first output."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from test_native_video_source import TREE, body


class ModeHoldTests(unittest.TestCase):
    def test_desktop_resolution_survives_transient_display_retirement(self):
        source = (TREE / 'xbmc/windowing/GraphicContext.cpp').read_text()
        retry = body(source, 'void CGraphicContext::RetryDesktopResolution(bool initial)')
        flip = body(source, 'void CGraphicContext::Flip(')
        self.assertLess(flip.index('PresentRender('), flip.index('RetryDesktopResolution('))
        switch = body(source, 'bool CGraphicContext::SetVideoResolutionInternal(')
        self.assertLess(switch.index('m_desktopResolutionRequest.reset()'),
                        switch.index('res == lastRes'))
        program = r'''
#include <algorithm>
#include <cassert>
#include <chrono>
#include <mutex>
#include <optional>
using namespace std::chrono_literals;
enum RESOLUTION { RES_DESKTOP=16, FILM=37, OTHER=38 };
enum { ADJUST_REFRESHRATE_ON_START=3 };
struct CSettings {
 static constexpr int SETTING_VIDEOPLAYER_ADJUSTREFRESHRATE=0;
 CSettings* GetSettings(){return this;}
 int mode=2;
 int GetInt(int){return mode;}
};
struct CApplicationPlayer {
 bool playing=false;
 bool IsPlaying(){return playing;}
};
struct Components {
 CApplicationPlayer player;
 template<class T> T* GetComponent(){return &player;}
};
struct CDisplaySettings {
 RESOLUTION current=RES_DESKTOP;
 RESOLUTION GetCurrentResolution(){return current;}
 static CDisplaySettings& GetInstance(){static CDisplaySettings d;return d;}
};
struct CServiceBroker {
 static Components& GetAppComponents(){static Components app;return app;}
 static CSettings* GetSettingsComponent(){static CSettings settings;return &settings;}
};
enum { LOGDEBUG, LOGINFO, LOGWARNING };
struct CLog { template<class... Args> static void Log(Args&&...) {} };
enum Result { ACCEPTED, DEFERRED, FAILED };
bool deferred=false;
bool ConsumeDesktopModeDeferral(){bool value=deferred;deferred=false;return value;}
struct CGraphicContext : std::recursive_mutex {
 struct DesktopResolutionRequest {
  RESOLUTION resolution;
  std::chrono::steady_clock::time_point deadline;
 };
 std::optional<DesktopResolutionRequest> m_desktopResolutionRequest;
 bool m_bFullScreenRoot=true,m_bFullScreenVideo=false;
 RESOLUTION displayed=FILM;
 Result result=ACCEPTED;
 int attempts=0;
 bool SetVideoResolutionInternal(RESOLUTION res,bool,bool desktopRestore){
  assert(desktopRestore);
  ++attempts;
  if(result==DEFERRED) deferred=true;
  if(result==ACCEPTED) displayed=res;
  return result==ACCEPTED;
 }
 void RetryDesktopResolution(bool initial) RETRY
 void request(){m_desktopResolutionRequest={{RES_DESKTOP,std::chrono::steady_clock::now()+2s}};}
};
int main(){
 CGraphicContext ctx;
 ctx.request();ctx.result=DEFERRED;ctx.RetryDesktopResolution(true);
 assert(ctx.attempts==1 && ctx.m_desktopResolutionRequest && ctx.displayed==FILM);
 ctx.result=ACCEPTED;ctx.RetryDesktopResolution(false);
 assert(ctx.attempts==2 && !ctx.m_desktopResolutionRequest && ctx.displayed==RES_DESKTOP);

 ctx.request();ctx.result=FAILED;deferred=true;ctx.RetryDesktopResolution(true);
 assert(ctx.attempts==3 && !ctx.m_desktopResolutionRequest);

 ctx.request();CServiceBroker::GetAppComponents().player.playing=true;
 ctx.RetryDesktopResolution(false);
 assert(ctx.attempts==3 && !ctx.m_desktopResolutionRequest);
 CServiceBroker::GetAppComponents().player.playing=false;

 ctx.request();CServiceBroker::GetSettingsComponent()->mode=ADJUST_REFRESHRATE_ON_START;
 ctx.RetryDesktopResolution(false);
 assert(ctx.attempts==3 && !ctx.m_desktopResolutionRequest);
 CServiceBroker::GetSettingsComponent()->mode=2;

 ctx.request();CDisplaySettings::GetInstance().current=OTHER;
 ctx.RetryDesktopResolution(false);
 assert(ctx.attempts==3 && !ctx.m_desktopResolutionRequest);
 CDisplaySettings::GetInstance().current=RES_DESKTOP;

 ctx.request();ctx.m_desktopResolutionRequest->deadline=std::chrono::steady_clock::now()-1s;
 ctx.result=DEFERRED;ctx.RetryDesktopResolution(false);
 assert(ctx.attempts==4 && !ctx.m_desktopResolutionRequest);
 ctx.request();ctx.m_desktopResolutionRequest->deadline=std::chrono::steady_clock::now()-1s;
 ctx.result=ACCEPTED;ctx.RetryDesktopResolution(false);
 assert(ctx.attempts==5 && !ctx.m_desktopResolutionRequest);
}
'''.replace('RETRY', retry)
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / 'desktop-restore'
            subprocess.run(['c++', '-std=c++20', '-Wall', '-Wextra', '-Werror', '-x', 'c++',
                            '-', '-o', str(binary)], input=program, text=True, check=True)
            subprocess.run([str(binary)], check=True)

    def test_disc_stream_changes_delegate_resolution_to_the_render_thread(self):
        source = (TREE / 'xbmc/cores/VideoPlayer/VideoPlayer.cpp').read_text()
        opening = body(source, 'bool CVideoPlayer::OpenVideoStream(')
        resolve = opening.index('const bool nativeDV =')
        trigger = opening.index('m_renderManager.TriggerUpdateResolution', resolve)
        mode = opening[resolve:trigger]
        synchronous = body(mode, 'if (!pMenus && !dvStartupModeSet)')
        if 'm_dvStartupPlaybackPending' in opening:
            startup = body(opening, 'if (window && m_dvStartupPlaybackPending && !pMenus && !hint.interlaced')
            callback = body(startup, 'auto setStartupMode = [&]')
            selector = body(startup, 'auto selectPlayerLedFallback = [&]')
            self.assertIn('selectPlayerLedFallback(', callback)
            self.assertIn('PlayerLedStartupHDR10Resolution(', selector)
            self.assertIn('GetDVOutputCapabilities(nullptr, true).playerLed', selector)
            self.assertIn('m_dvStartupPlaybackPending = true;', body(source, 'void CVideoPlayer::Prepare('))
            self.assertIn('m_dvStartupPlaybackPending = false;', opening)
        else:
            startup = body(opening, 'if (window && !m_HasVideo && !pMenus && !hint.interlaced')
            callback = body(startup, 'auto setStartupMode = [&]')
            self.assertIn('PlayerLedStartupHDR10Resolution(', callback)
        self.assertIn('ChoosePlaybackResolution(', callback)
        self.assertIn('SetVideoResolution(resolution, false)', callback)
        self.assertIn('SendMsg(TMSG_CALLBACK', startup)
        self.assertEqual(mode.count('SetVideoResolution('), 1)
        self.assertIn('SetVideoResolution(', synchronous)
        self.assertIn('nativeDV', opening[trigger:opening.index(';', trigger)])

    def test_native_hdr_start_carries_timing_with_the_first_picture(self):
        source = (TREE / 'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text()
        opening = body(source, 'bool CWinSystemGbmGLESContext::SetFullScreen(')
        present = body(source, 'void CWinSystemGbmGLESContext::PresentFrame(')
        self.assertIn('modeChangeNativeHDR.load()', opening)
        self.assertIn('SupportsHDR10()', opening)
        self.assertIn('SupportsHLG()', opening)
        self.assertIn('rendered && m_videoSourceSideData', present)
        self.assertIn('!ordinaryPicture', present)

    def test_first_output_keeps_held_mode_until_real_receipt_across_deadline(self):
        source=(TREE/'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text()
        present=body(source,'void CWinSystemGbmGLESContext::PresentFrame(bool rendered, bool videoLayer)')
        # Execute the actual entry gate before the unchanged restoration branches.
        gate=present.split('  if (m_dvStopPending && !m_dvOrdinaryFrame',1)[0]+'\n#endif\n++pastGate;\n}'
        complete=body(source,'bool CWinSystemGbmGLESContext::CompleteDVModeSwitch(')
        receipt=body(source,'void CWinSystemGbmGLESContext::CompleteCB1Mode(')
        program=r'''
#define HAVE_DVBRIDGE
#include "ModeChangeHold.h"
#include <cassert>
#include <chrono>
#include <cstdint>
#include <memory>
#include <mutex>
#include <thread>
using namespace KODI::WINDOWING::GBM;
int64_t now=0;
namespace DVBRIDGE {
 int64_t DiagnosticNowMs(){return now;}
 enum class OutputReason {None,ActivationFailed};
 enum class OutputRoute {NativeDV,HDR10,SDR,PlayerLed};
}
struct VideoPicture {};
struct CDRMAtomic {
 bool committed=false;
 bool IsSDRRestorePending(){return false;}
 bool IsSelectedModeCommitted(){return committed;}
};
struct Manager {void MarkDirty(){}};
struct GUI {Manager manager;Manager& GetWindowManager(){return manager;}};
struct Settings {Settings* GetSettings(){return this;}int GetInt(const char*){return 3;}};
struct Cache {uint64_t GetVideoProcessingGeneration(){return 1;}};
struct CServiceBroker {
 static GUI* GetGUI(){static GUI g;return &g;}
 static Settings* GetSettingsComponent(){static Settings s;return &s;}
 static Cache& GetDataCacheCore(){static Cache c;return c;}
};
struct Timer {void Set(std::chrono::milliseconds){}};
struct State {bool captured=false;bool Captured(){return captured;}};
struct Window {
 struct { unsigned polls{}; void Poll() { ++polls; } } m_managedStudio;
 bool m_nativeCurveFrameAbandoned{};
 CModeChangeHold m_modeHold;CHeldModeAnnouncement m_modeAnnouncement;
 std::shared_ptr<CDRMAtomic> m_DRM=std::make_shared<CDRMAtomic>();
 State m_dvState;bool m_hdrConversion=false,m_dvFrame=false,m_dvOrdinaryFrame=false,pageReady=true,supported=true;
 struct Draw {int circuit{};}; std::shared_ptr<Draw> m_nativeCurveDraw; Draw m_nativeKodiPQ;
 bool m_dvNativeFailed=false,m_dvHDR10Failed=false,m_dvSDRFailed=false,m_dvPlayerLedFailed=false,m_dvFallbackActive=false;
 struct {DVBRIDGE::OutputRoute route=DVBRIDGE::OutputRoute::NativeDV;}m_dvSelection;
 std::mutex m_dvCapabilityMutex;Timer m_dispResetTimer;
 DVBRIDGE::OutputReason m_dvActivationReason=DVBRIDGE::OutputReason::None;
 uint64_t m_dvFailedStream=0,m_dvFailedPolicy=0,m_dvActivationStream=9,m_dvActivationPolicy=2;
 int pastGate=0;
 struct Bridge {
   bool PlayerLedCpuHealthy(){return true;}
   uint64_t PendingSourceGeneration(){return 1;}
 };Bridge* m_dvBridge=nullptr;
 bool m_dvActivating=false,m_cb1FramePending=false;
 std::shared_ptr<int> m_videoSourceSideData;
 void RejectDVOutputSurface(){assert(false);}
 void DiscardDVBridgeFrame(){assert(false);}
 bool CompleteDVBridgePage(int){return pageReady;}
 bool SupportsDVOutputMode(){return supported;}
 bool SupportsSDRConversion(){return supported;}
 struct LldvStatus{bool currentTiming;};
 LldvStatus GetLldvConnectorStatus(){return {supported};}
 void ResetDVActivation(const VideoPicture*){}
 void tick(bool rendered=false,bool videoLayer=false) GATE
 bool complete(const VideoPicture& picture) COMPLETE
 void receipt(bool accepted,bool transport) RECEIPT
};
void first_output(bool converted) {
 Window w;VideoPicture picture;
 now=0;w.m_modeHold.Start(now);w.m_modeAnnouncement.Held();
 // Real first picture captured just before the observed 3-second boundary.
 now=2999;w.m_dvState.captured=!converted;w.m_hdrConversion=converted;
 now=3001;w.tick();
 assert(w.m_modeHold.Holding()==CModeChangeHold::Kind::START &&
        "a prepared output must retain ownership until its real flip");
 assert(w.pastGate==1 && "stop/recovery/restoration must remain reachable");
 assert(w.complete(picture) && !w.m_dvNativeFailed);
 // A first frame that never arrives can still be stopped/restored after expiry.
 now=4000;w.tick();assert(w.pastGate==2);
 assert(w.m_modeAnnouncement.Before(false));w.receipt(false,false);
 now=5000;w.tick();assert(w.pastGate==3);
 assert(w.m_managedStudio.polls == 3);
 assert(w.m_modeAnnouncement.Before(false));w.receipt(true,false);
 w.m_dvState.captured=false;w.m_hdrConversion=false;w.m_DRM->committed=true;
 assert(w.m_modeHold.Holding()==CModeChangeHold::Kind::NONE);
 assert(w.complete(picture));
 // Normal first output also closes the hold at its real accepted receipt.
 Window accepted;now=0;accepted.m_modeHold.Start(now);accepted.m_modeAnnouncement.Held();
 accepted.m_dvState.captured=!converted;accepted.m_hdrConversion=converted;
 now=3001;accepted.tick();assert(accepted.complete(picture));
 accepted.m_dvFrame=true;accepted.tick();assert(accepted.pastGate==2);
 assert(accepted.m_modeAnnouncement.Before(true));accepted.receipt(true,true);
 assert(accepted.m_modeHold.Holding()==CModeChangeHold::Kind::NONE);
 accepted.m_DRM->committed=true;assert(accepted.complete(picture));
}
int main(){
 first_output(false);first_output(true);
 // Native HDR metadata alone does not let a GUI-only frame consume the mode.
 Window ordinary;
 now=0;ordinary.m_modeHold.Start(now, true);
 ordinary.tick(true,false);
 assert(ordinary.pastGate==0);
 ordinary.m_videoSourceSideData=std::make_shared<int>(1);
 ordinary.tick(false,false);
 assert(ordinary.pastGate==0);
 ordinary.tick(true,false);
 assert(ordinary.pastGate==1);
 Window nativePending;
 nativePending.m_modeHold.Start(0);
 nativePending.m_videoSourceSideData=std::make_shared<int>(1);
 nativePending.tick(true,false);
 assert(nativePending.pastGate==0);
 // No producer: the existing deadline still releases the ordinary commit.
 Window idle;now=0;idle.m_modeHold.Start(now);
 now=2999;idle.tick();assert(idle.pastGate==0);
 now=3001;idle.tick();assert(idle.pastGate==1);
 assert(idle.m_modeHold.Holding()==CModeChangeHold::Kind::NONE);
 VideoPicture picture;assert(!idle.complete(picture) && idle.m_dvNativeFailed);
 // Ready native first frame closes the hold only with an accepted receipt.
 Window native;now=0;native.m_modeHold.Start(now);native.m_modeAnnouncement.Held();
 native.m_dvState.captured=true;native.m_dvFrame=true;now=3001;native.tick();
 assert(native.pastGate==1 && native.complete(picture));
 assert(native.m_modeAnnouncement.Before(true));native.receipt(false,true);
 assert(native.m_modeAnnouncement.Pending()==CHeldModeAnnouncement::Step::BEFORE_ORDINARY);
 native.m_dvFrame=false;native.tick();assert(native.pastGate==2);
 assert(native.m_modeAnnouncement.Before(false));native.receipt(true,false);
 native.m_dvState.captured=false;native.m_DRM->committed=true;
 assert(native.complete(picture));
 // Unsupported output and missing DRM must still fail even during START.
 Window unsupported;now=0;unsupported.m_modeHold.Start(now);unsupported.supported=false;
 assert(!unsupported.complete(picture));
 Window missing;missing.m_modeHold.Start(now);missing.m_DRM.reset();
 assert(!missing.complete(picture));
 Window pending;pending.m_modeHold.Start(now);pending.pageReady=false;
 now=4000;pending.tick();assert(pending.pastGate==0);
}
'''.replace('GATE',gate).replace('COMPLETE',complete).replace('RECEIPT',receipt)
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);(root/'test.cpp').write_text(program)
            build=subprocess.run(['c++','-std=c++20','-fsanitize=address,undefined',
                '-fno-omit-frame-pointer','-I'+str(TREE/'xbmc/windowing/gbm'),
                str(root/'test.cpp'),'-o',str(root/'test')],capture_output=True,text=True)
            self.assertEqual(build.returncode,0,build.stderr)
            result=subprocess.run([str(root/'test')],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_renderer_carries_startup_intent_with_its_native_resolution_request(self):
        method=body((TREE/'xbmc/cores/VideoPlayer/VideoRenderers/RenderManager.cpp').read_text(),
                    'void CRenderManager::UpdateResolution()')
        renderer=(TREE/'xbmc/cores/VideoPlayer/VideoRenderers/RenderManager.cpp').read_text()
        requested=body(renderer,'void CRenderManager::RequestResolutionUpdate()')
        deferred=body((TREE/'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text(),
                      'bool CWinSystemGbmGLESContext::ConsumeDVModeSwitchDeferral()')
        program=r'''
#define HAVE_DVBRIDGE
#include <atomic>
#define CWinSystemGbmDVContext CWinSystemGbmGLESContext  // Kodi's GL/GLES context alias
#include <cassert>
#include <chrono>
#include <functional>
#include <optional>
#include <string>
using namespace std::chrono_literals;
using RESOLUTION=int;
constexpr int LOGWARNING=0;
struct CLog { static inline int warnings=0; static void Log(int,const char*){++warnings;} };
namespace XbmcThreads {
inline std::chrono::milliseconds now{};
template<class T=void> struct EndTime {
 std::chrono::milliseconds expires;
 explicit EndTime(std::chrono::milliseconds wait):expires(now+wait){}
 bool IsTimePast() const {return now>=expires;}
};
}
constexpr int ADJUST_REFRESHRATE_OFF=0;
namespace DVBRIDGE {
inline std::atomic<int> modeChangeResolution{-1};
inline thread_local std::optional<int> guiModeChangeResolution;
}
struct CSettings {static constexpr const char* SETTING_VIDEOPLAYER_ADJUSTREFRESHRATE="adjust";};
struct Picture {int iWidth=3840,iHeight=2160;std::string stereoMode;};
struct Gfx {
 bool fullscreen=true,deferred=false,interleave=false;int resolution=60,intent=-9,calls=0;
 std::function<void()> onSet;
 bool IsFullScreenVideo(){return fullscreen;}bool IsFullScreenRoot(){return true;}
 void SetVideoResolution(int res,bool){
  if(interleave)DVBRIDGE::modeChangeResolution.store(90);
  intent=DVBRIDGE::guiModeChangeResolution.value_or(DVBRIDGE::modeChangeResolution.load());
  if(!deferred)resolution=res;++calls;
  if(onSet)onSet();
 }
 int GetVideoResolution(){return resolution;}
};
namespace KODI::WINDOWING::GBM {struct CWinSystemGbmGLESContext {
 Gfx gfx;Gfx& GetGfxContext(){return gfx;}
 bool m_dvModeSwitchDeferred=false,m_dvRollbackFailed=false;
 int completions=0;
 bool ConsumeDVModeSwitchDeferral() DEFERRED_BODY
 bool CompleteDVModeSwitch(const Picture&){++completions;return true;}
};}
struct Settings {int adjust=2;Settings* GetSettings(){return this;}int GetInt(const char*){return adjust;}};
struct CServiceBroker {
 static auto* GetWinSystem(){static KODI::WINDOWING::GBM::CWinSystemGbmGLESContext window;return &window;}
 static Settings* GetSettingsComponent(){static Settings settings;return &settings;}
};
struct CResolutionUtils {static int ChooseBestResolution(float fps,int,int,bool){return fps>=59 ? 60 : 24;}};
struct Renderer {int updates=0;void Update(){++updates;}};
struct Port {int changes=0;void VideoParamsChange(){++changes;}};
struct Manager {
 enum class ResolutionUpdate { IDLE, REQUESTED, RUNNING, DEFERRED };
 std::atomic<ResolutionUpdate> m_resolutionUpdate{ResolutionUpdate::REQUESTED};
 bool m_nativeDVRate=true,m_p20MonoRate=false;float m_fps=24;Picture m_picture;
 bool pending() const {return m_resolutionUpdate!=ResolutionUpdate::IDLE;}
 void RequestResolutionUpdate() REQUEST_BODY
 std::optional<XbmcThreads::EndTime<>> m_dvModeSwitchDeadline;
 Renderer renderer,*m_pRenderer=&renderer;Port port,*m_playerPort=&port;
 int ChoosePlaybackResolution(double fps,int width,int height,bool stereo,bool,bool,const Picture*,bool)const{return CResolutionUtils::ChooseBestResolution(fps,width,height,stereo);}
 void UpdateLatencyTweak(){}
 void update() METHOD
};
int main(){
 auto& window=*CServiceBroker::GetWinSystem();
 auto& gfx=window.gfx;
 // The initial request can be a no-op; the render manager owns the later switch.
 Manager native;native.update();assert(gfx.intent==24 && gfx.resolution==24);
 assert(DVBRIDGE::modeChangeResolution.load()==-1 && !native.pending());
 DVBRIDGE::modeChangeResolution.store(90);Manager pending;pending.update();
 assert(gfx.intent==24 && DVBRIDGE::modeChangeResolution.load()==90);
 Manager ordinary;ordinary.m_nativeDVRate=false;ordinary.update();
 assert(gfx.intent==-1 && DVBRIDGE::modeChangeResolution.load()==90);
 gfx.deferred=true;gfx.resolution=60;
 gfx.onSet=[&] {window.m_dvModeSwitchDeferred=true;};
 Manager deferred;deferred.update();
 assert(gfx.intent==24 && DVBRIDGE::modeChangeResolution.load()==90 && deferred.pending());
 gfx.resolution=24;
 Manager successor;successor.m_nativeDVRate=false;successor.m_fps=60;
 const int completions=window.completions;
 successor.update();
 assert(successor.pending() && successor.port.changes==0 && gfx.resolution==24);
 // The next tick retries after the old output has retired.
 gfx.deferred=false;gfx.onSet={};
 successor.update();
 assert(!successor.pending() && successor.port.changes==1 && gfx.resolution==60);
 assert(window.completions==completions && gfx.intent==-1);

 gfx.deferred=true;gfx.resolution=24;
 gfx.onSet=[&] {window.m_dvModeSwitchDeferred=true;};
 Manager page;page.m_nativeDVRate=false;page.m_fps=60;
 page.update();
 XbmcThreads::now=1999ms;page.update();
 assert(page.pending() && page.port.changes==0);
 XbmcThreads::now=2000ms;page.update();
 assert(!page.pending() && page.port.changes==1 && gfx.resolution==24);
 assert(CLog::warnings==1);

 Manager replacement;replacement.m_nativeDVRate=false;replacement.m_fps=60;
 replacement.update();
 XbmcThreads::now=3999ms;
 replacement.RequestResolutionUpdate();
 replacement.update();
 XbmcThreads::now=4000ms;replacement.update();
 assert(replacement.pending());
 window.m_dvRollbackFailed=true;
 replacement.update();
 assert(!replacement.pending() && CLog::warnings==1);
 // An older deferral must not turn an unrelated refusal into a retry.
 window.m_dvRollbackFailed=false;window.m_dvModeSwitchDeferred=true;gfx.onSet={};
 Manager unrelated;unrelated.m_nativeDVRate=false;unrelated.m_fps=60;
 unrelated.update();
 assert(!unrelated.pending() && gfx.resolution==24);
 // Deliver a new mode request during the previous SetVideoResolution.
 gfx.deferred=false;
 Manager interleaved;interleaved.m_nativeDVRate=false;
 gfx.onSet=[&] {interleaved.m_fps=60;interleaved.RequestResolutionUpdate();};
 interleaved.update();
 assert(interleaved.pending() && interleaved.port.changes==0);
 gfx.onSet={};interleaved.update();
 assert(!interleaved.pending() && gfx.resolution==60 && interleaved.port.changes==1);
 // A stop during a deferred attempt wins over its retry.
 gfx.deferred=true;
 Manager cancelled;cancelled.m_nativeDVRate=false;
 gfx.onSet=[&] {
   cancelled.m_resolutionUpdate=Manager::ResolutionUpdate::IDLE;
   window.m_dvModeSwitchDeferred=true;
 };
 cancelled.update();
 assert(!cancelled.pending() && cancelled.port.changes==0);
 gfx.deferred=false;gfx.onSet={};
 DVBRIDGE::modeChangeResolution.store(-1);gfx.interleave=true;Manager overlap;overlap.update();
 assert(gfx.intent==24 && DVBRIDGE::modeChangeResolution.load()==90);
 assert(!DVBRIDGE::guiModeChangeResolution.has_value());gfx.interleave=false;
 int calls=gfx.calls;Manager inactive;gfx.fullscreen=false;inactive.update();assert(gfx.calls==calls);
 gfx.fullscreen=true;CServiceBroker::GetSettingsComponent()->adjust=0;
 Manager disabled;disabled.update();assert(gfx.calls==calls);
}
'''.replace('METHOD',method).replace('DEFERRED_BODY',deferred).replace('REQUEST_BODY',requested)
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);(root/'test.cpp').write_text(program)
            build=subprocess.run(['c++','-std=c++20',str(root/'test.cpp'),'-o',str(root/'test')],
                                 capture_output=True,text=True)
            self.assertEqual(build.returncode,0,build.stderr)
            result=subprocess.run([str(root/'test')],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_display_reset_delay_starts_after_commit_not_before(self):
        source=(TREE/'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text()
        announce=body(source,'void CWinSystemGbmGLESContext::AnnounceCB1Mode(bool transport)')
        complete=body(source,'void CWinSystemGbmGLESContext::CompleteCB1Mode(bool accepted, bool transport)')
        present=body(source,'void CWinSystemGbmGLESContext::PresentRender(bool rendered, bool videoLayer)')
        program=r'''
#define HAVE_DVBRIDGE
#include "ModeChangeHold.h"
#include <algorithm>
#include <cassert>
#include <chrono>
#include <mutex>
#include <vector>
using namespace KODI::WINDOWING::GBM;
int now=0;
void glFinish(){}
constexpr int LOGDEBUG=0;
struct CLog {template<class... T>static void Log(T...) {}};
struct Settings {Settings* GetSettings(){return this;}int GetInt(const char*){return 3;}};
struct CServiceBroker {static Settings* GetSettingsComponent(){static Settings s;return &s;}};
struct Timer {int deadline=0,sets=0;void Set(std::chrono::milliseconds d){deadline=now+d.count();++sets;}
 bool IsTimePast(){return now>=deadline;}};
using namespace std::chrono_literals;
namespace DVBRIDGE {enum class OutputRoute {NativeDV,PlayerLed}; uint64_t DiagnosticNowMs(){return 0;}}
struct Resource {int resets=0;void OnResetDisplay(){++resets;}};
struct Window {
 CHeldModeAnnouncement m_modeAnnouncement;CModeChangeHold m_modeHold;
 bool m_bRenderCreated=true,m_dispReset=false,pending=false;
 bool m_dvStopPending=false, m_dvOrdinaryFrame=false;
 struct {bool Captured() const {return false;}} m_dvState;
 bool RefreshVideoSink(bool,bool,bool){return false;}
 void TraceHDMI(bool){}
 int lost=0;Timer m_dispResetTimer,m_lldvEdidRefresh;
 struct {DVBRIDGE::OutputRoute route=DVBRIDGE::OutputRoute::NativeDV;} m_dvSelection;
 std::mutex m_resourceSection;
 Resource audio;std::vector<Resource*> m_resources{&audio};
 void OnLostDevice(){if(!m_dispReset){m_dispReset=true;++lost;}}
 void PresentFrame(bool,bool){}
 void RefreshHDR10LinkDepth(){}
 void RefreshNativeDVCapability(){}
 bool PendingDVStartupEdid() const {return false;}
 struct {bool Polling(uint64_t) const {return false;}} m_tvLedEdidRecovery;
 bool GetDisplayInfo() const {return false;}
 bool RefreshDisplayInfoForVideo(){return false;}
 void RefreshDVOutputCapabilities(){}
 bool HasPendingDVOutputSurface(){return pending;}
 void announce(bool transport) ANNOUNCE
 void complete(bool accepted,bool transport) COMPLETE
 void present(bool rendered,bool videoLayer) PRESENT
};
int main(){
 Window w;w.m_modeAnnouncement.Held();w.announce(true);
 assert(w.lost==1 && w.m_dispResetTimer.sets==0);
 now=10000;w.present(false,false);assert(w.audio.resets==0);
 w.complete(true,true);assert(w.m_dispResetTimer.sets==1);
 now=10299;w.present(false,false);assert(w.audio.resets==0);
 now=10300;w.present(false,false);assert(w.audio.resets==1);
 w.announce(true);w.complete(true,true);assert(w.lost==1 && w.m_dispResetTimer.sets==1);
 w.m_modeAnnouncement.Held();w.announce(true);w.complete(false,true);
 now=20000;w.present(false,false);assert(w.audio.resets==1);
 w.announce(true);assert(w.lost==2);
 w.announce(false);w.complete(true,false);assert(w.m_dispResetTimer.sets==2);
 w.pending=true;now=21000;w.present(false,false);assert(w.audio.resets==1);
 w.pending=false;w.present(false,false);assert(w.audio.resets==2);
 w.m_modeAnnouncement.Held();w.announce(false);w.complete(false,false);
 now=30000;w.present(false,false);assert(w.audio.resets==2);
 w.announce(false);w.complete(true,false);assert(w.m_dispResetTimer.sets==3);
 now=30299;w.present(false,false);assert(w.audio.resets==2);
 now=30300;w.present(false,false);assert(w.audio.resets==3);
}
'''.replace('ANNOUNCE',announce).replace('COMPLETE',complete).replace('PRESENT',present)
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);(root/'test.cpp').write_text(program)
            build=subprocess.run(['c++','-std=c++20','-I'+str(TREE/'xbmc/windowing/gbm'),
                str(root/'test.cpp'),'-o',str(root/'test')],capture_output=True,text=True)
            self.assertEqual(build.returncode,0,build.stderr)
            result=subprocess.run([str(root/'test')],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_native_display_reset_compiles_without_dvbridge(self):
        present=body((TREE/'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text(),
                     'void CWinSystemGbmGLESContext::PresentRender(bool rendered, bool videoLayer)')
        program=r'''
#include <cassert>
#include <mutex>
#include <vector>
constexpr int LOGDEBUG=0;
struct CLog {template<class... T>static void Log(T...) {}};
struct Resource {int resets=0;void OnResetDisplay(){++resets;}};
struct Window {
 bool m_bRenderCreated=true,m_dispReset=true;
 struct {bool IsTimePast(){return true;}} m_dispResetTimer;
 std::mutex m_resourceSection;Resource audio;std::vector<Resource*> m_resources{&audio};
 void PresentFrame(bool,bool){}
 void present(bool rendered,bool videoLayer) PRESENT
};
int main(){Window w;w.present(false,false);assert(w.audio.resets==1 && !w.m_dispReset);}
'''.replace('PRESENT',present)
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);(root/'test.cpp').write_text(program)
            build=subprocess.run(['c++','-std=c++20',str(root/'test.cpp'),'-o',str(root/'test')],capture_output=True,text=True)
            self.assertEqual(build.returncode,0,build.stderr)
            result=subprocess.run([str(root/'test')],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_held_start_does_not_queue_an_unpresented_egl_buffer(self):
        method=body((TREE/'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text(),
                    'bool CWinSystemGbmGLESContext::SetFullScreen(')
        player=(TREE/'xbmc/cores/VideoPlayer/VideoPlayer.cpp').read_text()
        start=player.index('        using HDRSignal = DVBRIDGE::NativeHDRSignal;',
                           player.index('const bool nativeDV = !hint.preferHybridHDR10Plus'))
        end=player.index('#endif', start)
        preferences=(TREE/'xbmc/cores/VideoPlayer/DVDCodecs/Video/DVOutputSettings.h').read_text()
        hdr10_mode=body(preferences, 'HDR10SourceMode HDR10Mode(')
        program=r'''
#define HAVE_DVBRIDGE
#include "ModeChangeHold.h"
#include "rendering/RenderSystemTypes.h"
#include <atomic>
#include <cassert>
#include <memory>
#include <optional>
#include <stdexcept>
#include <string>
using namespace KODI::WINDOWING::GBM;
struct RESOLUTION_INFO {int iWidth=3840,iHeight=2160,dwFlags=0; std::string strId="mode"; double rate=23.976;};
using RESOLUTION=int;
constexpr int D3DPRESENTFLAG_MODE3DSBS=1,D3DPRESENTFLAG_MODE3DTB=2,LOGERROR=0,LOGDEBUG=1,LOGINFO=2;
struct CLog {template<class... T> static void Log(T...) {}};
struct CEGLUtils {template<class... T> static void Log(T...) {}};
namespace DVBRIDGE {
 enum class NativeHDRSignal {None,HDR10,HLG,Unknown};
 std::atomic<int> modeChangeResolution{0};
 std::atomic<NativeHDRSignal> modeChangeNativeHDR{NativeHDRSignal::None};
 inline thread_local std::optional<int> guiModeChangeResolution;
 int DiagnosticNowMs(){return 0;}
 enum class HDR10SourceMode {Native, HDR10PlusPassthrough, HDR10PlusDV, SDR};
 struct Preferences {
   HDR10SourceMode hdr10Source=HDR10SourceMode::Native,hdr10PlusSource=HDR10SourceMode::Native;
   HDR10SourceMode hlgSource=HDR10SourceMode::Native;
   HDR10SourceMode HDR10Mode(bool hdr10Plus) const HDR10_MODE
   HDR10SourceMode HLGMode() const { return hlgSource; }
 } current;
 Preferences FrameOutputSettings(bool=false,bool hlg=false) {
   auto copy=current;
   if (hlg) copy.hdr10Source=copy.HLGMode();
   return copy;
 }
}
struct CDisplaySettings {
 static CDisplaySettings& GetInstance(){static CDisplaySettings value;return value;}
 RESOLUTION_INFO GetResolutionInfo(RESOLUTION) const{return {};}
};
enum class StreamHdrType {HDR_TYPE_NONE,HDR_TYPE_HDR10,HDR_TYPE_HLG};
constexpr int AVCOL_TRC_UNSPECIFIED=0, AVCOL_TRC_BT709=1;
constexpr int AV_CODEC_ID_HEVC=1,AV_CODEC_ID_AV1=2,AV_CODEC_ID_VP9=3;
struct Hint {
 StreamHdrType hdrType=StreamHdrType::HDR_TYPE_HDR10;
 int colorTransferCharacteristic=AVCOL_TRC_UNSPECIFIED,codec=AV_CODEC_ID_HEVC;
 struct {int dv_profile=0;} dovi;
 bool interlaced=false;
 std::string stereo_mode;
};
struct Base {virtual ~Base()=default;};
struct CDRMAtomic:Base {bool IsSelectedModeCommitted()const{return true;}};
struct CWinSystemGbm {
 int commits=0;
 double rate=120;
 bool SetFullScreen(bool,RESOLUTION_INFO& res,bool){++commits;rate=res.rate;return true;}
};
struct CRenderSystemGLES {static void ResetRenderSystem(int,int){}};
struct EGL {int swaps=0;bool TrySwapBuffers(){++swaps;return true;}};
struct Gfx {void SetStereoMode(RenderStereoMode){}};
struct Settings {Settings* GetSettings(){return this;}bool GetBool(int){return enabled;}bool enabled=true;};
struct CServiceBroker {static Settings* GetSettingsComponent(){static Settings s;return &s;}};
constexpr int SETTING_WINSYSTEM_IS_HDR_DISPLAY=0;
struct Capabilities {
 bool hlg=false;
 bool SupportsHDR10() const{return true;}
 bool SupportsHLG() const{return hlg;}
};
struct Window:CWinSystemGbm,CRenderSystemGLES {
 CModeChangeHold m_modeHold;CHeldModeAnnouncement m_modeAnnouncement;
 std::shared_ptr<int> m_dvBridge,m_videoSourceSideData,m_nativeKodiPQ;
 std::shared_ptr<Base> m_DRM=std::make_shared<CDRMAtomic>();
 EGL m_eglContext;int m_nWidth=3840,m_nHeight=2160;bool held=true;
 Capabilities hdr;
 Capabilities GetDisplayHDRCapabilities() const{return hdr;}
 bool IsHDRDisplay(){return true;}
 bool HoldCB1Mode(RESOLUTION_INFO&){return held;}
 bool EndDVBridge(){return true;} bool RetireDVContext(){return true;}
 bool LeaveGuiOutputForModeset(){return true;}
 bool PrepareNvidiaModeRestore(const RESOLUTION_INFO&) {return true;}
 bool SupportsDVOutputMode(){return nativeDVAvailable;}
 bool CreateNewWindow(const char*,bool,RESOLUTION_INFO&){return true;}
 Gfx& GetGfxContext(){static Gfx gfx;return gfx;}
 bool nativeDVAvailable=true,acceptsDV=true;
 void RefreshDVOutputCapabilities(){nativeDVAvailable=acceptsDV && rate==23.976;}
 void open(Hint hint, RESOLUTION res) {
   const bool nativeDV=false;
   OPENING_SIGNAL
 }
 bool set(bool fullScreen,RESOLUTION_INFO& res,bool blankOtherDisplays) METHOD
};
int main(){
 Window window;RESOLUTION_INFO res;
 assert(window.set(true,res,false));
 assert(window.m_modeHold.Holding()==CModeChangeHold::Kind::START);
 assert(window.m_eglContext.swaps==0 && window.commits==0);
 window.held=false;assert(window.set(true,res,false));
 assert(window.m_eglContext.swaps==1 && window.commits==1);

 DVBRIDGE::modeChangeNativeHDR.store(DVBRIDGE::NativeHDRSignal::HLG);
 Window hlg;
 assert(hlg.set(true,res,false));
 assert(hlg.m_eglContext.swaps==1 && hlg.commits==1);
 hlg.hdr.hlg=true;
 hlg.m_videoSourceSideData=std::make_shared<int>(1);
 assert(hlg.set(true,res,false));
 assert(hlg.m_eglContext.swaps==1 && hlg.commits==1 && !hlg.m_videoSourceSideData);
 DVBRIDGE::modeChangeNativeHDR.store(DVBRIDGE::NativeHDRSignal::Unknown);
 Window unknown;
 assert(unknown.set(true,res,false));
 assert(unknown.m_modeHold.AwaitsOrdinaryPicture() && unknown.commits==0);
 using Mode=DVBRIDGE::HDR10SourceMode;
 for (bool supported : {true,false}) {
   Window conversion;
   conversion.nativeDVAvailable=false;
   conversion.acceptsDV=supported;
   DVBRIDGE::current.hdr10PlusSource=Mode::HDR10PlusDV;
   conversion.open({},38);
   assert(conversion.rate==120 && !conversion.nativeDVAvailable);
   assert(conversion.set(true,res,false));
   assert(conversion.commits==1 && conversion.rate==23.976);
   assert(conversion.nativeDVAvailable==supported);
   assert(conversion.m_modeHold.Holding()==CModeChangeHold::Kind::NONE);
   assert(DVBRIDGE::current.hdr10Source==Mode::Native);

   Hint sdr;
   sdr.hdrType=StreamHdrType::HDR_TYPE_NONE;
   sdr.colorTransferCharacteristic=AVCOL_TRC_BT709;
   conversion.open(sdr,38);
   assert(conversion.set(true,res,false));
   assert(conversion.commits==2 && conversion.m_modeHold.Holding()==CModeChangeHold::Kind::NONE);

   // A conservative commit also keeps plain HDR10 playable with mixed settings.
   conversion.open({},38);
   assert(conversion.set(true,res,false) && conversion.commits==3);
 }
 for (Mode plus : {Mode::Native,Mode::HDR10PlusPassthrough}) {
   Window ordinary;
   DVBRIDGE::current.hdr10PlusSource=plus;
   ordinary.open({},38);
   assert(ordinary.set(true,res,false));
   assert(ordinary.commits==0 && ordinary.m_modeHold.AwaitsOrdinaryPicture());
 }
 Window nativeHlg;
 nativeHlg.hdr.hlg=true;
 DVBRIDGE::current.hdr10PlusSource=Mode::HDR10PlusDV;
 Hint hlgHint;
 hlgHint.hdrType=StreamHdrType::HDR_TYPE_HLG;
 nativeHlg.open(hlgHint,38);
 assert(nativeHlg.set(true,res,false) && nativeHlg.commits==0);
 CServiceBroker::GetSettingsComponent()->enabled=false;
 assert(hlg.set(true,res,false));
 assert(hlg.m_eglContext.swaps==2 && hlg.commits==2);
}
'''.replace('METHOD',method).replace('HDR10_MODE',hdr10_mode).replace('OPENING_SIGNAL',player[start:end])
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary); (root/'test.cpp').write_text(program)
            build=subprocess.run(['c++','-std=c++20','-I'+str(TREE/'xbmc'),
                '-I'+str(TREE/'xbmc/windowing/gbm'),str(root/'test.cpp'),'-o',str(root/'test')],capture_output=True,text=True)
            self.assertEqual(build.returncode,0,build.stderr)
            result=subprocess.run([str(root/'test')],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_native_2d_mode_is_admitted_and_stereo_is_excluded(self):
        method=body((TREE/'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text(),
                    'bool CWinSystemGbmGLESContext::CB1ModeCanJoin(')
        program=r'''
#include "rendering/RenderSystemTypes.h"
#include <cassert>
#include <cmath>
#include <memory>
#include <optional>
struct RESOLUTION_INFO {int iWidth=3840,iHeight=2160,dwFlags=0; float fRefreshRate=60;};
constexpr int D3DPRESENTFLAG_MODE3DSBS=1,D3DPRESENTFLAG_MODE3DTB=2;
struct Base {virtual ~Base()=default;};
struct Crtc {std::optional<int> GetPropertyValue(const char*) const {return 1;}};
struct CDRMAtomic:Base {
 Crtc crtc; const Crtc* GetCrtc() const {return &crtc;}
 bool HasPendingCB1Page() const {return false;}
 bool IsSelectedModeCommitted() const {return true;}
 RESOLUTION_INFO GetCurrentMode() const {return {};}
};
struct Gfx {RenderStereoMode mode=RenderStereoMode::OFF; RenderStereoMode GetStereoMode() const {return mode;}};
struct Window {
 std::shared_ptr<Base> m_DRM=std::make_shared<CDRMAtomic>();
 int m_nWidth=3840,m_nHeight=2160; Gfx gfx;
 const Gfx& GetGfxContext() const {return gfx;}
 bool joins(const RESOLUTION_INFO& res) const METHOD
};
int main() {
 Window window; RESOLUTION_INFO target; target.fRefreshRate=24;
 assert(window.joins(target));
 window.gfx.mode=RenderStereoMode::MONO; assert(!window.joins(target));
 window.gfx.mode=RenderStereoMode::SPLIT_HORIZONTAL; assert(!window.joins(target));
 window.gfx.mode=RenderStereoMode::OFF;
 target.dwFlags=D3DPRESENTFLAG_MODE3DSBS; assert(!window.joins(target));
 target.dwFlags=0; target.fRefreshRate=60; assert(!window.joins(target));
}
'''.replace('METHOD',method)
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary); (root/'test.cpp').write_text(program)
            build=subprocess.run(['c++','-std=c++20','-I'+str(TREE/'xbmc'),str(root/'test.cpp'),'-o',str(root/'test')],capture_output=True,text=True)
            self.assertEqual(build.returncode,0,build.stderr)
            result=subprocess.run([str(root/'test')],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_selected_mode_can_prepare_before_its_first_atomic_commit(self):
        source=(TREE/'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text()
        method=body(source,'bool CWinSystemGbmGLESContext::BeginDVBridge()')
        gate='auto drm ='+method.split('auto drm =',1)[1].split('CDVWindowRetirement::PollOnce();',1)[0]
        program=r'''
#include "ModeChangeHold.h"
#include <cassert>
#include <memory>
using namespace KODI::WINDOWING::GBM;
struct CDRMAtomic { bool committed=false; bool IsSelectedModeCommitted() const {return committed;} };
struct Window {
 std::shared_ptr<CDRMAtomic> m_DRM=std::make_shared<CDRMAtomic>();
 CModeChangeHold m_modeHold;
 bool begin() { auto failure=[](const char*){return false;}; GATE return true; }
};
int main() {
 Window window; assert(!window.begin());
 window.m_modeHold.Start(0); assert(window.begin());
 window.m_modeHold.Cancel(); assert(!window.begin());
 window.m_DRM->committed=true; assert(window.begin());
 window.m_DRM.reset(); assert(!window.begin());
}
'''.replace('GATE',gate)
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary); (root/'test.cpp').write_text(program)
            build=subprocess.run(['c++','-std=c++20','-I'+str(TREE/'xbmc/windowing/gbm'),str(root/'test.cpp'),'-o',str(root/'test')],capture_output=True,text=True)
            self.assertEqual(build.returncode,0,build.stderr)
            result=subprocess.run([str(root/'test')],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_plain_completed_present_stall_thresholds(self):
        self.assertTrue((TREE/'xbmc/windowing/gbm/DVPresentStall.h').is_file(),
                        'completed presentation stall policy is missing')
        program=r'''
#include "DVPresentStall.h"
#include <cassert>
using namespace KODI::WINDOWING::GBM;
int main() {
 CDVPresentStall stall;
 using V=CDVPresentStall::Verdict;
 assert(stall.Presented(false,10000)==V::NONE);
 assert(stall.Presented(true,1999)==V::NONE);
 assert(stall.Presented(true,2000)==V::STALLED);
 assert(stall.Presented(true,40)==V::NONE && stall.Stalls()==0);
 assert(stall.Presented(true,3000)==V::STALLED);
 assert(stall.Presented(true,3000)==V::GIVE_UP);
 assert(stall.Presented(true,5000)==V::GIVE_UP);
 stall.Reset(); assert(stall.Stalls()==0);
}
'''
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary); (root/'test.cpp').write_text(program)
            build=subprocess.run(['c++','-std=c++20','-I'+str(TREE/'xbmc/windowing/gbm'),str(root/'test.cpp'),'-o',str(root/'test')],capture_output=True,text=True)
            self.assertEqual(build.returncode,0,build.stderr)
            result=subprocess.run([str(root/'test')],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_deadline_cancellation_and_balanced_notifications(self):
        self.assertTrue((TREE/'xbmc/windowing/gbm/ModeChangeHold.h').is_file(),
                        'coherent mode-change policy is missing')
        program=r'''
#include "ModeChangeHold.h"
#include <cassert>
using namespace KODI::WINDOWING::GBM;
int main() {
 CModeChangeHold hold;
 CModeChangeHold::Change change{true,true,true,false,false,false,true};
 assert(CModeChangeHold::StartHolds(CModeChangeHold::Video::NATIVE_DV,change));
 assert(!CModeChangeHold::StartHolds(CModeChangeHold::Video::ORDINARY,change));
 change.sameWindow=false;
 assert(!CModeChangeHold::StartHolds(CModeChangeHold::Video::HDR,change));
 hold.Start(100); assert(!hold.Commits(3099)); assert(hold.Commits(3100));
 assert(hold.Take().second==CModeChangeHold::End::DEADLINE);
 hold.Start(100); assert(hold.Configured() && hold.Commits(101));
 assert(hold.Take().second==CModeChangeHold::End::CONFIGURED);
 hold.Stop(200); assert(!hold.Commits(2199)); assert(hold.ModeChange());
 assert(hold.Take().second==CModeChangeHold::End::MODE);
 hold.Start(0); assert(hold.Cancel()); assert(hold.Commits(1));
 CHeldModeAnnouncement announcement;
 announcement.Held(); assert(announcement.Before(true));
 announcement.After(false,true); assert(!announcement.Before(true));
 assert(announcement.Before(false)); announcement.After(true,false);
 assert(!announcement.Before(false));
 announcement.Held(); announcement.Dropped(); assert(!announcement.Before(true));
 announcement.Held(); assert(announcement.Before(true)); announcement.After(true,true);
 assert(!announcement.Before(true));
}
'''
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary); (root/'test.cpp').write_text(program)
            build=subprocess.run(['c++','-std=c++20','-I'+str(TREE/'xbmc/windowing/gbm'),str(root/'test.cpp'),'-o',str(root/'test')],capture_output=True,text=True)
            self.assertEqual(build.returncode,0,build.stderr)
            result=subprocess.run([str(root/'test')],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)


if __name__=='__main__': unittest.main()
