"""A synchronous native policy commit must not change the scheduler queue depth."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
from test_native_video_source import TREE, body


class NativeDisplayLatencyTests(unittest.TestCase):
    def test_native_policy_transition_keeps_configured_async_latency(self):
        source = (TREE / 'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text()
        function = body(source, 'float CWinSystemGbmGLESContext::GetDisplayLatency()')
        clock = body(source, 'bool CWinSystemGbmGLESContext::GeneratedSegmentClock() const')
        first = body(source, 'bool CWinSystemGbmGLESContext::GeneratedFirstDraw() const')
        header = (TREE / 'xbmc/windowing/gbm/WinSystemGbmGLESContext.h').read_text()
        gui = body(header, 'bool HasHDR10ConversionGUI() const')
        queued = body(header, 'bool GeneratedPageQueued() const')
        program = r'''
#include <algorithm>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <memory>
#include <optional>
#define CB1_HAS_HDR10_AI
namespace DVBRIDGE {
struct Owner { int revision; uint64_t generation=8; bool operator==(const Owner&) const=default; };
bool GeneratedProbationAsync(Owner owner,bool){return owner.revision==1;}
bool AwaitingCurveSwitch(int revision){return revision==1;}
}
#include "dvbridge_policy.h"
struct Cache {float fps=30;float GetVideoFps(){return fps;}
 uint64_t GetVideoProcessingGeneration(){return 8;}};
struct CServiceBroker {static Cache& GetDataCacheCore(){static Cache c;return c;}};
struct DRM {struct Mode{float fRefreshRate=60;}mode;Mode GetCurrentMode(){return mode;}};
struct Context {bool enabled=true;uint64_t stream=1;
 bool AsyncPreparationConfigured() const {return enabled && stream;}};
struct Bridge {
 bool advanced=false;std::shared_ptr<Context> context=std::make_shared<Context>();
 bool reserve=false;
 bool Advanced(){return advanced;}
 bool PlayerLedCpuReserve(){return reserve;}
 auto GetContext(){return context;}
};
struct CWinSystemGbmEGLContext {float GetDisplayLatency(){return -1;}};
struct CWinSystemGbmGLESContext:CWinSystemGbmEGLContext {
 DRM drm;DRM* m_DRM=&drm;
 std::shared_ptr<Bridge> m_dvBridge=std::make_shared<Bridge>();
 bool active=true,available=true,m_hdrConversion=false;
 bool m_generatedPhysical=false,m_generatedQualified=false;
 struct Page{DVBRIDGE::Owner selection;};
 std::optional<Page> m_generatedPage;
 std::optional<DVBRIDGE::Owner> m_generatedOwner;
 struct Selection {struct Policy{int mode=DVBRIDGE_MODE_STANDARD;}policy;}m_dvSelection;
 bool m_guiCacheValid=false;
 unsigned m_guiCachedElementCount=0, m_dvSubtitleDraws=0;
 bool HasHDR10ConversionGUI() const HDR_GUI
 bool CB1AsyncPlayback(){return active;}
 bool CB1AsyncAvailable() const {return available;}
 bool GeneratedSegmentClock() const CLOCK
 bool GeneratedFirstDraw() const FIRST
 bool GeneratedPageQueued() const QUEUED
 float GetDisplayLatency() FUNCTION
};
int main(){
 CWinSystemGbmGLESContext active;assert(active.GetDisplayLatency()==50);
 active.drm.mode.fRefreshRate=30;
 active.m_dvBridge->reserve=true;
 assert(std::abs(active.GetDisplayLatency()-100.0f)<0.01f);
 active.m_dvBridge->reserve=false;
 assert(std::abs(active.GetDisplayLatency()-66.6667f)<0.01f);
 // A profile re-armed after draining starts with no asynchronous successor.
 auto& fps=CServiceBroker::GetDataCacheCore().fps;
 fps=24000.f/1001;
 for(bool async:{false,true}){
   CWinSystemGbmGLESContext segment;
   segment.active=async;
   segment.m_dvBridge->advanced=true;
   segment.drm.mode.fRefreshRate=fps;
   const float normal=segment.GetDisplayLatency();
   assert(!segment.GeneratedFirstDraw());
   segment.m_generatedOwner=DVBRIDGE::Owner{1,7};
   assert(!segment.GeneratedFirstDraw());
   segment.m_generatedOwner=DVBRIDGE::Owner{2};
   assert(!segment.GeneratedFirstDraw());
   segment.m_generatedOwner=DVBRIDGE::Owner{1};
   assert(segment.GeneratedFirstDraw());
   assert(segment.GetDisplayLatency()==normal); // before the first receipt
   segment.m_generatedPhysical=true;
   assert(!segment.GeneratedFirstDraw());
   assert(segment.GeneratedSegmentClock());
   const float single=async ? 41.70833f : 0;
   assert(std::abs(segment.GetDisplayLatency()-single)<0.01f);
   segment.m_generatedPage.emplace(DVBRIDGE::Owner{1});
   assert(std::abs(segment.GetDisplayLatency()-2*single)<0.01f);
   segment.m_generatedPage.emplace(DVBRIDGE::Owner{2});
   assert(std::abs(segment.GetDisplayLatency()-single)<0.01f);
   segment.m_generatedPage.reset();
   for(int scenario=0;scenario<6;++scenario){
     auto other=segment;
     if(scenario==0)other.m_generatedPhysical=false;
     if(scenario==1)other.m_generatedQualified=true;
     if(scenario==2)other.m_generatedOwner.reset();
     if(scenario==3)other.m_generatedOwner=DVBRIDGE::Owner{2}; // stale
     if(scenario==4)other.available=false;
     if(scenario==5){other.m_generatedOwner=DVBRIDGE::Owner{2};other.m_generatedQualified=true;}
     assert(other.GeneratedSegmentClock()==(scenario==1));
     if(scenario==1)assert(std::abs(other.GetDisplayLatency()-single)<0.01f);
     else assert(other.GetDisplayLatency()==normal);
   }
   segment.drm.mode.fRefreshRate=60;
   assert(!segment.GeneratedSegmentClock());
   const float unmatched=segment.GetDisplayLatency();
   segment.m_generatedPage.emplace(DVBRIDGE::Owner{1});
   assert(!segment.GeneratedSegmentClock());
   assert(segment.GetDisplayLatency()==unmatched);
 }
 fps=30;
 for(auto mode:{DVBRIDGE_MODE_STANDARD,DVBRIDGE_MODE_MASTER_REFERENCE,DVBRIDGE_MODE_REFERENCE_COMPACT}){
   CWinSystemGbmGLESContext transition;transition.active=false;
   transition.m_dvSelection.policy.mode=mode;
   assert(transition.GetDisplayLatency()==50);
 }
 CWinSystemGbmGLESContext hdr;
 hdr.active=false;
 hdr.m_hdrConversion=true;
 hdr.m_dvSelection.policy.mode=DVBRIDGE_MODE_HDR10_BASIC;
 assert(hdr.GetDisplayLatency()==50);
 hdr.m_guiCachedElementCount=2;
 assert(!hdr.HasHDR10ConversionGUI());
 hdr.m_guiCacheValid=true;
 hdr.m_dvSubtitleDraws=2;
 assert(!hdr.HasHDR10ConversionGUI());
 hdr.m_dvSubtitleDraws=1;
 assert(hdr.HasHDR10ConversionGUI());
 hdr.m_dvSelection.policy.mode=DVBRIDGE_MODE_HDR10_EXPERT;
 assert(!hdr.HasHDR10ConversionGUI() && hdr.GetDisplayLatency()==-1);
 // Stopped, disabled, advanced/conversion and unavailable paths keep native fallback.
 for(int scenario=0;scenario<8;++scenario){
   CWinSystemGbmGLESContext other;other.active=false;
   if(scenario==0)other.available=false;
   if(scenario==1)other.m_dvBridge->context->enabled=false;
   if(scenario==2)other.m_dvBridge->context->stream=0;
   if(scenario==3)other.m_dvBridge->advanced=true;
   if(scenario==4)other.m_hdrConversion=true;
   if(scenario==5)other.m_dvSelection.policy.mode=DVBRIDGE_MODE_HDR10_EXPERT;
   if(scenario==6)other.m_dvBridge->context.reset();
   if(scenario==7){other.available=false;other.m_dvBridge.reset();}
   assert(other.GetDisplayLatency()==-1);
 }
}
'''.replace('FUNCTION', function).replace('CLOCK', clock).replace('QUEUED', queued).replace('FIRST', first).replace('HDR_GUI', gui)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'test.cpp').write_text(program)
            build = subprocess.run(['c++', '-std=c++20','-I'+str(Path(os.environ.get('CB1_TEST_ENGINE', str(Path(__file__).resolve().parents[2] / 'CB1'))) / 'src'), str(root/'test.cpp'), '-o', str(root/'test')],
                                   capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stderr)
            run = subprocess.run([str(root/'test')], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
