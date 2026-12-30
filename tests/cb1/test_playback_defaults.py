"""Run the shipped default/session, complete dialog and native action-label owners."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from test_native_video_source import TREE, body, player_led_selector

ROOT = Path(__file__).resolve().parents[2]


class PlaybackDefaultsTests(unittest.TestCase):
    def test_hdr10plus_settings_keep_kodi_default_and_add_lldv_conversion(self):
        settings = ET.parse(TREE/'system/settings/settings.xml')
        selector = settings.find(".//setting[@id='dvbridge.hdr10plussource']")
        self.assertIsNotNone(selector)
        self.assertEqual(selector.findtext('default'), '0')
        self.assertEqual([choice.text for choice in selector.findall('constraints/options/option')],
                         ['3', '5', '0', '4', '10'])

    def test_file_capture_live_dialog_and_stored_action_value(self):
        header = (TREE/'xbmc/cores/VideoPlayer/DVDCodecs/Video/DVOutputSettings.h').read_text()
        header = '\n'.join(line for line in header.splitlines() if not line.startswith('#include'))
        source = (TREE/'xbmc/dialogs/DVPlaybackModes.cpp').read_text()
        choices = 'using CB1::ToneCurves::CurveSource;'
        helpers = '\n'.join(
            signature + " " + body(source, signature) for signature in (
                "CurveSource CurveSourceFor(StreamHdrType source)",
                "bool ManagedOnly(CurveCircuit circuit)",
                "bool AdaptiveParent(CurveCircuit circuit)",
                "bool PresetOnly(CurveCircuit circuit)",
                "std::optional<CurveCircuit> MenuCurve(const CB1::ToneCurves::PlaybackChoice& choice)",
            ))
        runtime = (TREE/'xbmc/cores/VideoPlayer/CB1ToneCurveRuntime.h').read_text()
        processing = runtime[runtime.index("inline Processing::Capabilities ProcessingCapabilities("):
                             runtime.index("inline CB1::Processing::Config BaseCurveConfig(")]
        target = (TREE/'xbmc/cores/VideoPlayer/CB1ProcessingTarget.h').read_text()
        target = target[target.index("struct ProfileTarget"):target.index("// One readback")]
        token = "inline std::array<uint64_t,3> LldvTargetToken(const ProfileTarget& target)"
        helpers += "\nnamespace CB1::Processing {\n" + target + "\n" + token + body((TREE/'xbmc/cores/VideoPlayer/CB1ProcessingTarget.h').read_text(),"LldvTargetToken(") + "\n}\n"
        signature = "bool FitsMenuProfile(CurveCircuit circuit, const CB1::ToneCurves::Curve& profile, const CB1::Processing::ProfileTarget& target)"
        helpers += "\nnamespace CB1::ToneCurves {\n" + processing + "\n}\n" + signature + body(source, "FitsMenuProfile(")
        display_defaults = "DVBRIDGE::OutputSelectors DisplayedDefaults(const DVBRIDGE::LldvConnectorStatus& display) " + body(source, "DVBRIDGE::OutputSelectors DisplayedDefaults(")
        selectors = source[source.index("std::shared_ptr<CSettingInt> PlaybackChoiceSetting("):
                           source.index("bool CDVPlaybackModes::ShowMenu(")].rstrip()
        # The helpers live in an anonymous namespace in Kodi.
        selectors = selectors[:selectors.rindex("}")]
        prompt = source[source.index("bool SaveDisplayTarget("):source.index("void ShowDisplayTarget(")]
        prompt_declaration = source[source.index("enum class PeakPromptResult"):source.index("DVBRIDGE::LldvConnectorStatus ReadLldvConnector();")]
        menu = body(source, 'bool CDVPlaybackModes::ShowMenu(')
        label = ''
        if 'CDVPlaybackModes::DefaultPlaybackLabel(' in source:
            label = 'std::string CDVPlaybackModes::DefaultPlaybackLabel() ' + body(source, 'CDVPlaybackModes::DefaultPlaybackLabel(')
        control = (TREE/'xbmc/settings/windows/GUIControlSettings.cpp').read_text()
        action = body(control[control.index('void CGUIControlButtonSetting::Update('):], 'case SettingType::Action:')
        selector = body((TREE/'xbmc/cores/VideoPlayer/DVDCodecs/Video/DVOutputSelection.h').read_text(), 'inline OutputSelection SelectOutput(')
        bucket = body((TREE/'xbmc/cores/VideoPlayer/VideoRenderers/UpscalerSettings.h').read_text(),
                      'constexpr bool IsAtLeast1080p(')
        rejection = [body((TREE / f'xbmc/windowing/gbm/WinSystemGbm{api}Context.cpp').read_text(),
                          f'CWinSystemGbm{api}Context::RefreshPlayerLedRejection(')
                     for api in ('GL', 'GLES')]
        self.assertEqual(*rejection)
        program = r'''
#include <algorithm>
#include <atomic>
#include <bit>
#include <cmath>
#include <cstdint>
#include <functional>
#include <memory>
#include <mutex>
#include <optional>
#include <charconv>
#include <map>
#include <string>
#include <vector>
#include <iterator>
#include <functional>
#include <cassert>
#define HAVE_DVBRIDGE
#ifndef CB1_TEST_NO_AI
#define CB1_HAS_HDR10_AI
#endif
#include "utils/DVBridgeLldv.h"
#include "windowing/gbm/GuiOutputState.h"
#include "cores/VideoPlayer/CB1LegacyCircuits.h"
#include "utils/SDROutputGamut.h"
#include "dvbridge_policy.h"
#include "cb1_cmv40.h"
#include "cores/VideoPlayer/DVDCodecs/Video/DVPlaybackInfo.h"
#include "cores/VideoPlayer/CB1ToneCurveChoices.h"
#include "cores/VideoPlayer/CB1AdvancedTone.h"
#include "cores/VideoPlayer/CB1ToneCurveRoute.h"
#include "dialogs/DVPlaybackCurveMenu.h"
using CB1::ToneCurves::CurveCircuit;
using CB1::ToneCurves::QuickSwitchPage;
struct Settings {
 std::map<std::string,int> ints;std::map<std::string,double> numbers;
 unsigned writes=0,saves=0;std::string fail;
 int GetInt(const char* key)const{return ints.contains(key)?ints.at(key):0;}
 double GetNumber(const char* key){return numbers[key];}
 bool GetBool(const char* key)const{return GetInt(key)!=0;}
 bool SetInt(const char* key,int value){++writes;if(fail==key)return false;ints[key]=value;return true;}
 bool saveOk=true;
 bool Save(){++saves;return saveOk;}
};
auto stored=std::make_shared<Settings>();
struct Component {auto GetSettings(){return stored;}} component;
struct CVariant {bool value=false;int number=0;CVariant()=default;CVariant(bool b):value(b){}
 CVariant(int n):value(n!=0),number(n){}
 CVariant(const std::string&){}bool asBoolean()const{return value;}int asInteger()const{return number;}};
namespace KODI::VIDEO::UPSCALER {
 constexpr bool IsAtLeast1080p(unsigned int width, unsigned int height) BUCKET
 static uint64_t token=1;
 static int selectedMethod=-1;
 constexpr auto AT_LEAST_1080P="videoplayer.upscaler1080pandabove";
 constexpr auto BELOW_1080P="videoplayer.upscalerbelow1080p";
 uint64_t PlaybackToken(){return token;}
 bool SetPlaybackMethod(uint64_t t,int method){if(t!=token)return false;selectedMethod=method;return true;}
}
struct IntegerSettingOption {std::string label,label2;int value;std::vector<std::pair<std::string,CVariant>> properties;
 IntegerSettingOption(std::string l,int v):label(l),value(v){}};
struct CSetting {std::string id;const auto& GetId()const{return id;}};
struct CSettingInt:CSetting {CSettingInt(std::string value){id=value;}};
struct Strings {std::string Get(int id)const{return std::to_string(id);}};
struct Resources {const Strings& GetLocalizeStrings(){static Strings s;return s;}} resources;
struct CFileItem {CFileItem(std::string){}void SetLabel2(std::string){}void SetProperty(std::string,CVariant){}
 void SetProperty(std::string,const char*){}bool HasProperty(const std::string& key){return key=="CB1.UpscalerMethod";}
 CVariant GetProperty(std::string key){return key=="CB1.UpscalerMethod" ? CVariant(19) : CVariant{};}
 void Select(bool v){selected=v;}bool IsSelected()const{return selected;}bool selected{};};
struct CFileItemList {int Size()const{return 0;}CFileItem* Get(int){return nullptr;}};
struct CGUIDialogSelect {
 int selected=0,current=-1,method=19,refreshes=0;
 bool confirmed=true,upscalers=false,stale=false;std::vector<CFileItem> items;
 std::function<void(int)> selectUpscaler;
 void Reset(){items.clear();selectUpscaler={};}template<class T>void SetHeading(T){}void SetUseDetails(bool){}
 int Add(const CFileItem& item){items.push_back(item);return items.size()-1;}void SetSelected(int i){current=i;}
 void SetProperty(const char*,CVariant){}
 void Open(){if(stale)++KODI::VIDEO::UPSCALER::token;if(upscalers && selectUpscaler)selectUpscaler(method);}
 void Close(bool){}
 void OpenOnPlaybackAudio(bool open){assert(!open);}
 void OpenOnPlaybackUpscalers(bool open){if(open)upscalers=true;}
 bool HasPlaybackUpscalers()const{return bool(selectUpscaler);}
 void SetPlaybackRefresh(std::function<bool(CFileItemList&)>){}
 void SetPlaybackFocus(int i){current=i;}
 int PlaybackFocus()const{return selected;}
 QuickSwitchPage PlaybackPageRequested()const{return QuickSwitchPage::None;}
 bool IsPlaybackUpscalerPage(){return upscalers;}
 std::shared_ptr<CFileItem> GetSelectedFileItem(){return upscalers?std::make_shared<CFileItem>("FSR"):nullptr;}
 bool IsConfirmed(){return confirmed;}int GetSelectedItem(){return selected;}
} dialog;
constexpr int WINDOW_DIALOG_SELECT=1,LOGINFO=1,LOGERROR=2;
struct CLog {template<class... T>static void Log(int level,T&&...){assert(level==LOGERROR);}};
struct CGUIDialogKaiToast {
 enum { Error };
 static inline int errors=0;
 static void QueueNotification(int,const std::string&,const std::string&){++errors;}
};
struct Manager {template<class T>T* GetWindow(int){return &dialog;}} manager;
struct GUI {Manager& GetWindowManager(){return manager;}} gui;
constexpr int TMSG_MEDIA_SEEK_TIME=1;
struct VideoStreamInfo{int width=1280,height=720;};
static VideoStreamInfo currentStream;
constexpr int CURRENT_STREAM=-1;
struct CApplicationPlayer {uint64_t PlaybackOpenSerial()const{return 1;}
 bool CanSeek(){return false;}bool IsInMenu(){return false;}
 bool playing=true;bool IsPlayingVideo()const{return playing;}void GetVideoStreamInfo(int,VideoStreamInfo& stream)const{stream=currentStream;}
 float GetPlaySpeed(){return 1.0f;}int GetTime(){return 0;}} player;
struct AppComponents {template<class T>T* GetComponent(){return &player;}} appComponents;
struct AppMessenger {void PostMsg(int,int){assert(false);}} appMessenger;
enum class VideoOutputType {DolbyVision,HDR10,HDR10Plus,HLG,SDR};
struct DataCacheCore {
 struct VideoInfo {std::optional<VideoOutputType> outputType;struct {unsigned flags;bool lldv, sdrExpanded;double target;int nativeCurveCircuit,nativeCurveReason;} output;uint64_t informationGeneration;};
 static inline VideoInfo recording{};
 VideoInfo GetVideoProcessingInfo(){return recording;}
 uint64_t GetVideoProcessingGeneration(){return 1;}
};
using VideoProcessingInfo=DataCacheCore::VideoInfo;
void FillPlaybackUpscalers(CGUIDialogSelect& dialog,const CApplicationPlayer&,
                          const DataCacheCore::VideoInfo&,std::function<void(int)> action={}){
 if(action)dialog.selectUpscaler=std::move(action);else ++dialog.refreshes;
}
static bool unavailable=false;
int UpscalerUnavailable(int,const VideoStreamInfo&,const DataCacheCore::VideoInfo&,const CApplicationPlayer&){return unavailable?1:0;}
struct CServiceBroker {static auto& GetAppComponents(){return appComponents;}
 static DataCacheCore& GetDataCacheCore(){static DataCacheCore core;return core;}
 static auto GetAppMessenger(){return &appMessenger;}
 static auto GetSettingsComponent(){return &component;}
 static auto& GetResourcesComponent(){return resources;}static auto GetGUI(){return &gui;}};
namespace DVBRIDGE {uint64_t NextRevision(){static uint64_t revision=1;return ++revision;}
 template<class... T>void DiagnosticLog(T...){}
 struct StreamTelemetry {
   struct Snapshot {struct {OutputCapabilities capabilities;} transaction;uint64_t informationGeneration;int profile;bool el;};
   static Snapshot Read(){return {};}
 };}
#include "cores/VideoPlayer/CB1StudioLiveEdit.h"
HEADER
namespace DVBRIDGE {enum class OutputRoute{Vanilla,NativeDV,HDR10,SDR,PlayerLed};
struct OutputSelection {OutputRoute route{};dvbridge_policy policy{};OutputReason reason{};int lldvFormat{};uint64_t lldvEdidGeneration{};unsigned lldvRgbScanoutBits{8};};
PLAYER_LED_SELECTOR
OutputSelection SelectSDRExpansionOutput(const OutputPreferences& preferences,const OutputCapabilities& caps) EXPANSION
OutputSelection SelectOutput(const OutputPreferences& preferences,const OutputCapabilities& caps) SELECTOR
}
struct CDVBridgeState {
 enum class Backend {NVIDIA,KERNEL};
 Backend backend{Backend::NVIDIA};
 Backend CapturedBackend()const{return backend;}
};
struct Startup {
 CDVBridgeState m_dvState;
 struct Bridge {bool authored{true};bool AuthoredPlayerLed()const{return authored;}} bridge;
 Bridge* m_dvBridge=&bridge;
 DVBRIDGE::OutputSelection m_dvSelection{};
 DVBRIDGE::LldvConnectorStatus status{},m_dvLldvStatus{};
 DVBRIDGE::OutputCapabilities caps{};
 std::mutex m_dvCapabilityMutex;
 bool m_dvSuperseded{},m_dvActivating{true},m_dvStopPending{};
 uint64_t m_dvActivationPolicy{},m_dvActivationStream{1},m_previousSourceStream{};
 auto GetLldvConnectorStatus(bool){return status;}
 auto GetDVOutputCapabilities(std::nullptr_t){return caps;}
 void Reject(const DVBRIDGE::LldvTransport& transport) REJECTED_LLDV
};
enum class StreamHdrType{HDR_TYPE_NONE,HDR_TYPE_DOLBYVISION,HDR_TYPE_HDR10,HDR_TYPE_HDR10PLUS,HDR_TYPE_HLG};
struct CSettingConditions {
 static inline bool hdr10PlusSink=true;
#ifdef CB1_HAS_HDR10_AI
 static constexpr int nativeHDR10PlusIndex=1;
#else
 static constexpr int nativeHDR10PlusIndex=0;
#endif
 static void DVOutputOptions(const std::shared_ptr<CSettingInt>& setting,std::vector<IntegerSettingOption>& options,bool) {
  if (!hdr10PlusSink && setting->GetId()=="dvbridge.hdr10plusplaybackchoice")
    options.at(nativeHDR10PlusIndex).properties.emplace_back("disabled",true);
 }
};
struct StringUtils {template<class... T>static std::string Format(std::string text,T...){return text;}};
CHOICES
HELPERS
// Default-selector tests do not have a renderer or open the curve sheet.
struct CurveReference {uint64_t id{}, revision{}; bool adaptive{}; CB1::Processing::ProfileTarget target{};};
bool PlayingSDR(){return false;}
bool CurveCircuitAvailable(CurveCircuit){return false;}
double CurveTarget(CurveCircuit,const DVBRIDGE::OutputPreferences&){assert(false);return 0;}
CB1::Processing::ProfileTarget ReadCurveTarget(CurveCircuit,const DVBRIDGE::OutputPreferences&,bool=false){assert(false);return {};}
bool CircuitPresented(CurveCircuit,const DataCacheCore::VideoInfo&){return false;}
void NotifyCurveSwitchFailure(int=42627){}
int ProfileFailureLabel(std::string_view){return 42627;}
void ClearQuickSwitchProperties(CGUIDialogSelect&){}
std::string PlaybackOutputName(const DataCacheCore::VideoInfo&){return {};}
template<class F, class G> QuickSwitchPage ShowCurveChoices(CGUIDialogSelect&,CurveCircuit,const std::string&,uint64_t,bool,F,G){
 assert(false);return QuickSwitchPage::None;
}
namespace CB1::ToneCurves {std::string ProfileFile(){assert(false);return {};}}
struct LldvMenuChoice {int preference{};uint32_t connector{};uint64_t edid{};unsigned transportBit{};};
std::optional<LldvMenuChoice> ChooseLldvFormatInMenu(int preference,bool,bool){return LldvMenuChoice{preference,1,1};}
LIVE_CHOICE_FUNCTIONS
DISPLAY_DEFAULTS
constexpr int LOGDEBUG=0;
PEAK_DECL
using StudioJson = nlohmann::json;
const Strings& StudioStrings(){return resources.GetLocalizeStrings();}
struct CGUIDialogNumeric {
 static inline std::vector<std::string> answers;
 static inline bool startMovie=false;
 static bool ShowAndGetNumber(std::string& value,const std::string&){
  assert(!answers.empty() && !player.playing);
  value=answers.front();answers.erase(answers.begin());
  if(startMovie)player.playing=true;
  return value!="cancel";
 }
};
struct CGUIDialogOK {
 static inline int count=0;
 static void ShowAndGetInput(CVariant,CVariant){++count;}
};
struct CDVPlaybackModes {
 static inline bool failTarget=false;
 static StudioJson StudioSettingsRequest(const StudioJson& request){
  auto& peak=stored->numbers["dvbridge.displaytargetpeak"];
  if(request["op"]=="settingsRead"){
   auto value=peak ? StudioJson::array({peak,0.01,3,false}) : StudioJson{};
   return {{"ok",true},{"context","tv"},{"displayTarget",{{"enabled",!player.playing},{"id","display-target"},{"value",value}}}};
  }
  assert(request["op"]=="settingsApply" && request["id"]=="display-target" && request["context"]=="tv");
  if(failTarget || player.playing)return {{"ok",false}};
  const auto& value=request["value"];
  assert(value[1]==0.01 && value[2]==3 && value[3]==false);
  assert(peak ? request["expected"][0]==peak : request["expected"].is_null());
  peak=value[0].get<double>();
  return {{"ok",true}};
 }
 static nlohmann::json HandleProcessingRequest(const nlohmann::json&,bool){assert(false);return {};}
 static inline StreamHdrType source=StreamHdrType::HDR_TYPE_DOLBYVISION;
 static bool MenuEnabled(){return true;}static StreamHdrType SourceType(){return source;}
 static bool ShowMenu(bool settingsMenu=false) MENU
 static DVBRIDGE::OutputSelectors EffectivePlaybackDefaults()
 {
   return DisplayedDefaults({});
 }
 static std::string DefaultPlaybackLabel();
 static std::string LldvPreferenceLabel(){return "LLDV format";}
 static std::string SDRGamutLabel(){return "BT.709";}
};
PEAK_IMPL
LABEL
struct Button {std::string label;std::string GetLabel2(){return label;}} button;
enum class SettingType{Action};
std::string actionValue(const char* setting="dvbridge.playback"){std::string strText;auto m_pButton=&button;
 auto m_pSetting=std::make_shared<CSetting>();m_pSetting->id=setting;
 switch(SettingType::Action){case SettingType::Action: ACTION}return strText;}
bool choose(StreamHdrType type,int index,bool settings=false){CDVPlaybackModes::source=type;dialog.selected=index;return CDVPlaybackModes::ShowMenu(settings);}
int main(int argc,char** argv){assert(argc==2);using namespace DVBRIDGE;std::string scenario=argv[1];
 stored->ints={{"dvbridge.legacycircuits",1},{"dvbridge.outputmode",1},{"dvbridge.hdr10method",1},{"dvbridge.hdr10source",1},
 {"dvbridge.hdr10plussource",3},{"dvbridge.hlgsource",1},{"dvbridge.tvgamut",2},{"dvbridge.expertgamut",2}};
 stored->numbers={{"dvbridge.displaytargetpeak",1000}};stored->ints["dvbridge.displaytargetgamut"]=2;
 SelectOutputSettings();auto initial=FrameOutputSettings();auto saved=stored->ints;
 if(scenario=="default-edits"){
  stored->ints["dvbridge.outputmode"]=4;stored->ints["dvbridge.hdr10method"]=2;
  stored->ints["dvbridge.hdr10source"]=2;stored->ints["dvbridge.hdr10plussource"]=0;stored->ints["dvbridge.hlgsource"]=0;
  const auto offline=DefaultOutputSettings();
  assert(offline.output==OutputMode::MasterReference&&offline.method==2);
  assert(offline.hdr10Source==HDR10SourceMode::EnhancedDV);
  button.label="";assert(actionValue("dvbridge.circuitprofiles").empty());
  auto current=FrameOutputSettings();assert(current.SameValues(initial)&&current.revision==initial.revision);
  stored->numbers["dvbridge.displaytargetpeak"]=2000;current=FrameOutputSettings();assert(current.peak==2000&&current.revision!=initial.revision);
  assert(current.output==initial.output&&current.method==initial.method&&current.hdr10Source==initial.hdr10Source);
  SelectOutputSettings();current=FrameOutputSettings();assert(current.output==OutputMode::MasterReference&&current.method==2);
  assert(current.hdr10Source==HDR10SourceMode::EnhancedDV&&current.hdr10PlusSource==HDR10SourceMode::Native&&current.hlgSource==HLGSourceMode::Native);
 }
 if(scenario=="legacy-gating"){
  assert(choose(StreamHdrType::HDR_TYPE_DOLBYVISION,2));
  assert(FrameOutputSettings().output==OutputMode::AdaptiveB);
  stored->ints["dvbridge.outputmode"]=5;
  stored->ints["dvbridge.hdr10source"]=2;
  stored->ints["dvbridge.legacycircuits"]=0;
  assert(FrameOutputSettings().output==OutputMode::AdaptiveB); // no mid-file interruption
  auto next=DefaultOutputSettings();
  assert(next.output==OutputMode::MasterReference && next.hdr10Source==HDR10SourceMode::Native);
  assert(choose(StreamHdrType::HDR_TYPE_DOLBYVISION,3)); // HDR10 rendering, NOT canonical row 3
  assert(FrameOutputSettings().output==OutputMode::HDR10 && FrameOutputSettings().method==0);
#ifdef CB1_HAS_HDR10_AI
  assert(choose(StreamHdrType::HDR_TYPE_HDR10,1)); // native, NOT the hidden Adaptive row
  assert(FrameOutputSettings().hdr10Source==HDR10SourceMode::Native);
  stored->ints["dvbridge.legacycircuits"]=1;
  assert(choose(StreamHdrType::HDR_TYPE_HDR10,1));
  assert(FrameOutputSettings().hdr10Source==HDR10SourceMode::EnhancedDV);
#endif
  assert(stored->writes==0); // Quick Switch does not persist defaults.
 }
 if(scenario=="upscaler"){
  using namespace KODI::VIDEO::UPSCALER;
  dialog.upscalers=true;dialog.confirmed=false;
  stored->ints[AT_LEAST_1080P]=23;stored->ints[BELOW_1080P]=16;
  saved=stored->ints;
  assert(choose(StreamHdrType::HDR_TYPE_HDR10,0));
  assert(selectedMethod==19 && FrameOutputSettings().SameValues(initial));
  assert(stored->ints==saved && stored->saves==0 && stored->writes==0 && dialog.refreshes==1);
  currentStream={1920,1080};dialog.method=24;
  assert(choose(StreamHdrType::HDR_TYPE_HDR10,0));
  assert(selectedMethod==24 && stored->ints==saved && dialog.refreshes==2);
  selectedMethod=-1;dialog.stale=true;
  assert(choose(StreamHdrType::HDR_TYPE_HDR10,0));
  assert(selectedMethod==-1);dialog.stale=false;unavailable=true;
  assert(choose(StreamHdrType::HDR_TYPE_HDR10,0));
  assert(selectedMethod==-1 && stored->ints==saved);
  unavailable=false;currentStream={1920,800};
  assert(choose(StreamHdrType::HDR_TYPE_HDR10,0));
  assert(selectedMethod==24 && stored->writes==0 && stored->saves==0);
  dialog.method=25;stored->saveOk=false;
  assert(choose(StreamHdrType::HDR_TYPE_HDR10,0));
  assert(selectedMethod==25 && stored->ints==saved && CGUIDialogKaiToast::errors==0);
  stored->saveOk=true;
  currentStream={-1,0};dialog.method=-1;
  assert(choose(StreamHdrType::HDR_TYPE_HDR10,0));
  assert(stored->ints==saved && stored->writes==0 && stored->saves==0);
 }
 if(scenario=="fallback-menu"){
  stored->ints["dvbridge.outputmode"]=int(OutputMode::PlayerLed);
  SelectOutputSettings(false,false);
  assert(FrameOutputSettings().hdr10TransportFallback);
  dialog.confirmed=false;
  choose(StreamHdrType::HDR_TYPE_DOLBYVISION,0);
  assert(dialog.current==8); // Before a frame is committed, the requested row remains selected.
  DataCacheCore::recording={VideoOutputType::HDR10,{1,false}};
  choose(StreamHdrType::HDR_TYPE_DOLBYVISION,0);
  assert(dialog.current==4); // Active circuit is HDR10 Rendering.
  choose(StreamHdrType::HDR_TYPE_DOLBYVISION,0,true);
  assert(dialog.current==8);
  assert(FrameOutputSettings().output==OutputMode::PlayerLed && stored->writes==0);
 }
 if(scenario=="live"){
  for(int method=0;method<3;++method){assert(choose(StreamHdrType::HDR_TYPE_DOLBYVISION,4+method));
   auto p=FrameOutputSettings();assert(p.output==OutputMode::HDR10&&p.method==method);assert(stored->ints==saved);}
#ifdef CB1_HAS_HDR10_AI
  assert(choose(StreamHdrType::HDR_TYPE_HDR10,1));assert(FrameOutputSettings().hdr10Source==HDR10SourceMode::EnhancedDV);
  assert(choose(StreamHdrType::HDR_TYPE_HDR10PLUS,2));assert(FrameOutputSettings().hdr10PlusSource==HDR10SourceMode::Native);
#else
  assert(choose(StreamHdrType::HDR_TYPE_HDR10,0));assert(FrameOutputSettings().hdr10Source==HDR10SourceMode::Native);
  assert(choose(StreamHdrType::HDR_TYPE_HDR10PLUS,1));assert(FrameOutputSettings().hdr10PlusSource==HDR10SourceMode::Native);
#endif
  assert(choose(StreamHdrType::HDR_TYPE_HLG,1));assert(FrameOutputSettings().hlgSource==HLGSourceMode::Native);
  auto active=FrameOutputSettings();for(int i=0;i<20;++i){auto p=FrameOutputSettings(i%2,i%3==0);assert(p.revision==active.revision);}
  assert(playbackMode==active.output&&hdr10PlaybackMode==active.hdr10Source&&hdr10PlusPlaybackMode==active.hdr10PlusSource);
  assert(stored->ints==saved&&stored->writes==0&&stored->saves==0);
  SelectOutputSettings();auto next=FrameOutputSettings();assert(next.output==initial.output&&next.method==initial.method);
  assert(next.hdr10Source==initial.hdr10Source&&next.hdr10PlusSource==initial.hdr10PlusSource&&next.hlgSource==initial.hlgSource);
 }
 if(scenario=="hdr10plus"){
  static_assert(int(HDR10SourceMode::HDR10PlusPassthrough)==5);
  stored->ints["dvbridge.hdr10plussource"]=0;
  SelectOutputSettings();
  constexpr auto hdr10Plus=StreamHdrType::HDR_TYPE_HDR10PLUS;
  constexpr int nativeChoice=CSettingConditions::nativeHDR10PlusIndex;
  constexpr int defaultChoice=nativeChoice+1;
#ifdef CB1_HAS_HDR10_AI
  constexpr int count=5;
#else
  constexpr int count=3;
#endif
  CSettingConditions::hdr10PlusSink=false;
  assert(choose(hdr10Plus,nativeChoice));
  assert(dialog.current==defaultChoice && dialog.items.size()==count);
  assert(FrameOutputSettings(true).hdr10PlusSource==HDR10SourceMode::Native);
  assert(hdr10PlusPlaybackMode==HDR10SourceMode::Native);
  CSettingConditions::hdr10PlusSink=true;
  assert(choose(hdr10Plus,nativeChoice));
  const auto native=FrameOutputSettings(true);
  assert(native.hdr10PlusSource==HDR10SourceMode::HDR10PlusPassthrough);
  assert(hdr10PlusPlaybackMode==HDR10SourceMode::HDR10PlusPassthrough);
  assert(native.hdr10Source==HDR10SourceMode::Native &&
         native.HDR10Mode(true)==HDR10SourceMode::Native);
  assert(FrameOutputSettings().hdr10Source==HDR10SourceMode::ReferenceDV);
  assert(choose(hdr10Plus,defaultChoice));
  assert(dialog.current==nativeChoice && dialog.items.size()==count);
  assert(FrameOutputSettings(true).hdr10PlusSource==HDR10SourceMode::Native);
  assert(hdr10PlusPlaybackMode==HDR10SourceMode::Native);
#ifdef CB1_HAS_HDR10_AI
  assert(choose(hdr10Plus,0));
  assert(FrameOutputSettings(true).hdr10PlusSource==HDR10SourceMode::HDR10PlusDV);
  assert(choose(hdr10Plus,3));
  assert(FrameOutputSettings(true).hdr10PlusSource==HDR10SourceMode::SDR);
#endif
  assert(stored->ints["dvbridge.hdr10plussource"]==0 && stored->writes==0 && stored->saves==0);
  stored->ints["dvbridge.hdr10plussource"]=5;
  SelectOutputSettings();
  const auto persisted=FrameOutputSettings(true);
  assert(persisted.hdr10PlusSource==HDR10SourceMode::HDR10PlusPassthrough);
  assert(persisted.HDR10Mode(true)==HDR10SourceMode::Native);
 }
 if(scenario=="peak-prompt"){
  auto& peak=stored->numbers["dvbridge.displaytargetpeak"];
  auto& output=stored->ints["dvbridge.outputmode"];
  auto& method=stored->ints["dvbridge.hdr10method"];
  auto& answers=CGUIDialogNumeric::answers;
  const auto dv=StreamHdrType::HDR_TYPE_DOLBYVISION;
  auto reference=[&]{assert(choose(dv,5,true));};
  peak=0;stored->numbers["dvbridge.displaytargetblack"]=0.01;stored->ints["dvbridge.displaytargetgamut"]=3;
  reference();assert(peak==0 && method==1);
  assert(choose(dv,4));assert(peak==0);
  player.playing=false;
  assert(choose(dv,4,true));assert(peak==0 && method==0);
  output=4;method=2;answers={"cancel"};reference();
  assert(answers.empty() && peak==0 && output==1 && method==0 && actionValue()=="40822");
  answers={"","49","10001","8x","775"};reference();
  assert(answers.empty() && CGUIDialogOK::count==4 && peak==775 && method==1 && actionValue()=="40823");
  reference();assert(peak==775 && method==1);
  peak=40;answers={"cancel"};reference();assert(peak==40 && method==0);
  answers={"50"};reference();assert(peak==50 && method==1);
  peak=0;answers={"10000"};reference();assert(peak==10000 && method==1);
  peak=0;output=4;method=2;answers={"800"};CDVPlaybackModes::failTarget=true;reference();
  assert(peak==0 && output==4 && method==2 && CGUIDialogOK::count==5);
  CDVPlaybackModes::failTarget=false;CGUIDialogNumeric::startMovie=true;
  answers={"cancel"};reference();assert(peak==0 && output==4 && method==2);
  player.playing=false;answers={"850"};reference();assert(answers.empty() && peak==0 && output==4 && method==2);
  assert(stored->ints["dvbridge.hdr10source"]==1);
 }
 if(scenario=="settings"){
  assert(choose(StreamHdrType::HDR_TYPE_DOLBYVISION,0));assert(choose(StreamHdrType::HDR_TYPE_DOLBYVISION,6,true));
  assert(dialog.current==5);assert(stored->ints["dvbridge.outputmode"]==1&&stored->ints["dvbridge.hdr10method"]==2);
  assert(stored->saves==1);assert(FrameOutputSettings().output==OutputMode::MasterReference);
  SelectOutputSettings();assert(FrameOutputSettings().output==OutputMode::HDR10&&FrameOutputSettings().method==2);
 }
 if(scenario=="label"){
  assert(choose(StreamHdrType::HDR_TYPE_DOLBYVISION,0));assert(actionValue()=="40823");
  for(int method=0;method<3;++method){stored->ints["dvbridge.hdr10method"]=method;
   assert(actionValue()==std::to_string(method==0?40822:method==1?40823:40922));}
  stored->ints["dvbridge.outputmode"]=2;assert(actionValue()=="40814");
  assert(actionValue("dvbridge.lldvformat")=="LLDV format");
  assert(actionValue("dvbridge.sdrgamut")=="BT.709");
 }
 if(scenario=="legacy-toggles"){
  auto before=FrameOutputSettings();stored->ints["dvbridge.encodedactivearea"]=1;stored->ints["dvbridge.masterfallback"]=1;
  stored->ints["dvbridge.optimizedgui"]=0;auto after=FrameOutputSettings();assert(before.SameValues(after)&&before.revision==after.revision);
 }
 if(scenario=="master-first"){
  const auto dv=StreamHdrType::HDR_TYPE_DOLBYVISION;
  stored->ints["dvbridge.outputmode"]=0;
  SelectOutputSettings();
  assert(choose(dv,0));
  assert(dialog.current==1 && FrameOutputSettings().output==OutputMode::MasterReference);
  assert(stored->ints["dvbridge.outputmode"]==0);
  assert(choose(StreamHdrType::HDR_TYPE_HDR10,0,true));
  assert(dialog.current==1 && stored->ints["dvbridge.outputmode"]==4);
  assert(actionValue()=="40913");
  assert(choose(dv,1,true));
  assert(dialog.current==0 && stored->ints["dvbridge.outputmode"]==0);
 }
 if(scenario=="player-led"){
  assert(choose(StreamHdrType::HDR_TYPE_DOLBYVISION,8,true));
  assert(stored->ints["dvbridge.outputmode"]==7);
  assert(actionValue()=="41221");
  SelectOutputSettings();
  stored->ints["dvbridge.cmv40"]=1;
  auto preferences=FrameOutputSettings();
  auto policy=preferences.Policy();
  assert(PolicyCode(policy)==9 && policy.tv.peak_nits==0);
  assert(preferences.CMv40Options(policy.mode).mode==1);
  OutputCapabilities caps;
  caps.sourceKnown=caps.isDV=caps.processingKnown=caps.nativeDV=caps.hdr10=true;
  for(auto& mode:caps.processing)mode={true,OutputReason::None};
  assert(SelectOutput(preferences,caps).route==OutputRoute::Vanilla);
  caps.playerLed=true;
  assert(SelectOutput(preferences,caps).route==OutputRoute::PlayerLed);
  for(int pref:{LLDV_FORCE_422_10,LLDV_PACKED_422_12}){
   stored->ints["dvbridge.lldvformatvalue"]=pref;
   SelectOutputSettings();
   Startup w;
   w.caps=caps;
   w.m_dvActivationPolicy=FrameOutputSettings().revision;
   w.m_dvSelection.lldvFormat=pref;
   const bool forced=pref==LLDV_FORCE_422_10;
   LldvTransport t{15,forced?LldvFormat::Y422_10:LldvFormat::Y422_12,forced,5,8,!forced};
   w.status.connectorId=t.connectorId; w.status.edidGeneration=t.edidGeneration;
   w.Reject(t); // No matching failed atomic TEST_ONLY.
   w.status.currentRejected=LldvTransportBit(t);
   ++w.status.edidGeneration; w.Reject(t); --w.status.edidGeneration;
   ++w.status.connectorId; w.Reject(t); --w.status.connectorId;
   w.m_dvStopPending=true; w.Reject(t); w.m_dvStopPending=false;
   w.m_dvActivating=false; w.Reject(t); w.m_dvActivating=true;
   pendingCurveSwitch=PendingCurveSwitch{*activeOutputSelectors,1};
   w.Reject(t); pendingCurveSwitch.reset();
   auto ordinary=t; ordinary.forced=ordinary.experimentalPacked12=false;
   w.status.currentRejected=LldvTransportBit(ordinary); w.Reject(ordinary);
   w.status.currentRejected=LldvTransportBit(t);
   w.m_previousSourceStream=1; w.Reject(t); w.m_previousSourceStream=0;
   w.caps.hdr10MaxBpc=8; w.Reject(t); w.caps.hdr10MaxBpc=10;
   w.caps.hdr10=false; w.Reject(t); w.caps.hdr10=true;
   w.bridge.authored=false; w.Reject(t); w.bridge.authored=true;
   ++w.m_dvActivationPolicy; w.Reject(t); --w.m_dvActivationPolicy;
   w.m_dvState.backend=CDVBridgeState::Backend::KERNEL;w.Reject(t);
   w.m_dvState.backend=CDVBridgeState::Backend::NVIDIA;
   assert(!w.m_dvSuperseded && !FrameOutputSettings().hdr10TransportFallback);
   w.Reject(t);
   assert(w.m_dvSuperseded);
   const auto fallback=FrameOutputSettings();
   auto selected=SelectOutput(fallback,caps);
   assert(fallback.hdr10TransportFallback && selected.route==OutputRoute::HDR10);
   assert(selected.policy.mode==DVBRIDGE_MODE_HDR10_BASIC && selected.reason==OutputReason::NoPlayerLedTransport);
   w.m_dvSuperseded=false;w.Reject(t);
   assert(!w.m_dvSuperseded && FrameOutputSettings().revision==fallback.revision);
   SelectOutputSettings();
   assert(!FrameOutputSettings().hdr10TransportFallback && FrameOutputSettings().lldvFormat==pref);
  }
  UsePlayerLedStartupFallback();
  assert(FrameOutputSettings().hdr10TransportFallback);
  assert(SelectOutput(FrameOutputSettings(),caps).route==OutputRoute::HDR10);
  SelectOutputSettings();
  assert(choose(StreamHdrType::HDR_TYPE_DOLBYVISION,8,false));
  UsePlayerLedStartupFallback();
  assert(!FrameOutputSettings().hdr10TransportFallback);
  caps.isDV=false;
  assert(SelectOutput(preferences,caps).route==OutputRoute::Vanilla);
 }
 if(scenario=="strict"){
  OutputCapabilities caps;caps.sourceKnown=caps.isDV=caps.processingKnown=caps.hdr10=true;
  auto lldv = initial;
  lldv.output=OutputMode::PlayerLed;
  lldv.expertPeak=0;
  assert(SelectOutput(lldv,caps).reason==OutputReason::NoPlayerLedTransport);
  caps.playerLed=true;
  caps.lldvEdidGeneration=4;
  caps.lldvDisplay.sink.version=2;
  caps.lldvDisplay.peak=2484;
  caps.lldvDisplay.primaries={.68,.31,.246,.703,.15,.052};
  caps.processing[DVBRIDGE_MODE_PLAYER_LED]={true,OutputReason::None};
  const auto selectedLldv=SelectOutput(lldv,caps);
  assert(selectedLldv.route==OutputRoute::PlayerLed && selectedLldv.lldvEdidGeneration==4);
  assert(selectedLldv.policy.tv.peak_nits==2484 && selectedLldv.policy.lldv_edid_version==2);
  lldv.expertPeak=800;
  assert(SelectOutput(lldv,caps).policy.tv.peak_nits==2484);
  lldv.displayTarget={325,.015,2};
  assert(SelectOutput(lldv,caps).policy.tv.peak_nits==2484);
  lldv.useTVProfileForLldv=true;
  const auto manual=SelectOutput(lldv,caps);
  assert(manual.policy.tv.peak_nits==325 && manual.policy.expert_black_nits==.015);
  assert(manual.policy.lldv_primaries[0]==.680 && manual.policy.lldv_primaries[2]==.265);
  assert(manual.lldvEdidGeneration==4 && manual.policy.lldv_edid_version==2);
  caps.playerLed=false;
  assert(SelectOutput(lldv,caps).reason==OutputReason::NoPlayerLedTransport);
  caps.playerLed=true;
  for(auto& mode:caps.processing)mode={true,OutputReason::None};
  for(auto output:{OutputMode::Standard,OutputMode::MasterReference,OutputMode::AdaptiveB}){
   auto p=initial;p.output=output;auto selected=SelectOutput(p,caps);
   assert(selected.route==OutputRoute::Vanilla&&selected.reason==OutputReason::NoDVTransport);
   assert(selected.policy.mode==p.Policy().mode);
  }
  auto p=initial;p.method=2;auto selected=SelectOutput(p,caps);
  assert(selected.route==OutputRoute::Vanilla&&selected.reason==OutputReason::NoHDR10PlusTransport);
  p.output=OutputMode::Disabled;assert(SelectOutput(p,caps).reason==OutputReason::None);
 }
}
'''.replace('HEADER',header).replace('BUCKET',bucket).replace('PLAYER_LED_SELECTOR',player_led_selector()).replace('EXPANSION',body((TREE/'xbmc/cores/VideoPlayer/DVDCodecs/Video/DVOutputSelection.h').read_text(), 'inline OutputSelection SelectSDRExpansionOutput(')).replace('SELECTOR',selector).replace('LIVE_CHOICE_FUNCTIONS',selectors).replace('MENU',menu).replace('CHOICES',choices).replace('HELPERS',helpers).replace('DISPLAY_DEFAULTS',display_defaults).replace('LABEL',label).replace('ACTION',action)
        program = program.replace('REJECTED_LLDV', rejection[0])
        program = program.replace('PEAK_DECL',prompt_declaration).replace('PEAK_IMPL',prompt)
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);code=root/'check.cpp';binary=root/'check';code.write_text(program)
            for flags in ([],['-DCB1_TEST_NO_AI']):
                built=subprocess.run(['c++','-std=c++20',*flags,'-I'+str(Path(os.environ.get('CB1_TEST_ENGINE', str(ROOT/'CB1')))/'src'),'-I'+str(TREE/'xbmc'),str(code),'-lpcre2-8', '-ltinyxml2','-o',str(binary)],capture_output=True,text=True)
                self.assertEqual(built.returncode,0,built.stderr)
                for scenario in ('peak-prompt','upscaler','fallback-menu', 'default-edits','legacy-gating','live','hdr10plus','settings','label','legacy-toggles','strict','master-first','player-led'):
                    with self.subTest(flags=flags,scenario=scenario):
                        ran=subprocess.run([str(binary),scenario],capture_output=True,text=True)
                        self.assertEqual(ran.returncode,0,ran.stdout+ran.stderr)

    def test_native_selector_capture_is_limited_to_file_startup(self):
        video=(TREE/'xbmc/cores/VideoPlayer/VideoPlayer.cpp').read_text()
        capture = body(video, 'static void SelectDVStartupOutput(')
        self.assertIn('DVBRIDGE::SelectOutputSettings(', capture)
        self.assertIn('caps.hdr10 && !caps.HDR10DepthLimited()', capture)

        prepare = body(video, 'void CVideoPlayer::Prepare()')
        self.assertLess(prepare.index('SelectDVStartupOutput('), prepare.index('OpenInputStream()'))

        opening = body(video, 'bool CVideoPlayer::OpenVideoStream(')
        capture_at_open = opening.index('SelectDVStartupOutput(window, true)')
        self.assertLess(opening.index('window->PendingDVStartupEdid()'), capture_at_open)
        self.assertLess(capture_at_open, opening.index('ChoosePlaybackResolution('))
        self.assertLess(capture_at_open, opening.index('player->OpenStream(hint)'))
        expected = 3
        if 'm_dvStartupPlaybackPending' in video:
            retry = body(opening, 'if (lldvRateFallback &&')
            self.assertIn('SelectDVStartupOutput(', retry)
            self.assertIn('PlaybackNotification::StartVideo()', retry)
            expected += 1
        self.assertEqual(video.count('SelectDVStartupOutput('), expected)
        hits=[]
        for source in (TREE/'xbmc').rglob('*.cpp'):
            if 'SelectOutputSettings(' in source.read_text(errors='replace'): hits.append(source.relative_to(TREE).as_posix())
        self.assertEqual(hits,['xbmc/cores/VideoPlayer/VideoPlayer.cpp'])

if __name__=='__main__':unittest.main()
