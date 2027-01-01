"""Persistent HDR10/HDR10+ choices survive alternating sources and fallback."""
from pathlib import Path
import os
import re
import shlex
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from test_native_video_source import TREE, body, player_led_selector


class SourcePreferencesTests(unittest.TestCase):
    def test_settings_offer_independent_source_appropriate_choices(self):
        settings = ET.parse(TREE / 'system/settings/settings.xml')
        plain = settings.find(".//setting[@id='dvbridge.hdr10source']")
        sdr = settings.find(".//setting[@id='dvbridge.sdrsource']")
        plus = settings.find(".//setting[@id='dvbridge.hdr10plussource']")
        self.assertIsNotNone(plus, 'HDR10+ requires its own saved preference')
        self.assertEqual([x.text for x in plain.findall('constraints/options/option')], ['1','2','0','4','9'])
        self.assertEqual([x.text for x in plus.findall('constraints/options/option')], ['3','5','0','4','10'])
        self.assertEqual({x.text: x.get('label') for x in sdr.findall('constraints/options/option')},
                         {'0': '42656', '2': '40867', '7': '42629', '8': '43845'})
        self.assertEqual(plain.findtext('default'), '0')
        self.assertEqual(plus.findtext('default'), '0')

    def test_paired_snapshots_preserve_defaults_and_independent_live_choices(self):
        header = (TREE / 'xbmc/cores/VideoPlayer/DVDCodecs/Video/DVOutputSettings.h').read_text()
        header = '\n'.join(line for line in header.splitlines() if not line.startswith('#include'))
        selector = body((TREE / 'xbmc/cores/VideoPlayer/DVDCodecs/Video/DVOutputSelection.h').read_text(),
                        'inline OutputSelection SelectOutput(')
        source=(TREE/'xbmc/dialogs/DVPlaybackModes.cpp').read_text()
        menu = body(source, 'bool CDVPlaybackModes::ShowMenu(')
        signature = 'CurveSource CurveSourceFor(StreamHdrType source)'
        definitions = 'using CB1::ToneCurves::CurveCircuit; using CB1::ToneCurves::CurveSource;\n' + signature + " " + body(source, signature)
        for helper in ('bool AdaptiveParent(CurveCircuit circuit)', 'bool PresetOnly(CurveCircuit circuit)'):
            definitions += '\n' + helper + ' ' + body(source, helper)
        choices = menu[menu.index('  const auto nativeSource='):
                       menu.index('  const auto choiceSetting=')]
        apply = body(menu, "auto applyChoice =")
        selection = apply[:apply.index('      const auto currentSource =')].lstrip('{')
        # This fixture uses a configured display. The menu test covers the keypad.
        selection += apply[apply.index('      int method = choice.method;'):
                           apply.index('      if (settingsMenu && circuit == CurveCircuit::DvToHdr10Calibrated')]
        writes = apply[apply.index('      bool reprime = false;'):apply.index('      if (settingsMenu) settings->Save();')]
        shared = source[source.index('bool ApplyLivePlaybackChoice('):source.index('void ReprimePlaybackChoice()')]
        program = r'''
#include <array>
#include <atomic>
#include <bit>
#include <cmath>
#include <cstdint>
#include <memory>
#include <mutex>
#include <optional>
#include <map>
#include <string>
#include <cassert>
#define HAVE_DVBRIDGE
#define CB1_HAS_HDR10_AI
#include "cores/VideoPlayer/CB1LegacyCircuits.h"
#include "utils/SDROutputGamut.h"
#include "dvbridge_policy.h"
#include "cb1_cmv40.h"
#include "cores/VideoPlayer/DVDCodecs/Video/DVPlaybackInfo.h"
#include "cores/VideoPlayer/CB1ToneCurveChoices.h"
#include "cores/VideoPlayer/CB1ToneCurveRoute.h"
#include "dialogs/DVPlaybackCurveMenu.h"
struct Settings {
 std::map<std::string,int> ints;
 int GetInt(const char* id){return ints[id];}
 double GetNumber(const char* id){return std::string_view(id)=="dvbridge.displaytargetblack"?0:2000;}
 bool GetBool(const char* id){return ints[id];}
 bool SetInt(const char* id,int value){ints[id]=value;return true;}
};
auto stored=std::make_shared<Settings>();
struct Component {auto GetSettings(){return stored;}} component;
struct Cache {uint64_t GetVideoProcessingGeneration()const{return 1;}};
struct CServiceBroker {static auto GetSettingsComponent(){return &component;}static Cache& GetDataCacheCore(){static Cache c;return c;}};
namespace DVBRIDGE {uint64_t NextRevision(){static uint64_t id=1;return ++id;}}
#include "cores/VideoPlayer/CB1StudioLiveEdit.h"
HEADER
namespace DVBRIDGE {
enum class OutputRoute {Vanilla,NativeDV,HDR10,SDR, PlayerLed};
struct OutputSelection {OutputRoute route{};dvbridge_policy policy{};OutputReason reason{};int lldvFormat{};uint64_t lldvEdidGeneration{};unsigned lldvRgbScanoutBits{8};};
PLAYER_LED_SELECTOR
OutputSelection SelectSDRExpansionOutput(const OutputPreferences& preferences,const OutputCapabilities& caps) EXPANSION
OutputSelection SelectOutput(const OutputPreferences& preferences,const OutputCapabilities& caps) SELECTOR
struct StreamTelemetry {struct Snapshot {struct {OutputCapabilities capabilities;} transaction;
 uint64_t informationGeneration; unsigned profile; bool el;};
 static inline Snapshot current; static Snapshot Read(){return current;}};
}
enum class StreamHdrType {HDR_TYPE_HDR10,HDR_TYPE_HDR10PLUS,HDR_TYPE_DOLBYVISION,HDR_TYPE_NONE,HDR_TYPE_HLG};
SOURCE_FOR
struct CurveReference {uint64_t id{},revision{};bool adaptive{};};
struct LldvMenuChoice {int preference{};uint32_t connector{};uint64_t edid{};unsigned transportBit{};};
namespace CB1::Processing {struct ProfileTarget {DVBRIDGE::LldvTransport transport;};}
LIVE_CHOICE_FUNCTIONS
bool choose(StreamHdrType type,int selected,bool settingsMenu=false){
 auto settings=stored;auto SourceType=[&]{return type;};auto PlayingSDR=[&]{return type==StreamHdrType::HDR_TYPE_NONE;};
 CHOICES
 assert(selected>=0 && selected<count);(void)source;
 const auto& choice=choices[selected];
 [[maybe_unused]] int failureLabel=42627; [[maybe_unused]] bool cancelled=false;
 constexpr uint64_t generation=1, playbackSerial=7;
 using CB1::ToneCurves::CurveCircuit;
 const std::optional<CurveCircuit> circuit;
 const struct { uint64_t GetVideoProcessingGeneration()const{return 1;} } cache;
 const std::optional<CurveReference> curve;
 const std::optional<LldvMenuChoice> lldvFormat;
 const CB1::Processing::ProfileTarget selectedTarget{};
 SELECTION
 WRITES
 return true;
}
int main(){
 using namespace DVBRIDGE;
 {
  using namespace CB1::ToneCurves;
  activeOutputSelectors=OutputSelectors{};
  const auto choices=PlaybackChoices(CurveSource::Dv, true);
  const auto master=choices.front();
  assert(master.circuit==CurveCircuit::DvToDvMaster);
  auto& stream=StreamTelemetry::current;
  const auto switchFromDefault=[&](uint64_t generation, unsigned profile, bool el, unsigned test=0) {
   activeOutputSelectors->output=OutputMode::Disabled;
   stream.informationGeneration=generation;
   stream.profile=profile;
   stream.el=el;
   bool reprime=false;
   assert(ApplyLivePlaybackChoice(StreamHdrType::HDR_TYPE_DOLBYVISION,1,7,master,master.circuit,
                                  master.output,false,{},{},{},reprime));
   const auto revision=FrameOutputSettings().revision;
   assert(reprime==(generation==1 && profile==7 && el));
   assert(DVEnhancementReprimeRevision(1)==(reprime ? revision : 0));
   assert(!DVEnhancementReprimeRevision(2));
   assert(!RefuseDVEnhancementReprime(2));
   if (reprime) {
    assert(!choose(StreamHdrType::HDR_TYPE_DOLBYVISION,1));
    assert(DVEnhancementReprimeRevision(1)==revision);
   }
   const auto now=std::chrono::steady_clock::now();
   if (!reprime) {
    assert(!ClaimDVEnhancementSeek(7,1,true,now));
    assert(FinishCurveSwitch(2,revision,false));
   } else if (test==1) assert(!ClaimDVEnhancementSeek(8,1,true,now)); // next movie
   else if (test==2) assert(!ClaimDVEnhancementSeek(7,1,false,now)); // menu or no seek
   else if (test==3) assert(!ClaimDVEnhancementSeek(7,3,true,now)); // superseded seek
   else {
    assert(ClaimDVEnhancementSeek(7,1,true,now)==revision);
    assert(!ClaimDVEnhancementSeek(7,1,true,now)); // no repeated seek while waiting for flush
    assert(!ClaimDVEnhancementSeek(7,2,true,now)); // awaiting renderer receipt
    if (test==4) assert(!ClaimDVEnhancementSeek(7,2,true,now+std::chrono::seconds(9)));
    else assert(RefuseDVEnhancementReprime(1));
   }
   assert(FrameOutputSettings().output==OutputMode::Disabled);
   assert(!DVEnhancementReprimeRevision(1));
  };
  for(unsigned test=0;test<=4;++test) switchFromDefault(1,7,true,test);
  switchFromDefault(1,7,false);
  switchFromDefault(1,8,true);
  switchFromDefault(2,7,true);
  activeOutputSelectors.reset();
 }

 stored->ints["dvbridge.legacycircuits"]=1;
 stored->ints["dvbridge.sdrsource"]=6;
 stored->ints["dvbridge.hdr10source"]=1;
 stored->ints["dvbridge.hdr10plussource"]=3;
 stored->ints["dvbridge.outputmode"]=1;
 stored->ints["dvbridge.hdr10method"]=1;
 stored->ints["dvbridge.tvgamut"]=2;
 stored->ints["dvbridge.displaytargetgamut"]=2;
 assert(ResolveFixedTonePeak(1000,4000).nits==4000);
 assert(ResolveFixedTonePeak(1000,4000).AnalyzerReference(false)==4000);
 assert(ResolveFixedTonePeak(1000,4000).AnalyzerReference(true)==100);
 assert(ResolveFixedTonePeak(1600,0).AnalyzerReference(false)==0);
 assert(ResolveFixedTonePeak(0,0).AnalyzerReference(false)==0);
 assert(ResolveFixedTonePeak(1000,4000).source==FixedTonePeak::Source::Mastering);
 assert(ResolveFixedTonePeak(1600,0).nits==1600);
 assert(ResolveFixedTonePeak(0,0).nits==10000);
 assert(ResolveFixedTonePeak(20000,4000).nits==4000);
 assert(ResolveFixedTonePeak(0,0).source==FixedTonePeak::Source::Fallback);
 assert(ResolveFixedTonePeak(0,0.5).source==FixedTonePeak::Source::Fallback);
 auto initial=FrameOutputSettings();
 assert(initial.hdr10Source==HDR10SourceMode::ReferenceDV);
 assert(initial.sdrSource==SDRSourceMode::Native);
 assert(initial.hdr10PlusSource==HDR10SourceMode::HDR10PlusDV);
 for(int i=0;i<10;++i){
  auto plus=FrameOutputSettings(true),plain=FrameOutputSettings();
  assert(plus.hdr10Source==HDR10SourceMode::HDR10PlusDV);
  assert(plain.hdr10Source==HDR10SourceMode::ReferenceDV);
  assert(plus.revision==initial.revision && plain.revision==initial.revision);
 }
 assert(hdr10PlaybackMode.load()==HDR10SourceMode::ReferenceDV);
 assert(hdr10PlusPlaybackMode.load()==HDR10SourceMode::HDR10PlusDV);
 OutputCapabilities caps;caps.sourceKnown=caps.isHDR10=caps.processingKnown=caps.nativeDV=true;
 for(auto& mode:caps.processing)mode={true,OutputReason::None};
 assert(SelectOutput(initial,caps).route==OutputRoute::NativeDV);
 assert(SelectOutput(initial,caps).policy.mode==DVBRIDGE_MODE_STANDARD);
 caps.hdr10PlusSource=true;caps.isHDR10Plus=true;
 assert(SelectOutput(initial,caps).route==OutputRoute::NativeDV);
 caps.nativeDV=false;
 assert(SelectOutput(initial,caps).route==OutputRoute::Vanilla);
 assert(stored->ints["dvbridge.hdr10source"]==1 && stored->ints["dvbridge.hdr10plussource"]==3);
 assert(FrameOutputSettings(true).hdr10Source==HDR10SourceMode::HDR10PlusDV);
 caps.nativeDV=true;caps.isHDR10Plus=false;
 assert(SelectOutput(initial,caps).reason==OutputReason::SourceIneligible);
 assert(FrameOutputSettings(true).hdr10Source==HDR10SourceMode::HDR10PlusDV);
 caps.isHDR10Plus=true;assert(SelectOutput(FrameOutputSettings(),caps).route==OutputRoute::NativeDV);
 stored->ints["dvbridge.hdr10plussource"]=5;
 auto nativePlus=FrameOutputSettings();
 assert(nativePlus.hdr10Source==HDR10SourceMode::ReferenceDV);
 assert(nativePlus.hdr10PlusSource==HDR10SourceMode::HDR10PlusPassthrough);
 assert(nativePlus.HDR10Mode(true)==HDR10SourceMode::Native);
 assert(SelectOutput(nativePlus,caps).route==OutputRoute::Vanilla);
 auto passthrough=FrameOutputSettings(true);
 assert(passthrough.hdr10Source==HDR10SourceMode::Native && passthrough.revision==nativePlus.revision);
 assert(hdr10PlusPlaybackMode.load()==HDR10SourceMode::HDR10PlusPassthrough);
 stored->ints["dvbridge.hdr10plussource"]=0;
 caps.hdr10PlusSource=caps.isHDR10Plus=false;
 assert(SelectOutput(nativePlus,caps).route==OutputRoute::NativeDV);
 stored->ints["dvbridge.hdr10source"]=2;
 assert(FrameOutputSettings().hdr10Source==HDR10SourceMode::EnhancedDV);
 assert(FrameOutputSettings(true).hdr10Source==HDR10SourceMode::Native);
 caps.isDV=true;caps.isHDR10=false;caps.hdr10=true;
 auto dv=FrameOutputSettings();
 assert(dv.output==OutputMode::HDR10 && dv.method==1);
 assert(SelectOutput(dv,caps).policy.mode==DVBRIDGE_MODE_HDR10_EXPERT);
 caps.hdr10=false;
 assert(SelectOutput(dv,caps).route==OutputRoute::Vanilla);
 assert(FrameOutputSettings().output==OutputMode::HDR10 && FrameOutputSettings().method==1);
 caps.hdr10=true;
 assert(SelectOutput(FrameOutputSettings(),caps).policy.mode==DVBRIDGE_MODE_HDR10_EXPERT);
 assert(stored->ints["dvbridge.outputmode"]==1 && stored->ints["dvbridge.hdr10method"]==1);
 // Exercise actual live writes: stored defaults stay independent for every family.
 assert(choose(StreamHdrType::HDR_TYPE_DOLBYVISION,5));
 assert(choose(StreamHdrType::HDR_TYPE_HDR10PLUS,0));
 assert(choose(StreamHdrType::HDR_TYPE_HDR10,1));
 assert(FrameOutputSettings().output==OutputMode::HDR10 && FrameOutputSettings().method==1);
 assert(FrameOutputSettings().hdr10Source==HDR10SourceMode::EnhancedDV);
 assert(FrameOutputSettings(true).hdr10Source==HDR10SourceMode::HDR10PlusDV);
 assert(choose(StreamHdrType::HDR_TYPE_HDR10PLUS,1));
 assert(FrameOutputSettings(true).hdr10Source==HDR10SourceMode::Native);
 assert(hdr10PlusPlaybackMode.load()==HDR10SourceMode::HDR10PlusPassthrough);
 assert(FrameOutputSettings().hdr10Source==HDR10SourceMode::EnhancedDV);
 assert(choose(StreamHdrType::HDR_TYPE_DOLBYVISION,0));
 assert(stored->ints["dvbridge.outputmode"]==1 && stored->ints["dvbridge.hdr10method"]==1);
 assert(stored->ints["dvbridge.hdr10source"]==2 && stored->ints["dvbridge.hdr10plussource"]==0);
 assert(FrameOutputSettings().output==OutputMode::MasterReference);
 assert(FrameOutputSettings().hdr10Source==HDR10SourceMode::EnhancedDV);
 assert(SelectOutput(FrameOutputSettings(),caps).policy.mode==DVBRIDGE_MODE_MASTER_REFERENCE);
 assert(choose(StreamHdrType::HDR_TYPE_DOLBYVISION,1));
 assert(SelectOutput(FrameOutputSettings(),caps).policy.mode==DVBRIDGE_MODE_REFERENCE_COMPACT);
 assert(stored->ints["dvbridge.outputmode"]==1 && stored->ints["dvbridge.hdr10method"]==1);
 assert(choose(StreamHdrType::HDR_TYPE_DOLBYVISION,0));
 // Settings edit the next-file default, preserving this file's live Master choice.
 assert(choose(StreamHdrType::HDR_TYPE_NONE,5,true));
 assert(FrameOutputSettings().output==OutputMode::MasterReference);
 assert(choose(StreamHdrType::HDR_TYPE_HDR10PLUS,6,true));
 assert(FrameOutputSettings().output==OutputMode::MasterReference);
 SelectOutputSettings();
 assert(FrameOutputSettings().output==OutputMode::HDR10 && FrameOutputSettings().method==2);
 // Each family can use the ordinary renderer, with HDR10+ HDMI metadata selected separately.
 assert(choose(StreamHdrType::HDR_TYPE_DOLBYVISION,3));
 caps.isDV=true;caps.isHDR10=false;
 assert(SelectOutput(FrameOutputSettings(),caps).route==OutputRoute::Vanilla);
 assert(choose(StreamHdrType::HDR_TYPE_HDR10,2));
 caps.isDV=false;caps.isHDR10=true;caps.hdr10PlusSource=caps.isHDR10Plus=false;
 assert(SelectOutput(FrameOutputSettings(),caps).route==OutputRoute::Vanilla);
 assert(choose(StreamHdrType::HDR_TYPE_HDR10PLUS,1));
 caps.hdr10PlusSource=caps.isHDR10Plus=true;
 assert(SelectOutput(FrameOutputSettings(true),caps).route==OutputRoute::Vanilla);
 assert(hdr10PlusPlaybackMode.load()==HDR10SourceMode::HDR10PlusPassthrough);
 assert(choose(StreamHdrType::HDR_TYPE_HDR10PLUS,2));
 assert(SelectOutput(FrameOutputSettings(true),caps).route==OutputRoute::Vanilla);
 assert(hdr10PlusPlaybackMode.load()==HDR10SourceMode::Native);
 // SDR has its own saved source selector, independent of HDR/DV preferences.
 stored->ints["dvbridge.sdrsource"]=0;
 activeOutputSelectors.reset();
 auto sdrDefault=FrameOutputSettings();
 assert(sdrDefault.sdrSource==SDRSourceMode::Native);
 stored->ints["dvbridge.sdrsource"]=6;
 assert(ReadDefaultOutputSelectors().sdrSource==SDRSourceMode::Native);
 stored->ints["dvbridge.sdrsource"]=0;
 OutputCapabilities sdrCaps;
 sdrCaps.sourceKnown=sdrCaps.isSDR=sdrCaps.processingKnown=sdrCaps.nativeDV=sdrCaps.hdr10=true;
 sdrCaps.sdrExpansion={ModeAdmission{true,OutputReason::None},ModeAdmission{true,OutputReason::None}};
 auto menuReason=[](OutputCapabilities caps,OutputPreferences preferences,bool sdrMenu,int value){
  struct {int value;} options[]={{value}};
  auto reason=OutputReason::None;
  for (auto& option : options) {
    SDR_MENU
  }
  return reason;
 };
 OutputCapabilities menuCaps=sdrCaps;
 menuCaps.sourceKnown=menuCaps.isSDR=false;
 assert(menuReason(menuCaps,sdrDefault,true,0)==OutputReason::None);
 assert(menuReason(menuCaps,sdrDefault,true,1)==OutputReason::ProcessingPending);
 menuCaps.sourceKnown=true;
 assert(menuReason(menuCaps,sdrDefault,true,1)==OutputReason::SourceIneligible);
 assert(menuReason(sdrCaps,sdrDefault,true,1)==OutputReason::None);

 assert(SelectOutput(sdrDefault,sdrCaps).route==OutputRoute::Vanilla);
 auto custom=sdrDefault;
 custom.sdrSource=SDRSourceMode::CurveHDR10;
 assert(SelectSDRExpansionOutput(custom,sdrCaps).reason==OutputReason::NoGPUProcessing);
 activeOutputSelectors=ReadDefaultOutputSelectors();
 const auto sdrSlot=static_cast<size_t>(CB1::ToneCurves::CurveCircuit::SdrDefault);
 assert(NativeSDRFramePreferences(sdrSlot)->revision==sdrDefault.revision);
 activeOutputSelectors->curveChoices[0]=9; // Different circuit must not affect raw SDR.
 assert(NativeSDRFramePreferences(sdrSlot));
 activeOutputSelectors->curveChoices[sdrSlot]=7;
 assert(!NativeSDRFramePreferences(sdrSlot));
 activeOutputSelectors->curveChoices[sdrSlot]=7;
 const auto on=FrameOutputSettings();
 assert(on.curveChoices[sdrSlot]==7);
 const auto expansionHdr=static_cast<size_t>(CB1::ToneCurves::CurveCircuit::SdrExpansionHdr10);
 const auto expansionDv=static_cast<size_t>(CB1::ToneCurves::CurveCircuit::SdrExpansionDv);
 activeOutputSelectors->curveChoices[expansionHdr]=13;
 activeOutputSelectors->curveChoices[expansionDv]=14;
 SetProcessingTweaksEnabled(false);
 auto off=FrameOutputSettings();
 assert(!off.processingTweaks && !off.curveChoices[sdrSlot] && off.revision!=on.revision);
 assert(activeOutputSelectors->curveChoices[sdrSlot]==7 && NativeSDRFramePreferences(sdrSlot));
 assert(!off.curveChoices[expansionHdr] && !off.curveChoices[expansionDv]);
 assert(activeOutputSelectors->curveChoices[expansionHdr]==13 && activeOutputSelectors->curveChoices[expansionDv]==14);
 assert(EffectiveProcessingValue(2.0f,1.0f)==1.0f);
 activeOutputSelectors->curveChoices[sdrSlot]=8; // Edited while bypassed, never mutate stored association.
 assert(!FrameOutputSettings().curveChoices[sdrSlot]);
 SetProcessingTweaksEnabled(true);
 auto restored=FrameOutputSettings();
 assert(restored.processingTweaks && restored.curveChoices[sdrSlot]==8 && restored.revision!=off.revision);
 assert(restored.curveChoices[expansionHdr]==13 && restored.curveChoices[expansionDv]==14);
 assert(EffectiveProcessingValue(2.0f,1.0f)==2.0f);
 activeOutputSelectors->curveChoices={};
 StreamTelemetry::current.transaction.capabilities=sdrCaps;
 assert(choose(StreamHdrType::HDR_TYPE_NONE,2));
 auto hdr=FrameOutputSettings();
 assert(hdr.sdrSource==SDRSourceMode::CurveHDR10 && stored->ints["dvbridge.sdrsource"]==0);
 assert(CB1::ToneCurves::SelectCurveRoute(int(hdr.sdrSource),false,false,true,true,true).output==
        CB1::ToneCurves::Output::HDR10);
 assert(!CB1::ToneCurves::ConfirmCurveHDR10(8,true));
 assert(CB1::ToneCurves::ConfirmCurveHDR10(10,true));
 assert(CB1::ToneCurves::ConfirmCurveHDR10(8,true,true));
 assert(!CB1::ToneCurves::ConfirmCurveHDR10(8,false,true));
 assert(!CB1::ToneCurves::ConfirmCurveHDR10(6,true,true));
 assert(choose(StreamHdrType::HDR_TYPE_NONE,1));
 auto dvExpanded=FrameOutputSettings();
 assert(dvExpanded.sdrSource==SDRSourceMode::DolbyVision);
 assert(SelectOutput(dvExpanded,sdrCaps).route==OutputRoute::NativeDV);
 sdrCaps.nativeDV=false;
 assert(SelectOutput(dvExpanded,sdrCaps).reason==OutputReason::NoDVTransport);
 sdrCaps.nativeDV=true;sdrCaps.processingKnown=false;
 assert(SelectOutput(dvExpanded,sdrCaps).reason==OutputReason::ProcessingPending);
 sdrCaps.processingKnown=true;sdrCaps.sdrExpansion[1]={false,OutputReason::NoGPUProcessing};
 assert(SelectOutput(dvExpanded,sdrCaps).reason==OutputReason::NoGPUProcessing);
 sdrCaps.isSDR=false;
 assert(SelectOutput(dvExpanded,sdrCaps).route==OutputRoute::Vanilla);
 activeOutputSelectors.reset();
 assert(FrameOutputSettings().sdrSource==SDRSourceMode::Native);
 SelectOutputSettings();
 const auto token=fixedTonePeakToken.load();
 assert(token);
 for (int i=0;i<32;++i) CaptureFixedTonePeak(token,0,0);
 assert(FrameOutputSettings().fixedTonePeak.nits==10000);
 CaptureFixedTonePeak(token,1200,0);
 assert(FrameOutputSettings().fixedTonePeak.nits==1200);
 const auto previousSelectors=*activeOutputSelectors;
 for (int i=0;i<32;++i) CaptureFixedTonePeak(token,1500,0);
 assert(FrameOutputSettings().fixedTonePeak.nits==1200);
 CaptureFixedTonePeak(token,1200,4000);
 assert(FrameOutputSettings().fixedTonePeak.nits==4000);
 activeOutputSelectors=previousSelectors;
 assert(FrameOutputSettings().fixedTonePeak.nits==4000);
 CaptureFixedTonePeak(token,600,1600);
 assert(FrameOutputSettings().fixedTonePeak.nits==4000);
 SelectOutputSettings(true,true,{},{},{},{},true);
 CaptureFixedTonePeak(token,600,1600);
 assert(FrameOutputSettings().fixedTonePeak.nits==4000);
 SelectOutputSettings();
 const auto nextToken=fixedTonePeakToken.load();
 assert(nextToken && nextToken!=token);
 CaptureFixedTonePeak(token,0,4000);
 assert(FrameOutputSettings().fixedTonePeak.nits==10000);
 CaptureFixedTonePeak(nextToken,0,2000);
 assert(FrameOutputSettings().fixedTonePeak.nits==2000);

 // Resolving the first picture's peak is part of opening the file.
 stored->ints["dvbridge.hdr10source"]=1;
 stored->ints["dvbridge.hdr10plussource"]=3;
 for(size_t circuit:{17,19}){
  CurveChoices choices{};
  choices[circuit]=279;
  for(int change=0;change<=4;++change){
   SelectOutputSettings(true,true,choices);
   const auto before=FrameOutputSettings().revision;
   const auto source=fixedTonePeakToken.load();
   auto frame=GeneratedCurveSelection{1,before,7,9,circuit,279,3};
   if(change==1)++hdr10Reselection;
   if(change==2)activeOutputSelectors->curveChoices[circuit]=280;
   if(change==3)assert(RecordGeneratedPage(frame)==GeneratedPageAction::Observed);
   if(change==4)assert(BeginGeneratedProbation(frame,false));
   CaptureFixedTonePeak(source,1200,0);
   const auto cll=FrameOutputSettings();
   assert(cll.revision!=before && cll.fixedTonePeak.nits==1200);
   CaptureFixedTonePeak(source,0,4000);
   const auto master=FrameOutputSettings();
   assert(master.revision!=cll.revision && master.fixedTonePeak.nits==4000);
   frame.revision=master.revision;
   frame.profile=master.curveChoices[circuit];
   assert(BeginGeneratedProbation(frame,false)==(change==0));
  }
 }
}
'''.replace('HEADER', header).replace('PLAYER_LED_SELECTOR',player_led_selector()).replace('EXPANSION',body((TREE/'xbmc/cores/VideoPlayer/DVDCodecs/Video/DVOutputSelection.h').read_text(), 'inline OutputSelection SelectSDRExpansionOutput(')).replace('SELECTOR', selector).replace('CHOICES', choices).replace('SOURCE_FOR',definitions).replace('LIVE_CHOICE_FUNCTIONS',shared).replace('SELECTION',selection).replace('WRITES', writes).replace('SDR_MENU', body((TREE/'xbmc/settings/SettingConditions.cpp').read_text(), 'if (sdrSource)\n    {'))
        root_repo = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'test.cpp').write_text(program)
            built = subprocess.run(['c++', '-std=c++20', '-I'+str(Path(os.environ.get('CB1_TEST_ENGINE',str(root_repo/'CB1')))/'src'),
                '-I'+str(TREE/'xbmc'), str(root/'test.cpp'), '-o', str(root/'test')],
                capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            ran = subprocess.run([str(root/'test')], capture_output=True, text=True)
            self.assertEqual(ran.returncode, 0, ran.stderr)

    def test_legacy_guided_choice_migrates_without_overwriting_explicit_preference(self):
        implementation = body((TREE / 'xbmc/settings/Settings.cpp').read_text(),
                              'bool CSettings::Load(const TiXmlElement* root, bool& updated)')
        program = r'''
#include "tinyxml.h"
#include <cassert>
#include <map>
#include <memory>
#include <optional>
#include <string>
#include <string_view>
#define HAVE_DVBRIDGE
struct CSettingsBase {
 inline static std::map<std::string,std::string> loaded;
 static bool LoadValuesFromXml(const TiXmlElement* root,bool&) {
  loaded.clear();
  for(auto* e=root->FirstChildElement("setting");e;e=e->NextSiblingElement("setting"))
   loaded[e->Attribute("id")]=e->GetText();
  return true;
 }
};
struct CSettings:CSettingsBase {
 static void MigrateUpscaling(const TiXmlElement&,std::unique_ptr<TiXmlElement>&){}
 static void MigrateTVProfile(const TiXmlElement&,std::unique_ptr<TiXmlElement>&){}
 bool Load(const TiXmlNode*) {return true;}
 bool Load(const TiXmlElement* root,bool& updated) IMPLEMENTATION
};
int main(){
 for(int old:{0,1,2,3})for(int explicitPlus:{-1,0,3,4,5})for(bool plusFirst:{false,true})for(int explicitTweaks:{-1,0,1}){
  const auto plain="<setting id='dvbridge.hdr10source' default='true'>"+std::to_string(old)+"</setting>";
  const auto plus=explicitPlus<0 ? std::string{} :
   "<setting id='dvbridge.hdr10plussource'>"+std::to_string(explicitPlus)+"</setting>";
  const auto xml="<settings>"+(plusFirst?plus+plain:plain+plus)+
   "<setting id='dvbridge.outputmode'>4</setting><setting id='dvbridge.hdr10method'>1</setting>"+
   (explicitTweaks<0 ? std::string{} : "<setting id='dvbridge.processingtweaks'>"+std::string(explicitTweaks ? "true" : "false")+"</setting>")+"</settings>";
  TiXmlDocument doc;doc.Parse(xml.c_str());assert(!doc.Error());
  CSettings settings;bool updated=false;assert(settings.Load(doc.RootElement(),updated));
  assert(settings.loaded["dvbridge.hdr10source"]==std::to_string(old==3?0:old));
  if(explicitPlus>=0 || old==3)
   assert(settings.loaded["dvbridge.hdr10plussource"]==std::to_string(explicitPlus>=0?explicitPlus:3));
  else assert(!settings.loaded.contains("dvbridge.hdr10plussource"));
  assert(updated==(old==3 || explicitTweaks<0));
  assert(settings.loaded["dvbridge.processingtweaks"]==(explicitTweaks==0 ? "false" : "true"));
  assert(settings.loaded["dvbridge.outputmode"]=="4" && settings.loaded["dvbridge.hdr10method"]=="1");
  assert(std::string(doc.RootElement()->FirstChildElement("setting")->Attribute("id"))==
   (plusFirst && explicitPlus>=0 ? "dvbridge.hdr10plussource" : "dvbridge.hdr10source"));
 }
 {
  TiXmlDocument retired;
  retired.Parse("<settings><setting id='dvbridge.hdr10source'>7</setting>"
                "<setting id='dvbridge.sdrsource'>1</setting></settings>");
  CSettings settings;bool updated=false;
  assert(settings.Load(retired.RootElement(),updated) && updated);
  assert(settings.loaded["dvbridge.hdr10source"]=="0");
  assert(settings.loaded["dvbridge.sdrsource"]=="7");
 }
 for(int saved:{-1,0,1,2})for(bool disabled:{false,true})for(bool isDefault:{false,true}){
  const std::string policy=saved<0 ? "" :
   "<setting id='dvbridge.l5policy'>"+std::to_string(saved)+"</setting>";
  const std::string legacy=std::string("<setting id='dvbridge.disablel5'")+
   (isDefault ? " default='true'>" : ">")+(disabled ? "true" : "false")+"</setting>";
  TiXmlDocument doc;doc.Parse(("<settings>"+legacy+policy+"</settings>").c_str());
  CSettings settings;bool updated=false;assert(settings.Load(doc.RootElement(),updated));
  if(saved>=0)assert(settings.loaded.at("dvbridge.l5policy")==std::to_string(saved));
  else if(isDefault)assert(!settings.loaded.contains("dvbridge.l5policy"));
  else assert(settings.loaded.at("dvbridge.l5policy")==(disabled ? "2" : "0"));
 }
 TiXmlDocument fresh;fresh.Parse("<settings/>");
 CSettings settings;bool updated=false;assert(settings.Load(fresh.RootElement(),updated));
 assert(!updated && !settings.loaded.contains("dvbridge.processingtweaks"));
 assert(!settings.loaded.contains("dvbridge.l5policy"));
}
'''.replace('IMPLEMENTATION', implementation)
        # Use the pinned TinyXML implementation, not an XML-shaped mock.
        if os.environ.get('TINYXML_TEST_SOURCE'):
            tinyxml = Path(os.environ['TINYXML_TEST_SOURCE'])
            xml_args = ['-I'+str(tinyxml/'include'), *(str(tinyxml/'src'/name) for name in
                ('tinyxml.cpp','tinyxmlparser.cpp','tinyxmlerror.cpp','tinystr.cpp'))]
        else:
            xml_args = shlex.split(subprocess.check_output(
                ['pkg-config','--cflags','--libs','tinyxml'],text=True))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'test.cpp').write_text(program)
            built = subprocess.run(['c++', '-std=c++20', '-DTIXML_USE_STL',
                str(root/'test.cpp'), *xml_args,
                '-o',str(root/'test')],capture_output=True,text=True)
            self.assertEqual(built.returncode,0,built.stderr)
            ran = subprocess.run([str(root/'test')],capture_output=True,text=True)
            self.assertEqual(ran.returncode,0,ran.stderr)


if __name__ == '__main__':
    unittest.main()
