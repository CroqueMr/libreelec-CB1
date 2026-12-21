"""Master waits for the packed GUI route without inventing a render failure."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
from test_native_video_source import TREE, body, build_geometry


class MasterStartupTests(unittest.TestCase):
    def run_entry(self, checks):
        source = (TREE / 'xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp').read_text()
        # The production entry is kept real up to the independent geometry work.
        entry = body(source, 'CDVBridgeGLES::FrameStatus CDVBridgeGLES::PrepareFrame(')
        entry = entry.split('  // Capture the proven observation key')[0] + 'linearZoom = geometry.linear_zoom; return FrameStatus::Ready;}'
        signature = 'void CDVBridgeGLES::BeginDiagnosticStream('
        begin = body(source, signature) if signature in source else '{}'
        summary = body(source, 'void CDVBridgeGLES::Summary(')
        header = (TREE/'xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.h').read_text()
        start = header.index('  using ResetDiagnosticSnapshot')
        reset_member = header[start:header.index('m_lastResetReported;',start)+len('m_lastResetReported;')]
        program = r'''
#include <cassert>
#include <cmath>
#include <cstdint>
#include <string>
#include <vector>
#include <string_view>
#include <optional>
#include <tuple>
#define FMT_HEADER_ONLY
#include <fmt/format.h>
#include "utils/DVBridgeDiagnosticState.h"
#include "dvbridge_core.h"
#include "cores/VideoSettings.h"
#include "dvbridge_policy.h"
#include "cb1_cmv40.h"
#include "cb1_master_reference.h"
#include "dvbridge_gl_frame.h"
cb1_master_el_source capturedEL{};
void dvbridge_renderer_set_reference_el_source(int,const cb1_master_el_source* el){capturedEL=*el;}
pl_chroma_location SourceChroma(int source,unsigned profile){
 assert(!source && profile==7);return PL_CHROMA_TOP_LEFT;
}
namespace DVBRIDGE {
enum class OutputMode{Disabled,Standard,HDR10,MasterReference};
struct Binding {uint64_t stream=1,picture=1,revision=1;bool Valid()const{return stream!=0;}
 bool operator==(const Binding&)const=default;};
struct OutputPreferences {uint64_t revision=1;OutputMode output=OutputMode::MasterReference;
 bool valid=true;dvbridge_mode mode=DVBRIDGE_MODE_MASTER_REFERENCE;int felUpscaling=0;
 dvbridge_policy Policy()const{return {.revision=revision,.mode=mode};}
 bool ProfileValid(int=0)const{return valid;}};
inline std::string stage;
inline std::vector<std::string> messages;
template<class...T>void ObserveDiagnostic(T...){}
inline void DiagnosticStage(const char* value){stage=value;}
inline void DiagnosticReserveProgress(){}
template<class...T>void DiagnosticLog(int,fmt::format_string<T...> f,T&&...a){
 messages.push_back(fmt::format(f,std::forward<T>(a)...));}
template<class...T>bool DiagnosticRendererCounterLog(int level,fmt::format_string<T...> f,T&&...a){
 DiagnosticLog(level,f,std::forward<T>(a)...);return true;}
}
enum {LOGINFO};
struct CDVMetadataBuffer {DVBRIDGE::Binding binding;auto Binding()const{return binding;} const void* Data()const{return this;}};
struct CDVBridgeGLES {
 bool m_playerLed{},linearZoom{};
 enum class FrameStatus{Ready,Pending,Busy,Failed,Reused,Unsupported};
 struct Layer {ESCALINGMETHOD scalingMethod=VS_SCALINGMETHOD_LINEAR;
 DVBRIDGE::Binding binding;double pts=1;bool sdrInput=false;struct {int profile=7;}sourceInfo;
 dvbridge_gl_layout layout=DVBRIDGE_P010;int originalELWidth=1920,originalELHeight=1080,chromaLocation=0;};
 struct Context {bool bad=false;bool Quarantined()const{return bad;}
 bool AsyncPreparation(uint64_t)const{return true;}}context;
 Context* m_context=&context;int m_renderer=1;
 struct {bool asyncEligible=false;}m_submission;
 bool m_asyncEligible=true,m_firstFrame=false,m_fallback=false,m_advanced=false;
 uint64_t m_diagnosticStream=0,m_prepares=5,m_directFrames=5,m_presentations=4,
 m_failedPresentations=1,m_lastSummary=10,m_lastReported=5,m_rawELImports=3,m_rawELHits=7;
 uint64_t m_lastPresentedSourcePicture=13,m_nonadvancingSource=2,m_sourceGaps=7;
 DVBRIDGE::DiagnosticFailures m_failures;
 RESET_MEMBER
 DVBRIDGE::Binding m_pendingBinding;DVBRIDGE::OutputPreferences m_requested;
 dvbridge_mode m_effectiveMode=DVBRIDGE_MODE_MASTER_REFERENCE;
 DVBRIDGE::DiagnosticInterval m_hdr10plusDiagnostics;
 DVBRIDGE::DiagnosticFrames m_hdr10plusAnalyzed,m_hdr10plusGenerated,m_hdr10plusAccepted;
 uint64_t m_hdr10plusSubmits{};std::array<double,4> m_hdr10plusLight{};
 int errors=0,summaries=0;
 bool Failure(const char* stage){++errors;m_failures.Record(1,stage);return false;}
 void Summary(const char* event){++summaries; SUMMARY }
 void BeginDiagnosticStream(uint64_t stream) BEGIN
 static auto OutputScalingMethod(const Layer& layer, const dvbridge_geometry&)
 { return std::pair{layer.scalingMethod,VS_SCALINGMETHOD_MAX}; }
 FrameStatus PrepareFrame(const Layer& base,const Layer* enhancement,
 const CDVMetadataBuffer& metadata,dvbridge_geometry geometry,
 const DVBRIDGE::OutputPreferences& preferences,bool allowPacked,
 const dvbridge_policy* selected,bool allowAsync,const void* curve=nullptr) ENTRY
};
int main(){
 for(auto modeUnderTest:{DVBRIDGE_MODE_MASTER_REFERENCE,DVBRIDGE_MODE_REFERENCE_COMPACT}){
 DVBRIDGE::messages.clear();DVBRIDGE::stage.clear();
 CDVBridgeGLES renderer;CDVBridgeGLES::Layer layer;CDVMetadataBuffer metadata;
 DVBRIDGE::OutputPreferences preferences;preferences.mode=modeUnderTest;
 CHECKS
 }
}
'''.replace('BEGIN', begin).replace('ENTRY', entry).replace('CHECKS', checks).replace('SUMMARY',summary).replace('RESET_MEMBER',reset_member)
        repo = Path(__file__).resolve().parents[2]
        engine = Path(os.environ.get('CB1_TEST_ENGINE', str(repo/'CB1')))
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            code, binary = root / 'check.cpp', root / 'check'
            code.write_text(program)
            built = subprocess.run(['c++', '-std=c++20', '-fsanitize=address,undefined',
                '-I'+str(TREE/'xbmc'), '-I'+str(engine/'src'), str(code),
                build_geometry(root, engine/'src'), '-o', str(binary)],
                capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            result = subprocess.run([str(binary)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_master_retries_gui_readiness_but_rejects_invalid_sources(self):
        # Returning Failed or entering render work before the GUI is ready is the bug.
        self.run_entry(r'''
 using Status=CDVBridgeGLES::FrameStatus;
 assert(renderer.PrepareFrame(layer,nullptr,metadata,{},preferences,false,nullptr,true)==Status::Busy);
 assert(renderer.errors==0 && DVBRIDGE::stage=="master-await-overlay");
 assert(renderer.PrepareFrame(layer,nullptr,metadata,{},preferences,true,nullptr,true)==Status::Ready);
 for(auto mode:{DVBRIDGE_MODE_STANDARD,DVBRIDGE_MODE_HDR10_BASIC,DVBRIDGE_MODE_HDR10_EXPERT}){
  preferences.mode=mode;
  assert(renderer.PrepareFrame(layer,nullptr,metadata,{},preferences,false,nullptr,true)==Status::Ready);
 }
 preferences.mode=modeUnderTest;metadata.binding.picture=2;
 assert(renderer.PrepareFrame(layer,nullptr,metadata,{},preferences,false,nullptr,true)==Status::Failed);
 assert(renderer.errors==1);
 metadata.binding=layer.binding;renderer.context.bad=true;
 assert(renderer.PrepareFrame(layer,nullptr,metadata,{},preferences,false,nullptr,true)==Status::Failed);
 assert(renderer.errors==2);
''')

    def test_linear_zoom_needs_native_crop_and_no_curve(self):
        self.run_entry(r'''
 dvbridge_geometry g{3840,2160,0,0,3840,2160,3840,2160};
 auto prepare=[&](const void* curve=nullptr){
  assert(renderer.PrepareFrame(layer,nullptr,metadata,g,preferences,true,nullptr,true,curve)
         ==CDVBridgeGLES::FrameStatus::Ready);
  return renderer.linearZoom;
 };
 g.full_source_zoom=true;
 assert(!prepare());
 g.crop[0]=480;g.crop[1]=270;g.crop[2]=3360;g.crop[3]=1890;
 assert(prepare());
 assert(!prepare(&g));
 layer.scalingMethod=VS_SCALINGMETHOD_LANCZOS3;
 assert(!prepare());
 layer.scalingMethod=VS_SCALINGMETHOD_LINEAR;
 g.full_source_zoom=false;
 assert(!prepare());
 g.full_source_zoom=true;g.target_width=g.width=1920;
 assert(!prepare());
''')

    def test_compact_reference_passes_el_filter_and_native_geometry(self):
        self.run_entry(r'''
 using Status=CDVBridgeGLES::FrameStatus;
 auto el=layer;
 for(auto filter:{PL_CB1_DOVI_EL_BILINEAR,PL_CB1_DOVI_EL_MASTER,PL_CB1_DOVI_EL_PREFILTERED}){
  preferences.felUpscaling=filter==PL_CB1_DOVI_EL_MASTER?2:0;
  el.layout=filter==PL_CB1_DOVI_EL_PREFILTERED?DVBRIDGE_Y416:DVBRIDGE_P010;
  assert(renderer.PrepareFrame(layer,&el,metadata,{},preferences,true,nullptr,true)==Status::Ready);
  if(modeUnderTest==DVBRIDGE_MODE_REFERENCE_COMPACT)
   assert(capturedEL.filter==filter && capturedEL.native_width==1920 && capturedEL.native_height==1080 && capturedEL.native_phase);
  else
   assert(capturedEL.filter==PL_CB1_DOVI_EL_MASTER && !capturedEL.native_width && !capturedEL.native_height && !capturedEL.native_phase);
 }
 assert(renderer.PrepareFrame(layer,nullptr,metadata,{},preferences,true,nullptr,true)==Status::Ready);
 assert(!capturedEL.native_width && !capturedEL.native_height && !capturedEL.native_phase);
''')

    def test_counters_belong_to_a_file_not_a_seek_or_policy_change(self):
        self.run_entry(r'''
 assert(renderer.PrepareFrame(layer,nullptr,metadata,{},preferences,true,nullptr,true)==CDVBridgeGLES::FrameStatus::Ready);
 assert(renderer.m_diagnosticStream==1 && renderer.m_prepares==0 && renderer.m_failures.Count()==0);
 renderer.m_prepares=3;renderer.m_presentations=2;renderer.m_failures.Record(1,"real-error");
 ++layer.binding.revision;metadata.binding=layer.binding;++preferences.revision;
 renderer.PrepareFrame(layer,nullptr,metadata,{},preferences,true,nullptr,true);
 assert(renderer.m_prepares==3 && renderer.m_failures.Count()==1 && renderer.summaries==0);
 ++layer.binding.stream;metadata.binding=layer.binding;
 renderer.PrepareFrame(layer,nullptr,metadata,{},preferences,true,nullptr,true);
 assert(renderer.summaries==1 && renderer.m_diagnosticStream==2);
 assert(renderer.m_prepares==0 && renderer.m_directFrames==0 && renderer.m_presentations==0);
 assert(renderer.m_failedPresentations==0 && renderer.m_failures.Count()==0 && renderer.m_firstFrame);
 assert(renderer.m_rawELImports==0 && renderer.m_rawELHits==0);
 assert(renderer.m_lastPresentedSourcePicture==0 && renderer.m_nonadvancingSource==0 && renderer.m_sourceGaps==0);
''')

    def test_previous_file_summary_identifies_its_counter_owner(self):
        self.run_entry(r'''
 renderer.PrepareFrame(layer,nullptr,metadata,{},preferences,true,nullptr,true);
 renderer.m_prepares=3;renderer.m_presentations=2;
 ++layer.binding.stream;metadata.binding=layer.binding;
 renderer.PrepareFrame(layer,nullptr,metadata,{},preferences,true,nullptr,true);
 assert(DVBRIDGE::messages.size()==1);
 assert(DVBRIDGE::messages.back().find("counter_stream=1")!=std::string::npos);
 assert(DVBRIDGE::messages.back().find("prepared=3")!=std::string::npos);
''')

    def test_first_bad_metadata_is_counted_after_a_valid_retry(self):
        self.run_entry(r'''
 renderer.PrepareFrame(layer,nullptr,metadata,{},preferences,true,nullptr,true);
 ++layer.binding.stream; // Metadata still belongs to the previous file.
 assert(renderer.PrepareFrame(layer,nullptr,metadata,{},preferences,true,nullptr,true)==CDVBridgeGLES::FrameStatus::Failed);
 assert(renderer.m_diagnosticStream==2 && renderer.m_failures.Count()==1);
 metadata.binding=layer.binding;
 assert(renderer.PrepareFrame(layer,nullptr,metadata,{},preferences,true,nullptr,true)==CDVBridgeGLES::FrameStatus::Ready);
 assert(renderer.m_failures.Count()==1);
''')


if __name__ == '__main__':
    unittest.main()
