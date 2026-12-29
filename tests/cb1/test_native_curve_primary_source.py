"""Exercise actual native-draw and Quick Switch primary source selection."""
from pathlib import Path
import unittest
from test_ai_reentry import execute
from test_native_video_source import TREE, body


class NativeCurvePrimarySource(unittest.TestCase):
    def test_p81_hdr10_base_uses_dolby_default_and_preserves_raw_hdr_type(self):
        source=(TREE/'xbmc/cores/VideoSourceSideData.cpp').read_text()
        renderer=(TREE/'xbmc/cores/VideoPlayer/VideoRenderers/LinuxRendererGLES.cpp').read_text()
        menu=(TREE/'xbmc/dialogs/DVPlaybackModes.cpp').read_text()
        self.assertTrue('NativeCircuitForFrame(buffer.curveSource, preferences)' in renderer)
        self.assertTrue('buf.hdrType = picture.hdrType;' in renderer)
        selected=body(renderer,'NativeCircuitForFrame(')
        primary=body(source,'StreamHdrType VideoSourceSideData::PrimaryType(')
        traits=body(renderer,'void CLinuxRendererGLES::AddVideoPicture(')
        source_line=next(line for line in traits.splitlines() if 'buf.curveSource =' in line)
        menu_body=body(menu,'StreamHdrType CDVPlaybackModes::SourceType(')
        self.assertIn('GetVideoSourceSideDataSnapshot()', menu_body)
        menu_line=next(line for line in menu_body.splitlines() if 'return frame ?' in line)
        execute(r'''
#include <cassert>
#include <optional>
#include <vector>
enum class StreamHdrType {HDR_TYPE_NONE,HDR_TYPE_HDR10,HDR_TYPE_DOLBYVISION,HDR_TYPE_HLG,HDR_TYPE_HDR10PLUS};
namespace CB1::ToneCurves {enum class CurveCircuit {SdrDefault,Hdr10Native,HlgNative,Hdr10PlusKodiDefault,DvKodiDefault,Hdr10PlusNative};}
using Circuit=CB1::ToneCurves::CurveCircuit;
namespace KODI::WINDOWING::GBM {struct CWinSystemGbmGLESContext {static bool HDR10PlusCurveLab(){return false;}};}
namespace DVBRIDGE {
enum class HLGSourceMode {Native,Other};
enum class HDR10SourceMode { Native, Other, HDR10PlusPassthrough };
enum class OutputMode { Disabled, Other };
enum class SDRSourceMode { Native, HDR10, DolbyVision, CurveSDR=6, CurveHDR10 };
struct OutputPreferences { OutputMode output=OutputMode::Disabled;HDR10SourceMode hdr10PlusSource{},hdr10Source{};
                           HLGSourceMode hlgSource{};SDRSourceMode sdrSource{};};
}
struct Source{
 bool dv,plus,primary;bool base{};std::vector<unsigned char> m_config;
 Source(bool declared,bool side,bool chosen):dv(declared),plus(side),primary(chosen) {if(declared)m_config.push_back(1);}
 bool HDR10PlusIsPrimary()const{return primary;}
 bool HDR10BaseIsPrimary()const{return base;}
 bool HasDolbyVision()const{return dv;}
 bool HDR10Plus()const{return plus;}
 StreamHdrType PrimaryType(StreamHdrType stream) const BOUND
};
struct Picture{const Source* sourceSideData;StreamHdrType hdrType;};
struct Buffer{StreamHdrType curveSource;};
std::optional<Circuit> Resolve(StreamHdrType type,const DVBRIDGE::OutputPreferences& preferences) ROUTE
StreamHdrType menu(const Source* frame,const Picture& source){ MENU }
int main(){
 using S=StreamHdrType;
 DVBRIDGE::OutputPreferences prefs;
 auto check=[&](Source meta, S effective, S authored, Circuit expected) {
    const Picture picture{&meta,effective};Buffer buf{};
    TRANSFER
    assert(picture.hdrType==effective && buf.curveSource==authored);
    assert(menu(&meta,picture)==authored && Resolve(buf.curveSource,prefs)==expected);
 };
 Source av1{true,false,false};av1.base=true;
 check(av1,S::HDR_TYPE_HDR10,S::HDR_TYPE_HDR10,Circuit::Hdr10Native);
 check({true,false,false},S::HDR_TYPE_HDR10,S::HDR_TYPE_DOLBYVISION,Circuit::DvKodiDefault);
 check({true,false,false},S::HDR_TYPE_DOLBYVISION,S::HDR_TYPE_DOLBYVISION,Circuit::DvKodiDefault);
 check({true,true,false},S::HDR_TYPE_HDR10PLUS,S::HDR_TYPE_DOLBYVISION,Circuit::DvKodiDefault);
 check({true,true,true},S::HDR_TYPE_HDR10,S::HDR_TYPE_HDR10PLUS,Circuit::Hdr10PlusKodiDefault);
 check({true,false,true},S::HDR_TYPE_HDR10,S::HDR_TYPE_HDR10PLUS,Circuit::Hdr10PlusKodiDefault);
 check({false,true,false},S::HDR_TYPE_HDR10,S::HDR_TYPE_HDR10,Circuit::Hdr10Native);
 check({false,false,false},S::HDR_TYPE_HDR10,S::HDR_TYPE_HDR10,Circuit::Hdr10Native);
 check({false,false,false},S::HDR_TYPE_HLG,S::HDR_TYPE_HLG,Circuit::HlgNative);
 check({false,false,false},S::HDR_TYPE_NONE,S::HDR_TYPE_NONE,Circuit::SdrDefault);
 prefs.output=DVBRIDGE::OutputMode::Other;
 prefs.hdr10PlusSource=DVBRIDGE::HDR10SourceMode::HDR10PlusPassthrough;
 assert(Resolve(S::HDR_TYPE_HDR10PLUS,prefs)==Circuit::Hdr10PlusNative); // Read-only observation, not profile permission.
 assert(!Resolve(S::HDR_TYPE_DOLBYVISION,prefs)); // Another Dolby circuit retains ownership.
}
'''.replace(' BOUND',' '+primary).replace(' ROUTE',' '+selected)
   .replace(' MENU ',menu_line).replace('    TRANSFER',source_line))

    def test_player_info_prefers_the_accepted_circuit_label(self):
        gui=(TREE/'xbmc/guilib/guiinfo/VideoProcessingInfoGUI.h').read_text()
        mode=body(gui,'static std::string Mode(')
        ordinary=mode[:mode.index('    if (CDVPlaybackInfo::IsHDR10PlusDV')].strip() + '\n}'
        execute(r'''
#include <cassert>
#include <string>
enum class VideoOutputType {HDR10Plus,HDR10,HLG,SDR};
struct Info {struct {unsigned flags{}, renderingCircuit{};} output;VideoOutputType outputType;unsigned profile{},compatibility{};};
struct Strings {const Strings& GetLocalizeStrings()const{return *this;}std::string Get(int i)const{return std::to_string(i);}};
struct CServiceBroker{static const Strings& GetResourcesComponent(){static Strings s;return s;}};
std::string Mode(const Info& info,bool hdr10PlusSource) ORDINARY
int main(){
 Info i{{0,40814},VideoOutputType::HDR10};assert(Mode(i,false)=="40814");
 i.outputType=VideoOutputType::SDR;assert(Mode(i,false)=="40814");
 i.output.renderingCircuit=40866;i.outputType=VideoOutputType::HDR10;assert(Mode(i,true)=="40866");
 i.output.renderingCircuit=0;assert(Mode(i,false)=="41310");
 i.outputType=VideoOutputType::HDR10Plus;assert(Mode(i,true)=="41014");
 i.profile=20;i.outputType=VideoOutputType::HDR10;assert(Mode(i,false)=="IPT-PQc2 → HDR10");
 i.outputType=VideoOutputType::SDR;assert(Mode(i,false)=="IPT-PQc2 → SDR");
 i.compatibility=4;i.outputType=VideoOutputType::HLG;assert(Mode(i,false)=="41311");
}
'''.replace(' ORDINARY',' '+ordinary))
