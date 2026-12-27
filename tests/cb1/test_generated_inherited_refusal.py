"""Inherited generated curve refusal is session-only and rejects stale callbacks."""
import unittest
from test_native_video_source import TREE, body
from test_ai_reentry import execute

class GeneratedInheritedRefusal(unittest.TestCase):
    def test_drained_segment_requires_a_fresh_presentation_for_the_same_profile(self):
        header=(TREE/'xbmc/cores/VideoPlayer/DVDCodecs/Video/DVOutputSettings.h').read_text()

        def unit(signature):
            start=header.index(signature)
            return header[start:header.index('{',start)] + body(header,signature)

        execute('''
#include <array>
#include <cassert>
#include <cstdint>
#include <mutex>
#include <optional>
using namespace std;
struct OutputSelectors {
 array<uint64_t,24> curveChoices{};
 bool operator==(const OutputSelectors&) const = default;
};
''' + header[header.index('struct GeneratedCurveSelection'):header.index('struct DeferredGuidedCurve')] + '''
struct Switch {
 bool generatedProbation{};
 uint64_t curveId{}, profileRevision{}, previousRevision{}, generation{};
 OutputSelectors previous;
};
optional<Switch> pendingCurveSwitch;
optional<OutputSelectors> activeOutputSelectors{in_place};
enum class CurveRecipe { Unspecified, GeneratedReference };
mutex& OutputSettingsMutex(){static mutex m;return m;}
bool GeneratedSelectionCurrent(const GeneratedCurveSelection& f){return f.revision==10;}
void BeginCurveSwitch(auto...){pendingCurveSwitch.emplace();}
void ArmCurveSwitch(uint64_t){}
void ReleaseCurveSwitch(){pendingCurveSwitch.reset();}
''' + unit('inline bool GeneratedRestoreMatches(') + unit('inline void ArmGeneratedProbation(') +
            unit('inline bool BeginGeneratedProbation(') + unit('inline GeneratedPageAction RecordGeneratedPage(') +
            unit('inline bool GeneratedProbationAsync(') +
            unit('inline GeneratedVerdict FinishGeneratedProbation(') + '''
int main() {
 for (size_t circuit : {17,19}) {
  GeneratedCurveSelection frame{1,10,3,4,circuit,279,2};
  OutputSelectors previous;
  previous.curveChoices[circuit]=5;
  generatedTrial=GeneratedCurveTrial{frame,previous,7,true,true,false};
  assert(BeginGeneratedProbation(frame,false));
  assert(!pendingCurveSwitch && generatedTrial->admitted);
  assert(BeginGeneratedProbation(frame,true));
  assert(!generatedTrial->admitted && !generatedTrial->presented);
  assert(pendingCurveSwitch->generatedProbation && pendingCurveSwitch->previous==previous);
  assert(generatedTrial->previousProfileRevision==7);
  assert(FinishGeneratedProbation(frame,true)==GeneratedVerdict::Stale);
  assert(!GeneratedProbationAsync(frame) && !GeneratedProbationAsync(frame,true));
  assert(RecordGeneratedPage(frame)==GeneratedPageAction::Provisional);
  assert(GeneratedProbationAsync(frame) && !GeneratedProbationAsync(frame,true));
  assert(BeginGeneratedProbation(frame,false));
  assert(FinishGeneratedProbation(frame,true)==GeneratedVerdict::Admitted);
  assert(!pendingCurveSwitch && generatedTrial->admitted);
  assert(!GeneratedProbationAsync(frame) && GeneratedProbationAsync(frame,true));
  auto stale=frame;
  ++stale.profileRevision;
  assert(!GeneratedProbationAsync(stale,true));
  generatedTrial->restoring=true;
  assert(!GeneratedProbationAsync(frame,true));
 }
}
''')

    def test_current_selector_and_revision_are_required(self):
        header=(TREE/'xbmc/cores/VideoPlayer/DVDCodecs/Video/DVOutputSettings.h').read_text()
        mode='enum class HDR10SourceMode : int'
        hlg='enum class HLGSourceMode : int'
        selectors='struct OutputSelectors'
        window=(TREE/'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text()
        refusal='bool RefuseInheritedGeneratedCurve'
        declaration=window[window.index(refusal):window.index('{',window.index(refusal))]
        receipt='void RecordGeneratedCurvePresented(uint64_t generation, uint64_t revision)'
        execute('''
#include <array>
#include "cores/VideoPlayer/DVDCodecs/Video/DVOutputTransport.h"
#include <atomic>
#include <cassert>
#include <cstdint>
#include <mutex>
#include <optional>
#include <cstddef>
using namespace std;
struct Cache { uint64_t generation=12; uint64_t GetVideoProcessingGeneration(){return generation;} };
struct CServiceBroker { static Cache& GetDataCacheCore(){static Cache cache;return cache;} };
namespace DVBRIDGE {
''' + mode + body(header,mode)+';\n'+hlg+body(header,hlg)+''';
enum class SDRSourceMode {Native,HDR10,DolbyVision,CurveSDR=6,CurveHDR10=7};
''' + next(line for line in header.splitlines() if line.startswith('inline constexpr size_t CURVE_CIRCUIT_COUNT =')) + '''
using CurveChoices = std::array<uint64_t, CURVE_CIRCUIT_COUNT>;
struct OutputPreferences {
 CurveChoices curveChoices{};
 OutputMode output{}; OutputTransport transport{}; bool hdr10TransportFallback{}; int method{},lldvFormat{}; SDRSourceMode sdrSource{};
 HDR10SourceMode hdr10Source{},hdr10PlusSource{}; HLGSourceMode hlgSource{};
 HDR10SourceMode HLGMode() const '''+body(header,'HDR10SourceMode HLGMode() const')+
 '''
 HDR10SourceMode HDR10Mode(bool hdr10Plus) const '''+body(header,'HDR10SourceMode HDR10Mode(bool hdr10Plus) const')+'''
};
'''+selectors+body(header,selectors)+''';
std::optional<OutputSelectors> activeOutputSelectors;
uint64_t frameOutputRevision{}, generatedCurvePresentedRevision{};
std::optional<int> pendingCurveSwitch;
std::mutex& OutputSettingsMutex(){static std::mutex m;return m;}
'''+receipt+body(window,receipt)+declaration+body(window,refusal)+'''
}
int main() {
 using namespace DVBRIDGE;
 using Mode=HDR10SourceMode;
 activeOutputSelectors.emplace();
 auto& a=*activeOutputSelectors;
 a.hdr10Source=Mode::ReferenceDV; a.hdr10PlusSource=Mode::HDR10PlusDV;
 a.hlgSource=HLGSourceMode::ReferenceDV;
 a.curveChoices[17]=3; a.curveChoices[18]=8; a.curveChoices[19]=5;
 a.curveChoices[22]=12; a.curveChoices[23]=14;
 auto saved=a.curveChoices;
 frameOutputRevision=5;
 assert(!RefuseInheritedGeneratedCurve(17,11,5,3,Mode::ReferenceDV,false,false));
 assert(!RefuseInheritedGeneratedCurve(17,12,4,3,Mode::ReferenceDV,false,false));
 assert(!RefuseInheritedGeneratedCurve(17,12,5,0,Mode::ReferenceDV,false,false));
 assert(!RefuseInheritedGeneratedCurve(17,12,5,3,Mode::Native,false,false));
 pendingCurveSwitch=1;
 assert(!RefuseInheritedGeneratedCurve(17,12,5,3,Mode::ReferenceDV,false,false));
 pendingCurveSwitch.reset();
 RecordGeneratedCurvePresented(11,5);
 assert(generatedCurvePresentedRevision==0);
 RecordGeneratedCurvePresented(12,4);
 assert(generatedCurvePresentedRevision==0);
 RecordGeneratedCurvePresented(12,5);
 assert(generatedCurvePresentedRevision==5);
 assert(!RefuseInheritedGeneratedCurve(17,12,5,3,Mode::ReferenceDV,false,false));
 generatedCurvePresentedRevision=0;
 assert(a.curveChoices==saved);
 assert(RefuseInheritedGeneratedCurve(17,12,5,3,Mode::ReferenceDV,false,false));
 assert(a.curveChoices[17]==0 && a.curveChoices[18]==8 && a.curveChoices[19]==5);
 assert(!RefuseInheritedGeneratedCurve(18,12,5,8,Mode::ReferenceDV,false,true));
 frameOutputRevision=7;
 assert(RefuseInheritedGeneratedCurve(18,12,7,8,Mode::ReferenceDV,false,true));
 frameOutputRevision=8;
 assert(RefuseInheritedGeneratedCurve(19,12,8,5,Mode::HDR10PlusDV,true,false));
 assert(a.curveChoices[22]==12 && a.curveChoices[23]==14);
}
''')
        window=(TREE/'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text()
        rejection=body(window,'bool CWinSystemGbmGLESContext::RejectGeneratedDVCurve(')
        self.assertLess(rejection.index('FinishOutputCurveSwitch('),rejection.index('GeneratedCurveUnpresented('))
        self.assertLess(rejection.index('GeneratedCurveUnpresented('),rejection.index('RefuseInheritedGeneratedCurve('))
