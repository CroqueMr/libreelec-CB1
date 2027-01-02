"""CB1 asynchronous presentation keeps the shown picture on the audio clock.

The shipped PrepareNextRender and UpdateDisplayLatency run against a simulated
display: each refresh selects a picture, the picture reaches the screen a fixed
number of refreshes later and its KMS completion is reported back. The test
compares the picture on screen with the audio clock at each refresh.
"""
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from test_native_video_source import TREE, body


def shipped(relative):
    return (TREE / relative).read_text()


HARNESS = r'''
#define HAVE_DVBRIDGE 1
#include "windowing/gbm/VideoFlipTiming.h"
#define CB1_HAS_HDR10_AI 1
#define HAS_GLES 1
#include <cassert>
#include "cores/VideoPlayer/DVDCodecs/Video/DVOutputTransport.h"
#define CWinSystemGbmDVContext CWinSystemGbmGLESContext  // Kodi's GL/GLES context alias
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <deque>
#include <optional>
#include <random>
#include <utility>
#include <vector>
#include <atomic>
constexpr double DVD_NOPTS_VALUE=-1e20, DVD_TIME_BASE=1e6;
constexpr double DVD_MSEC_TO_TIME(double x){return x*DVD_TIME_BASE/1000;}
constexpr int PRESENT_READY=0,PRESENT_IDLE=1,PRESENT_FLIP=2,PRESENT_FRAME=3;
constexpr int PRESENT_METHOD_SINGLE=0,FS_NONE=0,LOGERROR=0,LOGDEBUG=0,LOGAVTIMING=0;
enum ERENDERFEATURE { RENDERFEATURE_FRAME_BLENDING = 1 };
struct CLog {template<class...T> static void Log(T...){} template<class...T> static void LogFC(T...){} };
uint64_t g_nowNs=1;
PRESENTATION
namespace DVBRIDGE {
inline uint64_t MonotonicNowNs(){return g_nowNs;}
HDR10_SOURCE_MODE
struct Preferences {HDR10SourceMode hdr10Source=HDR10SourceMode::Native;};
inline Preferences FrameOutputSettings(bool=false,bool=false){return {};}
}
struct Clock {
 double now=0,adjust=0; bool paused=false;
 double GetClock(){return now;}
 double GetClockSpeed(){return 1;}
 bool IsPaused() const {return paused;}
 void SetVsyncAdjust(double value){adjust=value;}
};
struct Gfx {double refresh=24,latencyMs=125;
 double GetFPS(){return refresh;} float GetDisplayLatency(){return float(latencyMs);}};
struct Window {virtual ~Window()=default;Gfx gfx;Gfx& GetGfxContext(){return gfx;}
 float frameLatencyAdjMs=0; float GetFrameLatencyAdjustment(){return frameLatencyAdjMs;}};
namespace KODI::WINDOWING::GBM {
struct CWinSystemGbmGLESContext:Window {
 std::optional<double> age;std::optional<std::pair<double,uint64_t>> presented;
 bool async=true,adaptive=false,pending=false;
 bool segment=false;
 CB1::GeneratedDVCadence m_generatedCadence;
 bool m_generatedOwner=false,m_generatedPhysical=false,queued=false;
 bool GeneratedFirstDraw(){return m_generatedOwner && !m_generatedPhysical;}
 bool GeneratedPageQueued(){return queued;}
 bool GeneratedSegmentClock(){return segment;}
 bool CB1AsyncPlayback(){return async;}
 bool HasPendingCB1VideoPresentation() const {return pending;}
 bool hdr10Gui=false;
 bool HasHDR10ConversionGUI() const {return hdr10Gui;}
 bool CB1AdaptiveScanout(){return adaptive;}
 std::optional<double> CB1PresentationAge(){return age;}
 std::optional<std::pair<double,uint64_t>> CB1PresentedPicture(){return presented;}
};
}
inline KODI::WINDOWING::GBM::CWinSystemGbmGLESContext window;
struct CServiceBroker {static Window* GetWinSystem(){return &window;}};
struct Renderer {bool bypass=false,blending=false; bool HDR10AILookahead(){return window.segment;} bool VideoBypassesFramebuffer(){return bypass;} bool Supports(ERENDERFEATURE f) const {return f==RENDERFEATURE_FRAME_BLENDING && blending;}};
struct Port {void UpdateRenderBuffers(size_t,size_t,size_t){} void UpdateVideoRender(bool){}};
struct Event {void notifyAll(){}};
struct CRenderManager {
 bool m_discMenuOnly=false;
 void SetDiscMenuOnly(bool enabled){m_discMenuOnly=enabled;}
 enum class StreamHdrType {HDR_TYPE_HDR10,HDR_TYPE_HDR10PLUS,HDR_TYPE_HLG};
 struct ConfigPicture {StreamHdrType hdrType=StreamHdrType::HDR_TYPE_HDR10;} m_picture;
 Renderer renderer;Renderer* m_pRenderer=&renderer;
 Port port;Port* m_playerPort=&port;
 Clock m_dvdClock;
 struct Sync {bool m_enabled=false,m_cb1Phase=false,m_hasOffset=false;double m_error=0,m_syncOffset=0;int m_errCount=0;
  DVBRIDGE::PresentationLatency m_cb1Latency;bool m_cb1LatencyActive=false;} m_clockSync;
 struct Picture {double pts=0,duration=0;int presentmethod=0,presentfield=0;} m_Queue[8];
 std::deque<int> m_queued,m_discard,m_free;
 bool m_aiQueueReady=true,m_showVideo=true,m_aiFullscreenRequested=false,m_aiGuiReady=true;
 bool m_aiSwitchPriming=false;
 bool m_cb1PresentPending=false;
 double m_aiStartPts=DVD_NOPTS_VALUE,m_displayLatency=0,m_frameLatencyAdjustment=0,m_presentpts=0,m_latencyTweak=0;
 float m_fps=24;
 std::atomic_int m_videoDelay{0};
 int m_presentsource=0,m_presentsourcePast=-1,m_presentstep=PRESENT_READY,m_lateframes=0;
 bool m_presentedOverlaysValid=false;
 std::atomic<int> m_QueueSkip{0};
 bool m_forceNext=false;Event m_presentevent;
 void UpdateDisplayLatency();
 void PrepareNextRender();
};
void CRenderManager::UpdateDisplayLatency()
LATENCY
void CRenderManager::PrepareNextRender()
FUNCTION

struct Scenario {
 double refresh,fps;       // display refresh and source frame rate
 double startupLagMs=0;    // audio clock already running when the first picture is queued
 double overload=0;        // probability that a picture reaches the screen one refresh late
 int depth=2;              // refreshes between selection and scanout
 double reportedLatencyMs=0; // 0: the configured CB1 one-ahead estimate
 double startupPhaseErrorMs=0; // refresh-phase anchor error during the first two seconds
};
struct Result {double meanMs,worstLateMs,worstEarlyMs;int skipped;};

// Error at each refresh: shown picture timestamp minus heard audio clock (negative: video late).
Result Run(const Scenario& s,int refreshes,int settle){
 window=KODI::WINDOWING::GBM::CWinSystemGbmGLESContext{};
 window.gfx.refresh=s.refresh;
 window.gfx.latencyMs=s.reportedLatencyMs?s.reportedLatencyMs:
     1000/s.refresh+1000/std::min(s.fps,s.refresh);
 CRenderManager r;r.m_fps=float(s.fps);
 const double ratio=s.refresh>s.fps?s.refresh/s.fps:s.fps/s.refresh;
 r.m_clockSync.m_enabled=std::abs(std::round(ratio)-ratio)<0.0005;
 const double period=1e6/s.refresh,frame=1e6/s.fps,selectDelay=300;
 r.m_Queue[0].pts=-frame;r.m_Queue[0].duration=frame;
 for(int i=1;i<8;++i)r.m_free.push_back(i);
 long next=0;std::mt19937 random(7);std::uniform_real_distribution<double> uniform(0,1);
 std::vector<std::pair<long,double>> scheduled; // refresh index, picture
 double shown=-frame;long lastSlot=-1;std::optional<std::pair<double,uint64_t>> completed;
 double sum=0,late=0,early=-1e9;int samples=0,skipped=0;double previous=-frame;
 for(long k=0;k<refreshes;++k){
  const double wall=k*period;
  // Scanout at refresh k: the latest picture whose commit completed by now.
  for(auto& [slot,pts]:scheduled)if(slot==k){shown=pts;completed=std::make_pair(pts,uint64_t((wall+1)*1000));}
  if(k>=settle){
   const double error=shown-(wall+s.startupLagMs*1000+r.m_dvdClock.adjust);
   sum+=error;++samples;late=std::min(late,error);early=std::max(early,error);
  }
  if(shown-previous>frame*1.5 && k>=settle)++skipped;
  previous=shown;
  while(!r.m_discard.empty()){r.m_free.push_back(r.m_discard.front());r.m_discard.pop_front();}
  while(r.m_queued.size()<3 && !r.m_free.empty()){
   const int slot=r.m_free.front();r.m_free.pop_front();
   r.m_Queue[slot].pts=next++*frame;r.m_Queue[slot].duration=frame;r.m_queued.push_back(slot);
  }
  g_nowNs=uint64_t((wall+selectDelay)*1000);
  r.m_dvdClock.now=wall+selectDelay+s.startupLagMs*1000;
  const double phaseError=k<2*s.refresh?s.startupPhaseErrorMs*1000:0;
  window.age=completed?std::optional<double>(selectDelay+phaseError):std::nullopt;
  window.presented=completed;
  r.m_presentstep=PRESENT_READY;
  r.PrepareNextRender();
  if(r.m_presentstep==PRESENT_FLIP){
   const long slot=std::max(k+s.depth+(uniform(random)<s.overload?1:0),lastSlot+1);
   lastSlot=slot;scheduled.emplace_back(slot,r.m_Queue[r.m_presentsource].pts);
  }
 }
 return {sum/samples/1000,late/1000,early/1000,skipped};
}
int main(){
 TESTS
}
'''


def program(tests):
    presentation = shipped('xbmc/utils/DVBridgePresentation.h')
    presentation = presentation.replace('inline uint64_t MonotonicNowNs()',
                                        'inline uint64_t SystemMonotonicNowNs()')
    cadence = shipped('xbmc/utils/GeneratedDVCadence.h')
    presentation += '\nnamespace DVBRIDGE { inline uint64_t MonotonicNowNs(); }\n'
    presentation += cadence.replace('#include "DVBridgePresentation.h"', '')
    manager = shipped('xbmc/cores/VideoPlayer/VideoRenderers/RenderManager.cpp')
    source_mode = re.search(r'enum class HDR10SourceMode[^;]+;',
        shipped('xbmc/cores/VideoPlayer/DVDCodecs/Video/DVOutputSettings.h')).group()
    return (HARNESS.replace('PRESENTATION', presentation)
            .replace('HDR10_SOURCE_MODE', source_mode)
            .replace('LATENCY', body(manager, 'void CRenderManager::UpdateDisplayLatency()'))
            .replace('FUNCTION', body(manager, 'void CRenderManager::PrepareNextRender()'))
            .replace('TESTS', tests))


def run(tests):
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        (root / 'test.cpp').write_text(program(tests))
        build = subprocess.run(['c++', '-std=c++20', '-O1', '-I'+str(TREE/'xbmc'), str(root / 'test.cpp'), '-o',
                                str(root / 'test')], capture_output=True, text=True)
        if build.returncode:
            raise AssertionError(build.stderr)
        return subprocess.run([str(root / 'test')], capture_output=True, text=True)


CHECK = r'''
 // Bounds: lateness in source pictures, earliness in display refreshes, 2 ms scheduling jitter.
 auto check=[](const char* name,Scenario s,double lateFrames,double earlyRefreshes,int maxSkips){
  const double frame=1000/s.fps,period=1000/s.refresh;
  const auto r=Run(s,s.refresh*60,s.refresh*3);
  std::printf("%s mean=%.1f late=%.1f early=%.1f skipped=%d\n",name,r.meanMs,r.worstLateMs,r.worstEarlyMs,r.skipped);
  if(r.worstLateMs<-(lateFrames*frame+2) || r.worstEarlyMs>earlyRefreshes*period+2 ||
     r.meanMs<-(frame/2+period/4) || r.skipped>maxSkips){std::printf("FAILED %s\n",name);std::exit(1);}
 };
'''


class CB1PresentationSyncTests(unittest.TestCase):
    def assertRuns(self, tests):
        result = run(CHECK + tests)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_native_sync_handoff_does_not_skip_a_future_picture(self):
        self.assertRuns(r"""
 // At 23.976 Hz the blocking playlist page just drained the one-ahead queue.
 // Test the main source: the first discard becomes a blend slot without
 // incrementing the skip counter.
 enum Case { Steady, Pending, Startup, Generated, OtherRate, Seek, Late, Hdr10Gui, ExpiredGui, Forced,
             NoSamples, Playlist, Uneven, Paused, CpuReserve, TwoPeriods, LongerLatency };
 for (Case c : {Steady, Pending, Startup, Generated, OtherRate, Seek, Late, Hdr10Gui, ExpiredGui, Forced,
                NoSamples, Playlist, Uneven, Paused, CpuReserve, TwoPeriods, LongerLatency}) {
   window={}; window.async=false; window.gfx.refresh=24000./1001;
   const double period=1e6/window.gfx.refresh;
   window.gfx.latencyMs=2*period/1000;
   CRenderManager r; r.m_fps=window.gfx.refresh;
   r.m_clockSync.m_enabled=true;
   r.m_clockSync.m_cb1Phase=true;
   r.m_clockSync.m_cb1LatencyActive=true;
   const auto latency=c==TwoPeriods ? 82734000 : c==LongerLatency ? 90000000 : 31000000;
   for (int i=1;i<=12;++i) {
     r.m_clockSync.m_cb1Latency.Selected(-i,i*100000000ULL);
     r.m_clockSync.m_cb1Latency.Completed(-i,i*100000000ULL+latency);
   }
   r.m_Queue[0].pts=30030000; r.m_Queue[1].pts=30071700;
   r.m_Queue[2].pts=30113411; r.m_Queue[3].pts=30155122;
   r.m_queued={1,2,3}; r.m_dvdClock.now=30051574;
   switch (c) {
     case Steady: case LongerLatency: break;
     case Pending: window.pending=true; break;
     case Startup: r.m_clockSync.m_cb1Phase=false; break;
     case Generated: r.m_clockSync.m_cb1LatencyActive=false; break;
     case OtherRate: r.m_fps=25; break;
     case Seek: r.m_Queue[0].pts-=period; break;
     case Late: r.m_dvdClock.now+=period; break;
     case Hdr10Gui:
       window.hdr10Gui=true;
       r.m_dvdClock.now+=period;
       break;
     case ExpiredGui:
       window.hdr10Gui=true;
       r.m_dvdClock.now=r.m_Queue[1].pts+period+1;
       break;
     case Forced: r.m_forceNext=true; break;
     case NoSamples: r.m_clockSync.m_cb1Latency.Reset(); break;
     case Playlist:
       r.m_dvdClock.now=859554358;
       r.m_Queue[0].pts=859525311; r.m_Queue[1].pts=859567011;
       r.m_Queue[2].pts=859608722; r.m_Queue[3].pts=859650433;
       break;
     case Uneven: r.m_Queue[2].pts-=5000; break;
     case Paused: r.m_dvdClock.paused=true; break;
     case CpuReserve: window.gfx.latencyMs=3*period/1000; break;
     case TwoPeriods: r.m_dvdClock.now=30010573; break;
   }
   r.PrepareNextRender();
   if (c==Paused) {
     assert(r.m_presentsource==0 && r.m_presentsourcePast==-1);
     r.renderer.blending=true;
     r.PrepareNextRender();
     assert(r.m_presentsource==1 && r.m_presentsourcePast==0);
     continue;
   }
   if (c==CpuReserve) { assert(r.m_presentsource==3); continue; }
   if (c==TwoPeriods) {
     assert(r.m_presentsource==1 && std::abs(r.m_presentpts-30071700+82734)<1);
     continue;
   }
   if (c==LongerLatency) assert(std::abs(r.m_presentpts-30113411+2*period)<1);
   if (c==Hdr10Gui) {
     assert(r.m_presentsource==1 && r.m_queued.front()==2);
     assert(std::abs(r.m_presentpts-30071700+period)<1);
     continue;
   }
   if (c!=Steady && c!=Playlist) { assert(r.m_presentsource==2); continue; }
   assert(r.m_presentsource==1 && r.m_presentpts>r.m_Queue[0].pts-31000);
   assert(r.m_presentsourcePast==-1 && r.m_queued.front()==2);
   assert(!r.m_clockSync.m_cb1LatencyActive && !r.m_clockSync.m_cb1Phase);
   window.async=true;
   if (c==Steady) {
     // Before the first fence, the next picture becomes due between 9 and 10 ms.
     window.pending=true; r.m_dvdClock.now+=9000;
     r.PrepareNextRender();
     assert(r.m_presentsource==1);
     r.m_dvdClock.now+=1000;
   } else {
     window.age=10000; r.m_dvdClock.now+=period;
   }
   r.PrepareNextRender();
   assert(r.m_presentsource==2 && r.m_presentsourcePast==-1);
 }
""")

    def test_native_24p60_with_one_and_two_refresh_render_costs(self):
        # Feed back the selected PTS and the previous flip's completion. The
        # next picture must be selected without knowing its completion time.
        result = run(r"""
 window.async=false;
 window.gfx.refresh=60;
 constexpr uint64_t period=16666667;
 constexpr double frame=1e6/24;
 for(int cost:{1,2}) {
   CRenderManager r;
   r.m_fps=24;
   r.m_Queue[0].pts=-frame;
   for(int i=1;i<8;i++)r.m_free.push_back(i);
   KODI::WINDOWING::GBM::CVideoFlipTiming timing;
   int next=0,pending=1,slot=0,previous=-1,last=-1,shortHold=0,longHold=0;
   for(int i=0;i<240;++i){
     while(!r.m_discard.empty()){r.m_free.push_back(r.m_discard.front());r.m_discard.pop_front();}
     while(r.m_queued.size()<3){
       int b=r.m_free.front();r.m_free.pop_front();
       r.m_Queue[b].pts=next++*frame;r.m_queued.push_back(b);
     }
     g_nowNs=1000000000+slot*period+100000;
     r.m_dvdClock.now=(slot-2)*double(period)/1000.+100.;
     auto delay=timing.EstimateMs(period,g_nowNs);
     window.gfx.latencyMs=delay<0?2*period/1e6:delay;
     r.m_presentstep=PRESENT_READY;
     r.PrepareNextRender();
     const double pts=r.m_Queue[r.m_presentsource].pts;
     bool fresh=r.m_presentstep==PRESENT_FLIP;
     slot+=pending;
     timing.Submitted(period,true,1000000000+slot*period,pts,1,1);
     pending=fresh?cost:1;
     if(!fresh)continue;
     int target=slot+pending;
     if(i>40) {
       int hold=target-last;
       if(hold==2)++shortHold;else if(hold==3)++longHold;else assert(false);
       assert(std::abs(r.m_dvdClock.now+r.m_displayLatency-(target-2)*period/1000.)<200);
     }
     int index=std::lround(pts/frame);
     assert(index==previous+1);
     previous=index;last=target;
   }
   assert(shortHold>30 && std::abs(shortHold-longHold)<=1 && r.m_QueueSkip==0);
 }
""")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_gui_redraw_does_not_queue_the_same_pending_dv_picture(self):
        # Exercise the shipped guard for both APIs. A new picture may reuse
        # a slot after a seek or a stream switch. Its PTS alone is not a key.
        binding = shipped('xbmc/cores/VideoPlayer/DVDCodecs/Video/DVMetadataBuffer.h')
        src = 'struct SourceBinding ' + body(binding, 'struct SourceBinding') + ';'
        guards = []
        for api in ('GL', 'GLES'):
            code = shipped(f'xbmc/windowing/gbm/WinSystemGbm{api}Context.cpp')
            render = body(code, f'bool CWinSystemGbm{api}Context::RenderDVBridge(')
            begin = render.index('if (m_cb1PageSource.Valid()')
            guards.append(render[begin:render.index('return true;', begin) + len('return true;')])
        self.assertEqual(*guards)
        self.assertRuns(src + r"""
 struct Player {
   int speed = 1;
   bool paused = false;
   int GetPlaySpeed() const { return speed; }
   bool IsPausedPlayback() const { return paused; }
 } player;
 auto* capturePlayer = &player;
 struct State { bool dv = true; bool Captured() const { return dv; } } m_dvState;
 struct Capture {
   std::vector<int> requests;
   const auto& TakeActive(int) const { return requests; }
 } service;
 auto* capture = &service;
 std::vector<int> compositeRequests;
 struct Layer { SourceBinding binding; } layer{{10, 394, 5}};
 bool async = true;
 auto CB1AsyncPlayback = [&]{ return async; };
 auto defer = [&](SourceBinding m_cb1PageSource) {
   GUARD
   return false;
 };
 const auto page = layer.binding;
 assert(defer(page));
 for (auto next : {SourceBinding{10,395,5}, SourceBinding{11,394,5}, SourceBinding{10,394,6}})
   assert(!defer(next));
 player.paused=true; assert(!defer(page)); player.paused=false;
 player.speed=2; assert(!defer(page)); player.speed=1;
 m_dvState.dv=false; assert(!defer(page)); m_dvState.dv=true;
 async=false; assert(!defer(page)); async=true;
 compositeRequests.push_back(1); assert(!defer(page)); compositeRequests.clear();
 service.requests.push_back(1); assert(!defer(page)); service.requests.clear();
 capture=nullptr; assert(defer(page));
 layer.binding={}; assert(!defer({}));
""".replace('GUARD', guards[0].replace('KODI::RENDERING::CAPTURE::CaptureContent::VIDEO', '1')))

    def test_24p_player_info_does_not_skip_then_repeat_within_one_scanout(self):
        # 7430U, Linux 7.4. The first draw can wake the CPU late in the same
        # refresh. The next frame is due at the next refresh, even in a 1 ms MKV.
        self.assertRuns(r"""
 constexpr double period=1e6*1001/24000;
 for(double age : {0., 7000., 23938., 33468., 38800.}){
   for(int late : {0, 1}){
     window={};window.gfx.refresh=24000./1001;window.gfx.latencyMs=82.49;
     window.age=age;
     CRenderManager r;r.m_fps=24000.f/1001;r.m_clockSync.m_enabled=true;
     r.m_Queue[0].pts=16390999;
     r.m_Queue[1].pts=16433000;
     r.m_Queue[2].pts=16475000;
     r.m_Queue[3].pts=16517000;
     r.m_queued={1,2,3};
     r.m_dvdClock.now=r.m_Queue[1].pts-82490+age+late*period;
     r.PrepareNextRender();
     assert(r.m_presentstep==PRESENT_FLIP && r.m_presentsource==1+late);
     if (!late){
       window.age=500;
       r.m_dvdClock.now+=period-age+500;
       r.m_presentstep=PRESENT_READY;
       r.PrepareNextRender();
       assert(r.m_presentstep==PRESENT_FLIP && r.m_presentsource==2);
     }
   }
 }
""")

    def test_generated_segment_keeps_kms_phase_across_recalibration(self):
        # 7430U: a 10–11 ms wakeup after KMS must not turn a 41.7 ms
        # scanout into a 31 ms lead when the eighth measurement arrives.
        self.assertRuns(r"""
 constexpr double period=1e6*1001/24000;
 auto pts=[&](int i){return 1e6+1000*std::round(i*period/1000);};
 for(double initial : {-19500., -period/2-250., -period/2+250.}){
   window={};window.segment=true;window.gfx.refresh=24000./1001;
   window.gfx.latencyMs=period/1000;
   CRenderManager r;r.m_fps=24000.f/1001;r.m_clockSync.m_enabled=true;
   for(int i=1;i<=8;i++){
     r.m_clockSync.m_cb1Latency.Selected(-i,i*100000000ULL);
     r.m_clockSync.m_cb1Latency.Completed(-i,i*100000000ULL+80000000);
   }
   r.m_clockSync.m_cb1LatencyActive=true;
   assert(r.m_clockSync.m_cb1Latency.EstimateUs()==80000);
   window.m_generatedCadence.Begin(1000000000ULL,std::llround(period*1000));
   for(int i=0;i<64;i++){
     uint64_t start=1000000000ULL+std::llround(i*period*1000);
     window.presented=std::make_pair(pts(i),start);
     r.m_presentsource=0;r.m_presentsourcePast=-1;
     for(int j=0;j<=3;j++)r.m_Queue[j].pts=pts(i+j);
     r.m_queued={1,2,3};
     for(double age : {10494., 22200., 34000.}){
       window.age=age;g_nowNs=start+uint64_t(age*1000);
       r.m_dvdClock.now=1e6+i*period+initial+age;
       r.m_presentstep=PRESENT_READY;
       r.PrepareNextRender();
       assert(r.m_presentsource==1 && r.m_QueueSkip==0);
       assert((r.m_presentstep==PRESENT_FLIP)==(age==10494.));
     }
     assert(std::abs(r.m_displayLatency-period)<1);
   }
   assert(!r.m_clockSync.m_cb1Latency.EstimateUs());
   window.segment=false;
   for(int i=64;i<=72;i++){
     uint64_t start=1000000000ULL+std::llround(i*period*1000);
     window.presented=std::make_pair(pts(i),start);
     window.age=10494;g_nowNs=start+10494000;
     r.m_presentsource=0;r.m_presentsourcePast=-1;
     for(int j=0;j<=3;j++)r.m_Queue[j].pts=pts(i+j);
     r.m_queued={1,2,3};r.m_presentstep=PRESENT_READY;
     r.m_dvdClock.now=1e6+i*period+10494;
     r.PrepareNextRender();
     assert(r.m_clockSync.m_cb1LatencyActive);
     assert(bool(r.m_clockSync.m_cb1Latency.EstimateUs())==(i==72));
   }
   assert(std::abs(*r.m_clockSync.m_cb1Latency.EstimateUs()-(period-10494))<1);
 }
""")

    def test_seek_audio_correction_interrupts_only_the_held_page(self):
        self.assertRuns(r"""
 using Event=CB1::GeneratedDVCadence::Event;
 constexpr uint64_t T=41709000, base=11590235476923ULL;
 for(bool corrected : {false,true}){
   window={};window.segment=true;window.gfx.refresh=24000./1001;
   window.gfx.latencyMs=81.2;
   auto& cad=window.m_generatedCadence;
   cad.Begin(base,T);
   const auto deadline=cad.deadline;
   CRenderManager r;r.m_fps=24000.f/1001;r.m_clockSync.m_enabled=true;
   for(int i=0;i<4;i++)r.m_Queue[i].pts=16517000+i*41666;
   r.m_Queue[1].pts=16558000;r.m_Queue[2].pts=16600000;r.m_Queue[3].pts=16642000;
   r.m_queued={1,2,3};
   auto tick=[&](double clock,uint64_t time,double age){
     window.age=age;g_nowNs=time;r.m_dvdClock.now=clock;
     r.m_presentstep=PRESENT_READY;r.PrepareNextRender();
   };
   tick(16496121,base-T+2363000,2363);
   assert(r.m_presentsource==1);
   if(corrected){
     r.m_clockSync.m_errCount=30;r.m_clockSync.m_error=30*15902.;
     tick(16277700,base+2226000,2226);
     assert(r.m_presentsource==1);
     assert(r.m_clockSync.m_errCount==1 && r.m_clockSync.m_syncOffset==0);
   }
   auto scan=[&](unsigned i,uint64_t prev,uint64_t release=0){
     return cad.Observe(i,i+3,3,{prev,prev+10000000,prev+3000000,prev+T},prev+T,false,release);
   };
   assert(scan(220,base-T)==Event::Pending);
   assert(scan(221,base,cad.TakeRelease(16558000))==Event::Pending);
   assert(cad.pairs==1);
   window.age.reset();g_nowNs=11590467275910ULL;r.m_dvdClock.now=16507263;
   r.m_presentstep=PRESENT_READY;r.PrepareNextRender();
   assert(r.m_presentsource==2);
   const auto release=cad.TakeRelease(16600000);
   if(corrected)assert(release>base+223000000 && release<base+224000000);
   else assert(!release);
   assert(!cad.TakeRelease(16600000));
   const uint64_t prev=base+T,flip=prev+5*T;
   CB1::CadenceTiming t{prev,prev+204804000,prev+191338000,flip};
   auto late=cad,starved=cad,regressed=cad;
   assert(late.Observe(222,225,3,{prev,g_nowNs+T,prev+191338000,g_nowNs+T+1},
                       g_nowNs+T+1,false,release)==Event::Refuse);
   assert(starved.Observe(222,224,3,t,flip,false,release)==Event::Refuse);
   regressed.frontier=226;
   assert(regressed.Observe(222,225,3,t,flip,false,release)==Event::Refuse);
   const auto result=cad.Observe(222,225,3,t,flip,false,release);
   if(!corrected){assert(result==Event::Refuse);continue;}
   assert(result==Event::Pending && cad.pairs==0 && cad.deadline==deadline);
   for(int i=0;i<24;i++)
     assert(scan(223+i,flip+i*T)==(i==23?Event::Admit:Event::Pending));
 }
 // A real clock step cannot excuse a late wakeup once the head is due.
 CB1::GeneratedDVCadence wake;
 wake.Begin(base,T);
 wake.Schedule(16496121,16558000,0,false,0);
 g_nowNs=base;
 wake.Schedule(16277700,16600000,222472,true,base);
 g_nowNs=base+6*T;
 assert(wake.Schedule(16570000,16600000,-1,false,0));
 assert(!wake.TakeRelease(16600000));
 g_nowNs=base+600000000;
 wake.Schedule(16600001,16600000,-1,false,0);
 const auto due=wake.TakeRelease(16600000);
 assert(due==base+7*T);
 assert(wake.Observe(221,224,3,{base,base+1,base+2,base+T},base+T)==Event::Pending);
 assert(wake.Observe(222,225,3,{base+T,g_nowNs+2,g_nowNs+1,g_nowNs+3},g_nowNs+3,
                     false,due)==Event::Refuse);
""")

    def test_resume_does_not_count_an_in_flight_preroll_as_playback(self):
        self.assertRuns(r"""
 using Event=CB1::GeneratedDVCadence::Event;
 constexpr uint64_t T=41709000,b=12841414022060ULL;
 for(bool preroll : {true,false}){
   CB1::GeneratedDVCadence cad;
   cad.Begin(b-T,T);cad.Pause(b-T);cad.Resume(b);
   assert(cad.Observe(326,330,3,{0,b+2,preroll?b-1:b+1,b+T},b+T)==Event::Pending);
   const auto result=cad.Observe(327,331,3,{b+T,b+2*T+1,b+2*T,b+3*T},b+3*T);
   if(!preroll){assert(result==Event::Refuse);continue;}
   assert(result==Event::Pending && cad.pairs==0);
   assert(cad.Observe(328,332,3,{b+3*T,b+3*T+2,b+3*T+1,b+4*T},b+4*T)==Event::Pending);
   assert(cad.pairs==1);
 }
 window={};window.segment=true;window.gfx.refresh=24000./1001;
 window.gfx.latencyMs=83.417;window.queued=true;
 CRenderManager r;r.m_fps=24000.f/1001;r.m_clockSync.m_enabled=true;
 r.m_Queue[0].pts=26026000;r.m_Queue[1].pts=26068000;r.m_Queue[2].pts=26109000;
 r.m_queued={1,2};r.m_dvdClock.now=25968769;
 r.PrepareNextRender();
 assert(r.m_presentsource==0);
 window.age=2000;window.presented=std::make_pair(25984000.,b);
 r.PrepareNextRender();
 assert(r.m_presentsource==1);
 window.age.reset();window.presented.reset();window.queued=false;
 r.m_dvdClock.now=26110000;
 r.PrepareNextRender();
 assert(r.m_presentsource==2);
""")

    def test_resume_distinguishes_a_held_pts_from_a_late_first_pair(self):
        self.assertRuns(r"""
 using Event=CB1::GeneratedDVCadence::Event;
 constexpr uint64_t T=41709000,b=19072315817609ULL;
 for(double wait : {41986.,16073.,22.}){
   CB1::GeneratedDVCadence cad;
   cad.Begin(b-2*T,T);cad.Pause(b-2*T);cad.Resume(b-T);
   const auto deadline=cad.deadline;
   assert(cad.Observe(90,93,3,{b-T,b-T+2,b-T+1,b},b)==Event::Pending);
   for(int control=1;control<=5;control++){
     auto c=cad;
     if(control==1)c.resumed=0;
     if(control==2)c.pairs=1;
     g_nowNs=b+11000000;
     c.Schedule(3685497,3754000,control==5?0:wait,control==3,control==4?b-1:b);
     g_nowNs=b+3*T;
     c.Schedule(3754000,3754000,0,false,0);
     assert(!c.TakeRelease(3754000));
     assert(c.Observe(91,94,3,{b,b+58971000,b+45762000,b+2*T},g_nowNs)==Event::Refuse);
   }
   g_nowNs=b+11000000;
   cad.Schedule(3685497,3754000,wait,false,b);
   const uint64_t due=b+(wait>T/1000.?2:1)*T;
   g_nowNs=due-1;
   assert(cad.Schedule(3754000,3754000,-1,false,0));
   g_nowNs=due+4000000;
   assert(!cad.Schedule(3754000,3754000,-1,false,0));
   const auto release=cad.TakeRelease(3754000);
   assert(release==due && !cad.TakeRelease(3754000));
   auto late=cad;
   assert(late.Observe(91,94,3,{b,due+T-1,due+1,due+T},due+T,false,release)==Event::Refuse);
   assert(cad.Observe(91,94,3,{b,due+17262000,due+4053000,due+T},due+T,false,release)==Event::Pending);
   assert(!cad.pairs && cad.deadline==deadline);
   for(unsigned i=0;i<24;i++){
     const auto prev=due+(i+1)*T;
     assert(cad.Observe(92+i,95+i,3,{prev,prev+2,prev+1,prev+T},prev+T)==
            (i==23?Event::Admit:Event::Pending));
   }
 }
""")

    def test_quick_switch_draws_the_probed_head_before_catching_up(self):
        self.assertRuns(r"""
 for(bool first : {true,false}){
   window={};window.segment=true;window.gfx.refresh=24000./1001;
   window.async=false;window.gfx.latencyMs=125.125;
   window.m_generatedOwner=true;window.m_generatedPhysical=!first;
   CRenderManager r;r.m_fps=24000.f/1001;r.m_clockSync.m_enabled=true;
   r.m_Queue[1].pts=2628000;r.m_Queue[2].pts=2669000;
   r.m_Queue[3].pts=2711000;r.m_Queue[4].pts=2753000;
   r.m_queued={1,2,3,4};
   r.m_dvdClock.now=2460000;
   r.PrepareNextRender();
   assert(r.m_presentsource==0 && r.m_queued.size()==4);
   r.m_dvdClock.now=2610731;
   r.PrepareNextRender();
   assert(r.m_presentsource==(first ? 1 : 3));
 }
""")

    def test_switch_does_not_count_an_empty_async_slot_as_latency(self):
        self.assertRuns(r"""
 for(bool hot : {true,false}){
   window={};window.segment=true;window.gfx.refresh=24000./1001;
   window.async=false;window.gfx.latencyMs=0;
   window.m_generatedOwner=true;window.m_generatedPhysical=true;
   CRenderManager r;r.m_fps=24000.f/1001;r.m_clockSync.m_enabled=true;
   r.m_aiSwitchPriming=hot;
   r.m_Queue[0].pts=2628000;r.m_Queue[1].pts=2669000;
   r.m_Queue[2].pts=2711000;r.m_Queue[3].pts=2753000;
   r.m_queued={1,2,3};
   r.m_dvdClock.now=2590000;
   r.PrepareNextRender();
   assert(r.m_presentsource==0 && r.m_aiSwitchPriming==hot);
   r.m_dvdClock.now=2622110;
   r.PrepareNextRender();
   assert(r.m_presentsource==0 && r.m_aiSwitchPriming==hot);
   r.m_dvdClock.now+=41708;
   r.PrepareNextRender();
   assert(r.m_presentsource==1 && !r.m_aiSwitchPriming);
 }
""")

    def test_generated_rounded_pts_stay_on_the_same_refresh(self):
        self.assertRuns(r"""
 for(bool generated : {false,true}){
   for(double lead : {-1200.,-235.,41900.,42150.,43700.}){
     window={};window.segment=generated;window.gfx.refresh=24000./1001;
     window.gfx.latencyMs=41.70833;window.age=11064.;
     CRenderManager r;r.m_fps=24000.f/1001;r.m_clockSync.m_enabled=true;
     r.m_Queue[0].pts=3378000;
     r.m_Queue[1].pts=3420000;r.m_Queue[2].pts=3462000;r.m_Queue[3].pts=3503000;
     r.m_queued={1,2,3};
     r.m_dvdClock.now=3420000+lead-62562.5+*window.age;
     r.PrepareNextRender();
     const int expected=lead < (generated ? -1000 : 0) ? 0 : (lead>=(generated ? 43000 : 42000) ? 2 : 1);
     assert(r.m_presentsource==expected);
   }
 }
""")

    def test_matched_rate_shows_the_current_picture(self):
        # 24p on 24 Hz and 60p on 60 Hz: the shown picture starts with its audio.
        self.assertRuns(r'''
 check("24p@24",{24,24},0.25,0.25,0);
 check("60p@60",{60,60},0.25,0.25,0);
 check("24p@24 deeper scanout",{24,24,0,0,3},0.25,0.25,0);
 check("24p@24 misreported latency",{24,24,0,0,2,125},0.25,0.25,0);''')

    def test_startup_lag_is_recovered(self):
        # Dolby Vision activation lets audio run before the first picture is shown.
        self.assertRuns(r'''
 check("24p@24 startup 590 ms",{24,24,590},0.25,0.25,0);
 check("24p@24 startup one frame",{24,24,45},0.25,0.25,0);
 check("24p@24 startup phase error",{24,24,590,0,2,0,18},0.25,0.25,0);
 check("23.976p@24 startup 590 ms",{24,24000.0/1001,590},1.0,0.0,2);''')

    def test_adaptive_catches_up_only_after_a_picture_expires(self):
        self.assertRuns(r"""
 // Reproduce the first scheduling decision after the 23.976 Hz modeset.
 constexpr double refresh=1000000.0/23.976;
 for(bool async:{false,true}){
   window={};
   window.adaptive=true;window.async=async;
   window.gfx.refresh=23.976;
   window.gfx.latencyMs=async?83.417:125.125;
   CRenderManager r;
   r.m_fps=23.976f;r.m_clockSync.m_enabled=true;
   r.m_dvdClock.now=74307;
   for(int i=1;i<7;++i){
     r.m_Queue[i].pts=i*refresh;r.m_Queue[i].duration=refresh;r.m_queued.push_back(i);
   }
   if(async) window.age=1500;
   r.PrepareNextRender();
   assert(r.m_presentstep==PRESENT_FLIP && r.m_presentsource==1 && r.m_QueueSkip==0);
   // A measured pipeline delay still catches up genuinely late pictures.
   for(int i=0;i<8;++i){
     const uint64_t start=(i+1)*100000000;
     r.m_clockSync.m_cb1Latency.Selected(i,start);
     r.m_clockSync.m_cb1Latency.Completed(i,start+83417000);
   }
   window.async=true;
   window.age=1500;
   // The first estimate must not skip an on-time head.
   r.m_dvdClock.now=2*refresh+39000;
   r.m_presentstep=PRESENT_READY;
   r.PrepareNextRender();
   assert(r.m_presentsource==2 && r.m_QueueSkip==0);
   // A CPU tick after the deadline can still be within the last scanout interval.
   window.age=23030;
   r.m_dvdClock.now=5*refresh+10000;
   r.m_presentstep=PRESENT_READY;
   r.PrepareNextRender();
   assert(r.m_presentsource==3 && r.m_QueueSkip==0);
   window.age=1500;
   r.m_dvdClock.now=8*refresh;
   r.m_presentstep=PRESENT_READY;
   r.PrepareNextRender();
   assert(r.m_presentsource==6 && r.m_QueueSkip>0);
 }
""")

    def test_unmatched_rates_stay_within_one_picture(self):
        # Without a matching refresh, the shown picture is valid within one refresh of scanout.
        self.assertRuns(r'''
 check("23.976p@24",{24,24000.0/1001},1.0,0.0,2);
 check("24p@60",{60,24},1.0,1.0,0);
 check("25p@60",{60,25},1.0,1.0,0);
 check("24p@50",{50,24},1.0,1.0,0);''')

    def test_live_25p_at_50hz_latches_on_every_second_refresh(self):
        # The render thread wakes independently of KMS on live async DV.
        result = run(r"""
 constexpr double period=20000, frame=2*period;
 for(double clockPhase : {0.,4800.,9200.,13800.,19800.}){
   window={};window.gfx.refresh=50;window.gfx.latencyMs=60;
   CRenderManager r;r.m_fps=50;r.m_clockSync.m_enabled=true;
   // The renderer's interlaced mode hint says 50 even when submitted pictures are 25 fps.
   double now=0,nextPts=0,lastLatch=-1,latchDue=0,lastCompletion=0,pendingPts=0;
   std::mt19937 random(7);
   std::uniform_int_distribution<int> tick(5000,15000), work(1000,3100);
   int irregular=0, total=0;
   for(int i=1;i<8;i++)r.m_free.push_back(i);
   for(int i=0;i<3000;i++,now+=tick(random)){
     if(latchDue && latchDue<=now){
       lastCompletion=latchDue;latchDue=0;
       window.presented=std::make_pair(pendingPts,uint64_t(lastCompletion*1000));
     }
     window.age=lastCompletion && now-lastCompletion<=50000 ?
         std::optional<double>(now-lastCompletion) : std::nullopt;
     while(!r.m_discard.empty()){r.m_free.push_back(r.m_discard.front());r.m_discard.pop_front();}
     while(r.m_queued.size()<3 && !r.m_free.empty()){
       int slot=r.m_free.front();r.m_free.pop_front();
       r.m_Queue[slot].pts=nextPts;r.m_Queue[slot].duration=frame;
       nextPts+=frame;r.m_queued.push_back(slot);
     }
     g_nowNs=uint64_t(now*1000+1);r.m_dvdClock.now=now+clockPhase;
     r.m_presentstep=PRESENT_READY;
     r.PrepareNextRender();
     if(r.m_presentstep==PRESENT_FLIP){
       const double latch=std::ceil((now+work(random))/period)*period;
       if(i>200){irregular+=latch-lastLatch!=frame;total++;}
       pendingPts=r.m_Queue[r.m_presentsource].pts;latchDue=lastLatch=latch;
     }
   }
   std::printf("phase %.1f ms: irregular %d/%d, skips %d\n",
               clockPhase/1000.,irregular,total,r.m_QueueSkip.load());
   if(total<650 || total>750 || irregular*100>total || r.m_QueueSkip)
     return 1;
 }
""")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_overloaded_scanout_does_not_keep_a_frame_of_lag(self):
        # A GPU that sometimes misses its refresh may skip, but must not stay a picture late.
        self.assertRuns(r'''
 const auto r=Run({24,24,590,0.3},24*60,24*3);
 std::printf("overload mean=%.1f late=%.1f\n",r.meanMs,r.worstLateMs);
 if(r.meanMs< -1000.0/24/4 || r.worstLateMs< -1000.0/24){std::printf("FAILED overload\n");return 1;}''')

    def test_latency_uses_first_completed_scanout_and_ignores_stalls(self):
        result = run(r'''
 DVBRIDGE::PresentationLatency latency;
 const auto at=[](int picture){return 1000000ull*(picture+1);};
 const auto sample=[&](int picture,uint64_t delay){latency.Selected(picture,at(picture));latency.Completed(picture,at(picture)+delay);};
 assert(!latency.EstimateUs());
 for(int i=0;i<7;++i)sample(i,80000000);
 assert(!latency.EstimateUs());
 sample(7,80000000);
 assert(latency.EstimateUs() && std::abs(*latency.EstimateUs()-80000)<1);
 // A repeated scanout of the same picture and one stall do not move the median.
 latency.Completed(7,at(7)+120000000);
 sample(8,400000000);
 assert(std::abs(*latency.EstimateUs()-80000)<1);
 // Samples beyond the bound and unknown pictures are ignored.
 sample(9,900000000);
 latency.Completed(42,123456789);
 assert(std::abs(*latency.EstimateUs()-80000)<1);
 // A sustained change replaces the old delay.
 for(int i=10;i<30;++i)sample(i,125000000);
 assert(std::abs(*latency.EstimateUs()-125000)<1);
 latency.Reset();assert(!latency.EstimateUs());
 return 0;''')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


    def test_first_motion_after_long_still_uses_one_refresh_lead(self):
        result = run(r"""
 auto check_case = [](double hz, double fps, double prevPts, double nextPts,
                      double clockNow, bool pending, bool hasEst,
                      std::optional<double> age, bool expectPick,
                      bool segment = false, double held = 400000.0) {
   const double T = 1e6 / hz;
   window = {};
   window.async = true;
   window.pending = pending;
   window.segment = segment;
   window.age = age;
   window.gfx.refresh = hz;
   window.gfx.latencyMs = 2.0 * T / 1000.0;
   window.presented = std::make_pair(prevPts, 1000000000ULL);
   g_nowNs = uint64_t(1000000000.0 + held * 1000.0);
   CRenderManager r;
   r.m_fps = float(fps);
   r.m_clockSync.m_enabled = true;
   r.m_clockSync.m_cb1Phase = true;
   if (hasEst) {
     for (int i = 0; i < 10; ++i) {
       r.m_clockSync.m_cb1Latency.Selected(i * T, 1000000000ULL + uint64_t(i * T * 1000.0));
       r.m_clockSync.m_cb1Latency.Completed(i * T, 1000000000ULL + uint64_t((i + 2) * T * 1000.0));
     }
   }
   r.m_Queue[0].pts = prevPts; r.m_Queue[0].duration = T;
   r.m_presentsource = 0;
   r.m_Queue[1].pts = nextPts; r.m_Queue[1].duration = T;
   r.m_Queue[2].pts = nextPts + T; r.m_Queue[2].duration = T;
   r.m_queued.push_back(1); r.m_queued.push_back(2);
   r.m_dvdClock.now = clockNow;
   r.m_presentstep = PRESENT_READY;
   r.PrepareNextRender();
   const bool picked = (r.m_presentstep == PRESENT_FLIP && r.m_Queue[r.m_presentsource].pts == nextPts);
   assert(picked == expectPick);
 };
 constexpr double T60 = 1e6 / 60.0;
 constexpr double T5994 = 1e6 / (60000.0 / 1001.0);
 constexpr double T24 = 1e6 / (24000.0 / 1001.0);
 constexpr double T50 = 1e6 / 50.0;
 // 60.000 Hz long still, nothing pending: waits at -1.6T, picks at -1.4T.
 check_case(60.0, 60.0, 0.0, 417000.0, 417000.0 - 1.6 * T60, false, false, std::nullopt, false);
 check_case(60.0, 60.0, 0.0, 417000.0, 417000.0 - 1.4 * T60, false, false, std::nullopt, true);
 // 59.94 Hz long still, nothing pending: waits at -1.6T, picks at -1.4T.
 check_case(60000.0 / 1001.0, 60000.0 / 1001.0, 0.0, 417000.0, 417000.0 - 1.6 * T5994, false, false, std::nullopt, false);
 check_case(60000.0 / 1001.0, 60000.0 / 1001.0, 0.0, 417000.0, 417000.0 - 1.4 * T5994, false, false, std::nullopt, true);
 // Guards: pending presentation, immediate start, measured latency, fresh age, non-60Hz, non-1:1 keep 2-refresh lead.
 check_case(60.0, 60.0, 0.0, 417000.0, 417000.0 - 1.6 * T60, true, false, std::nullopt, true);
 check_case(60.0, 60.0, 0.0, T60, T60 - 1.6 * T60, false, false, std::nullopt, true, false, T60);
 // A 400 ms opening hold can end at an adjacent PTS. A seek or a redraw can also be fresh.
 for(double prev:{0.0,400000.0}){
   check_case(60,60,prev,417000,417000-1.6*T60,false,false,std::nullopt,false,false,400000);
   check_case(60,60,prev,417000,417000-1.4*T60,false,false,std::nullopt,true,false,400000);
   for(double held:{-T60,T60,2.0*T60})
     check_case(60,60,prev,417000,417000-1.6*T60,false,false,std::nullopt,true,false,held);
 }
 check_case(60.0, 60.0, 0.0, 417000.0, 417000.0 - 1.6 * T60, false, true, std::nullopt, true);
 check_case(60.0, 60.0, 0.0, 417000.0, 417000.0 - 1.6 * T60, false, false, 4000.0, true);
 check_case(24000.0 / 1001.0, 24000.0 / 1001.0, 0.0, 500000.0, 500000.0 - 1.6 * T24, false, false, std::nullopt, true);
 check_case(50.0, 50.0, 0.0, 500000.0, 500000.0 - 1.6 * T50, false, false, std::nullopt, true);
 check_case(60.0, 24.0, 0.0, 417000.0, 417000.0 - 1.6 * T60, false, false, std::nullopt, true);
 // A generated page queue counts its own depth, so its lead is left alone.
 check_case(60.0, 60.0, 0.0, 417000.0, 417000.0 - 1.6 * T60, false, false, std::nullopt, true, true);
 return 0;
""")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_paused_clock_does_not_calibrate_clock_sync(self):
        result = run(r"""
 constexpr double frame=1e6/24.0;
 // CB1 async DV paused: turning physicalPhase off must not calibrate on the frozen clock.
 {
   window={};window.async=true;window.gfx.refresh=24;window.gfx.latencyMs=83.333;
   CRenderManager r;r.m_fps=24;r.m_clockSync.m_enabled=true;r.m_clockSync.m_cb1Phase=true;
   r.m_Queue[0].pts=10*frame;
   r.m_Queue[1].pts=11*frame;r.m_Queue[1].duration=frame;
   r.m_Queue[2].pts=12*frame;r.m_Queue[2].duration=frame;
   r.m_queued.push_back(1);r.m_queued.push_back(2);
   r.m_dvdClock.now=10*frame+5000;r.m_dvdClock.paused=true;
   for(int i=0;i<40;++i){
     g_nowNs=uint64_t((i+1)*11000000ULL);
     r.m_presentstep=PRESENT_READY;
     r.PrepareNextRender();
   }
   assert(r.m_clockSync.m_syncOffset==0 && r.m_dvdClock.adjust==0 && r.m_clockSync.m_errCount==0);
 }
 // Non-async matched-rate paused: pre-pause sync offset and vsync adjust survive pause and resume.
 {
   window={};window.async=false;window.gfx.refresh=24;window.gfx.latencyMs=41.667;
   CRenderManager r;r.m_fps=24;r.m_clockSync.m_enabled=true;
   r.m_clockSync.m_syncOffset=1000;r.m_dvdClock.adjust=-1000;
   r.m_Queue[0].pts=10*frame;
   r.m_Queue[1].pts=11*frame;r.m_Queue[1].duration=frame;
   r.m_Queue[2].pts=12*frame;r.m_Queue[2].duration=frame;
   r.m_queued.push_back(1);r.m_queued.push_back(2);
   r.m_dvdClock.now=10*frame+5000;r.m_dvdClock.paused=true;
   for(int i=0;i<40;++i){r.m_presentstep=PRESENT_READY;r.PrepareNextRender();}
   r.m_dvdClock.paused=false;
   r.m_presentstep=PRESENT_READY;r.PrepareNextRender();
   assert(r.m_clockSync.m_syncOffset==1000 && r.m_dvdClock.adjust==-1000);
 }
 // VideoBypassesFramebuffer() renderer paused: isPaused is false, m_dvdClock.IsPaused() is true.
 {
   window={};window.async=false;window.gfx.refresh=24;window.gfx.latencyMs=41.667;
   CRenderManager r;r.m_fps=24;r.renderer.bypass=true;r.m_clockSync.m_enabled=true;
   r.m_clockSync.m_syncOffset=1000;r.m_dvdClock.adjust=-1000;
   r.m_Queue[0].pts=10*frame;
   r.m_Queue[1].pts=12*frame;r.m_Queue[1].duration=frame;
   r.m_queued.push_back(1);
   r.m_dvdClock.now=10*frame+5000;r.m_dvdClock.paused=true;
   for(int i=0;i<40;++i){r.m_presentstep=PRESENT_READY;r.PrepareNextRender();}
   assert(r.m_clockSync.m_syncOffset==1000 && r.m_dvdClock.adjust==-1000 && r.m_clockSync.m_errCount==0);
 }
""")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_vblank_latency_adjustment_does_not_double_subtract_cb1_async(self):
        result = run(r"""
 // 24p@24Hz async DV with GetFrameLatencyAdjustment() returning 11 ms vblank age:
 // m_cb1Latency.Selected() anchors to the last vblank so EstimateUs() stays at 2*T,
 // and clock sync skips the duplicate completionAge subtraction.
 // At -900 us the render loop woke inside the vblank, whose stamp is for its end and still ahead.
 constexpr double T = 1e6 * 1001.0 / 24000.0;
 for (const double ageUs : {11000.0, -900.0}) {
   window = {};
   window.async = true;
   window.gfx.refresh = 24000.0 / 1001.0;
   window.gfx.latencyMs = 2.0 * T / 1000.0;
   CRenderManager r;
   r.m_fps = float(window.gfx.refresh);
   r.m_clockSync.m_enabled = true;
   r.m_clockSync.m_cb1Phase = true;
   for (int i = 0; i < 40; ++i) {
     const uint64_t vblankNs = 1000000000ULL + static_cast<uint64_t>(std::llround(i * T * 1000.0));
     g_nowNs = vblankNs + static_cast<int64_t>(ageUs * 1000.0);
     window.frameLatencyAdjMs = float(ageUs / 1000.0);
     window.age = ageUs;
     window.presented = std::make_pair((i - 1) * T, vblankNs);
     r.m_presentsource = 0; r.m_presentsourcePast = -1;
     r.m_Queue[0].pts = (i - 1) * T; r.m_Queue[0].duration = T;
     r.m_Queue[1].pts = (i + 1) * T; r.m_Queue[1].duration = T;
     r.m_Queue[2].pts = (i + 2) * T; r.m_Queue[2].duration = T;
     r.m_queued = {1, 2};
     r.m_dvdClock.now = (i - 1) * T + ageUs;
     r.m_presentstep = PRESENT_READY;
     r.PrepareNextRender();
   }
   const auto est = r.m_clockSync.m_cb1Latency.EstimateUs();
   assert(est && std::abs(*est - 2.0 * T) < 100.0);
   assert(std::abs(r.m_clockSync.m_syncOffset) < 100.0);
 }
 // 25p@50Hz async repeated refresh: completionAge=30ms, vblank age=10ms -> no double subtraction.
 {
   constexpr double F = 40000.0;
   window = {};
   window.async = true;
   window.gfx.refresh = 50.0;
   window.gfx.latencyMs = 60.0;
   CRenderManager r;
   r.m_fps = 50.0f;
   r.m_clockSync.m_enabled = true;
   r.m_clockSync.m_cb1Phase = true;
   r.m_Queue[0].pts = 0; r.m_Queue[0].duration = F;
   r.m_Queue[1].pts = F; r.m_Queue[1].duration = F;
   r.m_Queue[2].pts = 2 * F; r.m_Queue[2].duration = F;
   r.m_queued = {1, 2};
   const uint64_t v0 = 20000000000ULL;
   g_nowNs = v0 + 30000000ULL;
   window.presented = std::make_pair(0.0, v0);
   window.age = 30000.0;
   window.frameLatencyAdjMs = 10.0f;
   r.m_dvdClock.now = 30000.0;
   r.m_presentstep = PRESENT_READY;
   r.PrepareNextRender();
   assert(std::abs(r.m_clockSync.m_error) < 200.0);
 }
 // Generated HDR segment with live GetFrameLatencyAdjustment() > 0 does not double-subtract.
 {
   auto pts = [&](int i) { return 1e6 + 1000.0 * std::round(i * T / 1000.0); };
   window = {};
   window.async = true;
   window.segment = true;
   window.gfx.refresh = 24000.0 / 1001.0;
   window.gfx.latencyMs = T / 1000.0;
   CRenderManager r;
   r.m_fps = float(window.gfx.refresh);
   r.m_clockSync.m_enabled = true;
   window.m_generatedCadence.Begin(1000000000ULL, std::llround(T * 1000.0));
   for (int i = 0; i < 40; ++i) {
     uint64_t start = 1000000000ULL + std::llround(i * T * 1000.0);
     window.presented = std::make_pair(pts(i), start);
     r.m_presentsource = 0; r.m_presentsourcePast = -1;
     for (int j = 0; j <= 3; ++j) r.m_Queue[j].pts = pts(i + j);
     r.m_queued = {1, 2, 3};
     for (double age : {10494.0, 22200.0, 34000.0}) {
       window.age = age;
       window.frameLatencyAdjMs = float(age / 1000.0);
       g_nowNs = start + static_cast<uint64_t>(age * 1000.0);
       r.m_dvdClock.now = 1e6 + i * T + age;
       r.m_presentstep = PRESENT_READY;
       r.PrepareNextRender();
       assert(r.m_presentsource == 1 && r.m_QueueSkip == 0);
       assert((r.m_presentstep == PRESENT_FLIP) == (age == 10494.0));
     }
   }
   assert(std::abs(r.m_clockSync.m_syncOffset) < 1000.0);
 }
 // First-motion lead after a long still still fires when GetFrameLatencyAdjustment() > 0.
 {
   constexpr double T60 = 1e6 / 60.0;
   window = {};
   window.async = true;
   window.gfx.refresh = 60.0;
   window.gfx.latencyMs = 2.0 * T60 / 1000.0;
   window.frameLatencyAdjMs = 8.0f;
   window.presented = std::make_pair(0.0, 1000000000ULL);
   g_nowNs = 1400000000ULL;
   CRenderManager r;
   r.m_fps = 60.0f;
   r.m_clockSync.m_enabled = true;
   r.m_clockSync.m_cb1Phase = true;
   r.m_Queue[0].pts = 0.0; r.m_Queue[0].duration = T60;
   r.m_Queue[1].pts = 417000.0; r.m_Queue[1].duration = T60;
   r.m_Queue[2].pts = 417000.0 + T60; r.m_Queue[2].duration = T60;
   r.m_queued = {1, 2};
   r.m_dvdClock.now = 417000.0 - 1.6 * T60 + 8000.0;
   r.m_presentstep = PRESENT_READY;
   r.PrepareNextRender();
   assert(r.m_presentstep == PRESENT_READY);
 }
 return 0;
""")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_vblank_age_is_signed_within_the_vblank(self):
        # DRM stamps a vblank with the end of its interval, so at its start the age is negative.
        gbm = shipped('xbmc/windowing/gbm/WinSystemGbm.cpp')
        helpers = re.search(r'^constexpr int maxVblankAgeInRefreshes = .*?^}', gbm, re.S | re.M)[0]
        code = r"""
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
using namespace std::chrono_literals;
int64_t g_now = 0;
uint64_t g_stamp = 0;
int g_result = 0;
struct FakeClock {
  using time_point = std::chrono::steady_clock::time_point;
  static time_point now() { return time_point{std::chrono::nanoseconds{g_now}}; }
};
int drmCrtcGetSequence(int, int, uint64_t* sequence, uint64_t* ns) {
  *sequence = 1; *ns = g_stamp; return g_result;
}
struct Crtc { int GetCrtcId() const { return 1; } };
struct Drm { Crtc crtc; const Crtc* GetCrtc() const { return &crtc; } int GetFileDescriptor() const { return 1; } };
struct Gfx { float fps = 0; float GetFPS() const { return fps; } };
struct CWinSystemGbm {
  Drm drm; Drm* m_DRM = &drm; Gfx gfx; Gfx& GetGfxContext() { return gfx; }
  float GetFrameLatencyAdjustment();
};
""" + helpers + "\nfloat CWinSystemGbm::GetFrameLatencyAdjustment()\n" + body(
            gbm, 'float CWinSystemGbm::GetFrameLatencyAdjustment()').replace(
                'std::chrono::steady_clock::now()', 'FakeClock::now()') + r"""
int main() {
  for (const float fps : {23.976f, 24.0f, 25.0f, 50.0f, 59.94f, 60.0f}) {
    CWinSystemGbm window; window.gfx.fps = fps;
    const double period = 1000.0 / fps;
    auto expect = [&](double ageMs, double wanted, const char* what) {
      g_stamp = 1000000000000ULL;
      g_now = static_cast<int64_t>(g_stamp) + std::llround(ageMs * 1e6);
      const double got = window.GetFrameLatencyAdjustment();
      if (std::abs(got - wanted) > 0.005) {
        std::printf("FAILED %s at %.3f Hz: %.3f ms, wanted %.3f\n", what, fps, got, wanted);
        std::exit(1);
      }
    };
    expect(-0.9, -0.9, "start of the vblank");
    expect(-0.04 * period, -0.04 * period, "whole vblank ahead");
    expect(5.0, 5.0, "within the refresh");
    expect(2.25 * period, 0.25 * period, "two refreshes late");
    expect(5.5 * period, 0.0, "too old");
    expect(-1.5 * period, 0.0, "too far ahead");
    g_result = -1; expect(5.0, 0.0, "no timestamp"); g_result = 0;
  }
}
"""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'age.cpp').write_text(code)
            subprocess.run(['c++', '-std=c++20', '-O1', '-Wall', str(root / 'age.cpp'), '-o', str(root / 'age')], check=True)
            result = subprocess.run([str(root / 'age')], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_ordinary_clock_sync_no_early_pick_without_blending_and_phase_wrap(self):
        result = run(r"""
 // Non-blending renderer does not take 25p@50Hz a refresh early when clock sync is enabled;
 // a blending renderer (GL/VDPAU) and unmatched refresh rates keep the early branch.
 {
   constexpr double F = 40000.0;
   auto takesEarly = [&](bool blending, bool clockSync) {
     window = {};
     window.async = false;
     window.gfx.refresh = 50.0;
     window.gfx.latencyMs = 20.0;
     CRenderManager r;
     r.renderer.blending = blending;
     r.m_fps = 25.0f;
     r.m_clockSync.m_enabled = clockSync;
     r.m_Queue[0].pts = 0.0; r.m_Queue[0].duration = F;
     r.m_Queue[1].pts = F; r.m_Queue[1].duration = F;
     r.m_queued = {1};
     r.m_dvdClock.now = 5000.0;
     r.m_presentstep = PRESENT_READY;
     r.PrepareNextRender();
     return r.m_presentstep == PRESENT_FLIP && r.m_presentsourcePast == 0;
   };
   assert(!takesEarly(false, true));
   assert(takesEarly(true, true));
   assert(takesEarly(false, false));
 }
 // Ordinary clock sync averages phase across the refresh boundary and keeps a 0.6-refresh margin.
 {
   constexpr double F = 40000.0;
   window = {};
   window.async = false;
   window.gfx.refresh = 50.0;
   window.gfx.latencyMs = 20.0;
   CRenderManager r;
   r.m_fps = 25.0f;
   r.m_clockSync.m_enabled = true;
   r.m_Queue[0].pts = 0.0; r.m_Queue[0].duration = F;
   r.m_Queue[1].pts = F; r.m_Queue[1].duration = F;
   for (int i = 0; i < 31; ++i) {
     r.m_presentstep = PRESENT_READY;
     r.m_presentsource = 0; r.m_presentsourcePast = -1;
     r.m_Queue[1].pts = 100000.0;
     r.m_queued = {1};
     const double diff = (i % 2 == 0) ? 9600.0 : -10400.0;
     r.m_dvdClock.now = 100000.0 - 20000.0 + diff;
     r.PrepareNextRender();
   }
   assert(std::abs(r.m_clockSync.m_syncOffset - 9600.0) < 200.0);
   assert(r.m_clockSync.m_hasOffset);
   // Within 0.6*frametime (11 ms <= 12 ms): stays unwrapped.
   for (int i = 0; i < 31; ++i) {
     r.m_presentstep = PRESENT_READY;
     r.m_presentsource = 0; r.m_presentsourcePast = -1;
     r.m_Queue[1].pts = 200000.0;
     r.m_queued = {1};
     r.m_dvdClock.now = 200000.0 - 20000.0 + 11000.0;
     r.PrepareNextRender();
   }
   assert(std::abs(r.m_clockSync.m_syncOffset - 11000.0) < 200.0);
   // Past 0.6*frametime (13 ms > 12 ms): wraps via std::remainder to -7 ms.
   for (int i = 0; i < 31; ++i) {
     r.m_presentstep = PRESENT_READY;
     r.m_presentsource = 0; r.m_presentsourcePast = -1;
     r.m_Queue[1].pts = 300000.0;
     r.m_queued = {1};
     r.m_dvdClock.now = 300000.0 - 20000.0 + 13000.0;
     r.PrepareNextRender();
   }
   assert(std::abs(r.m_clockSync.m_syncOffset + 7000.0) < 200.0);
 }
 return 0;
""")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

if __name__ == '__main__':
    unittest.main()
