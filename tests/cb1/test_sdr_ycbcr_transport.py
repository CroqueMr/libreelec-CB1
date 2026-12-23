"""Verify converted wide-SDR chooses a matched AMD HDMI transport and restores it."""
from pathlib import Path
import os
import re
import subprocess
import tempfile
import unittest

from test_native_video_source import body


def method(source, name):
    match = re.search(r"^[^\n]*\b" + re.escape(name) + r"\([^;]*?\)\s*(?:const\s*)?\n\{", source, re.M)
    if not match:
        raise AssertionError(f"missing transport method: {name}")
    end, depth = match.end(), 1
    while depth:
        depth += (source[end] == "{") - (source[end] == "}")
        end += 1
    return source[match.start():end]


@unittest.skipUnless(os.environ.get("KODI_NATIVE_SOURCE_TREE"), "requires native Kodi source")
class ConvertedSDRYCbCr(unittest.TestCase):
    def test_edid_distinguishes_missing_rgb_deep_color_from_unknown(self):
        root = Path(os.environ["KODI_NATIVE_SOURCE_TREE"])
        source = (root / "xbmc/utils/DisplayInfo.cpp").read_text()
        header = (root / "xbmc/utils/DisplayInfo.h").read_text()
        cta = source[source.index("if (const auto* flags = di_edid_cta_get_flags(cta))"):
                     source.index("const di_cta_data_block* const* blocks")]
        vendor = body(source, "case DI_CTA_DATA_BLOCK_VENDOR_HDMI:").replace("break;", "")
        getters = "\n".join(re.search(r"^  bool " + name + r".*$", header, re.M)[0]
                            for name in ("SupportsYCbCr444", "SupportsYCbCr422", "SupportsHDMI10Bit", "HDMIWithoutRGBDeepColor"))
        # Capability bytes from the reported MRX1120 EDID, not its identifying fields.
        cta_flags, dc_flags = 0xf2, 0x80
        if path := os.environ.get("CB1_323_EDID"):
            edid = Path(path).read_bytes()
            self.assertEqual(len(edid), 256)
            self.assertTrue(all(sum(edid[i:i+128]) % 256 == 0 for i in (0, 128)))
            ext = edid[128:]
            self.assertEqual(ext[0], 2)
            cta_flags = ext[3]
            i = 4
            while i < ext[2]:
                n = ext[i] & 31
                block = ext[i+1:i+1+n]
                if ext[i] >> 5 == 3 and block[:3] == bytes.fromhex("030c00"):
                    dc_flags = block[5]
                    break
                i += n+1
            self.assertEqual((cta_flags, dc_flags), (0xf2, 0x80))
        program = r"""
#include <cassert>
struct CTA { bool ycc444,ycc422; };
struct Vendor {
 bool supports_dc_30bit,supports_dc_36bit,supports_dc_48bit;
 bool supports_dc_y444=false;
};
const CTA* di_edid_cta_get_flags(const CTA* value){return value;}
const Vendor* di_cta_data_block_get_vendor_hdmi(const Vendor* value){return value;}
struct Display {
 bool m_ycbcr444=false,m_ycbcr422=false,m_hdmiVendorBlock=false,m_rgbDeepColor=false;
 bool m_rgb10Bit=false,m_ycbcr44410Bit=false,m_ycbcr44412Bit=false;
 GETTERS
 void Parse(const CTA* cta,const Vendor* block){CTA_CODE VENDOR_CODE}
};
int main(){
 CTA cta{bool(CTA_FLAGS&0x20),bool(CTA_FLAGS&0x10)};
 Vendor vendor{bool(DC_FLAGS&0x10),bool(DC_FLAGS&0x20),bool(DC_FLAGS&0x40)};
 Display d;d.Parse(&cta,nullptr);assert(d.SupportsYCbCr422()&&!d.HDMIWithoutRGBDeepColor());
 d.Parse(&cta,&vendor);assert(d.SupportsYCbCr422()&&d.HDMIWithoutRGBDeepColor());
 for(auto deep : {Vendor{true,false,false},Vendor{false,true,false},Vendor{false,false,true}}){
   Display x;x.Parse(&cta,&deep);x.Parse(&cta,&vendor);assert(!x.HDMIWithoutRGBDeepColor());
 }
 const Vendor rgbOnly{true,false,false,false};
 Display rgbDeep;rgbDeep.Parse(&cta,&rgbOnly);
 assert(rgbDeep.SupportsHDMI10Bit(false)&&!rgbDeep.SupportsHDMI10Bit(true));
 const Vendor both{true,false,false,true};
 Display bothDeep;bothDeep.Parse(&cta,&both);
 assert(bothDeep.SupportsHDMI10Bit(false)&&bothDeep.SupportsHDMI10Bit(true));
 CTA no422{true,false};Display x;x.Parse(&no422,&vendor);
 assert(!x.SupportsYCbCr422()&&x.SupportsYCbCr444());
}
"""
        code = (program.replace("GETTERS", getters).replace("CTA_CODE", cta)
                .replace("VENDOR_CODE", vendor).replace("CTA_FLAGS", str(cta_flags))
                .replace("DC_FLAGS", str(dc_flags)).replace("#include <cassert>", "#include <cassert>\n#include <initializer_list>"))
        self.compile_run(code)

    def test_frl_needs_consistent_defined_rates_across_hdmi_forum_blocks(self):
        root = Path(os.environ["KODI_NATIVE_SOURCE_TREE"]) / "xbmc/utils"
        source = (root / "DisplayInfo.cpp").read_text()
        header = (root / "DisplayInfo.h").read_text()
        program = r"""
#include <cassert>
#include <optional>
enum Tag { Forum, Sink };
struct Block { struct { int max_frl_rate; } scds; };
const Block* di_cta_data_block_get_vendor_hdmi_forum(const Block* b){return b;}
const Block* di_cta_data_block_get_hdmi_sink_cap(const Block* b){return b;}
struct Display {
 std::optional<int> m_maxFrlRate;
 int MaxFrlRate() const GETTER
 void Add(Tag tag, const Block* block) {
   const auto recordFrl = [this](int rate) RECORD;
   switch (tag) {
     case Forum: FORUM
     case Sink: SINK
   }
 }
};
int main(){
 assert(Display{}.MaxFrlRate()==0);
 for(auto tag : {Forum, Sink}) {
   const auto other = tag==Forum ? Sink : Forum;
   for(int a=0;a<16;++a) {
     const Block first{{a}};
     Display d; d.Add(tag,&first);
     const int valid = a>=1 && a<=6 ? a : 0;
     assert(d.MaxFrlRate()==valid);
     for(int b=0;b<16;++b) {
       const Block next{{b}};
       auto copy=d; copy.Add(other,&next); copy.Add(tag,&first);
       assert(copy.MaxFrlRate()==(a==b ? valid : 0));
     }
     d.Add(other,nullptr);
     assert(d.MaxFrlRate()==0);
   }
 }
}
"""
        self.compile_run(program.replace("GETTER", body(header, "int MaxFrlRate()"))
                         .replace("RECORD", body(source, "const auto recordFrl ="))
                         .replace("FORUM", body(source, "case DI_CTA_DATA_BLOCK_VENDOR_HDMI_FORUM:"))
                         .replace("SINK", body(source, "case DI_CTA_DATA_BLOCK_HDMI_SINK_CAP:")))

    def compile_run(self, code):
        with tempfile.TemporaryDirectory() as directory:
            src = Path(directory) / "check.cpp"
            binary = Path(directory) / ("check.exe" if os.name == "nt" else "check")
            src.write_text(code)
            build = subprocess.run(["c++", "-std=c++20", "-Wall", "-Wextra", "-Werror",
                                    str(src), "-o", str(binary)], capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stderr)
            run = subprocess.run([str(binary)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)

    def test_amd_y422_eligibility_and_atomic_color_preferences(self):
        root = Path(os.environ["KODI_NATIVE_SOURCE_TREE"]) / "xbmc"
        base = (root / "windowing/gbm/WinSystemGbm.cpp").read_text()
        header = (root / "windowing/gbm/WinSystemGbm.h").read_text()
        select = method(base, "CWinSystemGbm::ConvertedSDRBT2020Yuv422")
        yuv_requested = method(base, "CWinSystemGbm::IsYuvRequested")
        support = method(base, "CWinSystemGbm::GetSDRBT2020Support")
        enums = header[header.index("enum class ColorFormat"):header.index("class CWinSystemGbm :")]
        gamut = (root / "windowing/gbm/SDROutputGamut.h").read_text()
        guard = gamut[gamut.index("inline constexpr uint64_t SDR_HDMI_RGB8"):
                      gamut.index("constexpr unsigned SDRHDMIDepthForGuard")]
        for backend in ("GLES", "GL"):
            path = root / f"windowing/gbm/WinSystemGbm{backend}Context.cpp"
            source = path.read_text()
            stage = method(source, f"CWinSystemGbm{backend}Context::StageCB1ConnectorPreferences")
            stage = stage.replace(f"CWinSystemGbm{backend}Context", "Context")
            start = source.index("    bool transportChange = output &&")
            signal_change = source[start:source.index("    bool signalRejected = false;", start)]
            start = source.index("          SetColorimetryForOutput(&signal, false,")
            output_signal = source[start:source.index(";", start)+1]
            with self.subTest(backend=backend):
                # The implementation must use the same staged YUV selection for the signal check.
                self.assertIn('(sdrYcbcr || m_convertedSDRYuv422) ? "BT2020_YCC" : "BT2020_RGB"', source)
                self.assertIn('sdrFormat ? std::optional{sdrYcbcr}', source)
                self.assertIn('m_convertedSDRYuv422 ? "YUV 4:2:2" : "RGB"', source)
                program = r"""
#include <cassert>
#include <atomic>
#include <cstdint>
#include <memory>
#include <optional>
#include <string>
#include <string_view>
#include <map>
using std::optional;
namespace KODI::UTILS {
enum class Colorimetry { BT2020_RGB, BT2020_YCC };
}
using C=KODI::UTILS::Colorimetry;
const std::map<C,const char*> ColorimetryMap{{C::BT2020_RGB,"BT2020_RGB"},{C::BT2020_YCC,"BT2020_YCC"}};
constexpr auto COLOR_FORMAT="color format";
constexpr auto BROADCAST_RGB="Broadcast RGB";
constexpr auto SDR_BT2020_DEEP_COLOR="CB1_SDR_BT2020_DEEP_COLOR";
GUARD_FUNCTION
constexpr int QUIRK_AMD_HDR10_HDMI_AUTO_FORMAT=1;
constexpr int DVBRIDGE_GAMUT_BT2020=2,DVBRIDGE_GAMUT_BT709=1;
struct Display {
 bool y422=true,rgbDeep=false,hdmiKnown=true,rgb=true,ycc=true;
 bool SupportsYCbCr422()const{return y422;}
 bool HDMIWithoutRGBDeepColor()const{return hdmiKnown&&!rgbDeep;}
 bool SupportsColorimetry(C c)const{return c==C::BT2020_RGB?rgb:ycc;}
};
struct Connector {
 std::string type="HDMI-A";
 bool connected=true,format=true,range=true,yccTag=true;
 bool formatImmutable=false,rangeImmutable=false;
 uint64_t committed=1,guard=1,bpc=16,nativeGuard=0;
 std::string GetType() const{return type;}
 bool IsConnected()const{return connected;}
 bool SupportsProperty(std::string_view prop)const{return prop==COLOR_FORMAT?format:prop==BROADCAST_RGB?range:true;}
 optional<bool> IsPropertyImmutable(std::string_view prop)const{return prop==COLOR_FORMAT?formatImmutable:prop==BROADCAST_RGB?rangeImmutable:false;}
 optional<uint64_t> GetPropertyEnumValue(std::string_view prop,std::string_view label)const {
  if(prop==COLOR_FORMAT)return format?optional<uint64_t>{label=="YUV 4:2:2"?3u:label=="YUV 4:4:4"?2u:1u}:std::nullopt;
  if(prop=="Colorspace")return label=="BT2020_YCC"?(yccTag?optional<uint64_t>{10u}:std::nullopt):optional<uint64_t>{9u};
  return 1;
 }
 optional<uint64_t> GetPropertyValue(std::string_view prop)const {
  if(prop==SDR_BT2020_DEEP_COLOR)return guard;
  if(prop==SDR_HDMI_FORMAT)return nativeGuard;
  if(prop=="max bpc")return bpc;
  return SupportsProperty(prop)?optional<uint64_t>{prop==COLOR_FORMAT?committed:1u}:std::nullopt;
 }
};
struct DRM {virtual ~DRM()=default; Connector con;bool amd=true;unsigned modesets=0;
 bool HasQuirk(int)const{return amd;} Connector* GetConnector(){return &con;}
 void RequestModeset(){++modesets;}
 bool AddProperty(Connector*,const char*,uint64_t){return true;} };
using CDRMAtomic=DRM;
struct Info { };
ENUMS
struct CWinSystemGbm {
 enum class SDRBT2020Support{Available,Display,Driver};
 std::shared_ptr<DRM> m_DRM=std::make_shared<DRM>();
 Display disp,*m_info=&disp;
 std::atomic<bool> m_convertedSDRYuv422{false};
 ColorFormat format=ColorFormat::AUTO;
 bool strict=true,allowed=false;
 optional<uint64_t> maximum=16;
 unsigned exactDepth=0;
 uint64_t nativeLimit=0;
 unsigned SDRHDMIOutputFormat(bool = false)const{return exactDepth;}
 unsigned SDRHDMIOutputDepth()const{return SDRHDMIExactDepth(exactDepth);}
 uint64_t NativeSDRHDMIFormatGuard(unsigned format)const{
   const auto guard=SDRHDMINativeGuard(format);return guard<=nativeLimit?guard:0;
 }
 bool SDRBT2020DeepColorSupported()const{return strict;}
 optional<uint64_t> SDRBT2020MaxBpc()const{return maximum;}
 ColorFormat GetColorFormat()const{return format;}
 bool ConnectorPreferencesAllowed()const{return allowed;}
 bool IsYuvFormat(Connector&,optional<uint64_t> f)const{return f==3;}
 optional<uint64_t> RestoredConnectorProperty(const char*)const{return {};}
 struct {bool queued=false;uint64_t target=0;}m_formatRequest;
 optional<uint64_t> ConvertedSDRBT2020Yuv422()const;
 bool IsYuvRequested()const;
 SDRBT2020Support GetSDRBT2020Support(bool nativeFormat=false)const;
};
SELECT
YUV_REQUESTED
SUPPORT
struct State {
 bool captured=true,success=true,formatCaptured=true; optional<uint64_t> queued,depth,range; bool restored=false;
 uint64_t guard=0,native=0;
 bool Captured()const{return captured;}
 optional<uint64_t> Before(std::string_view name)const{return name==COLOR_FORMAT&&!formatCaptured?std::nullopt:optional<uint64_t>{0};}
 bool Stage(DRM&,bool restore,optional<uint64_t> broadcast,optional<uint64_t> format,optional<uint64_t> sdrDepth,uint64_t guardMode,uint64_t nativeMode){
   restored=restore; range=broadcast; queued=format; depth=sdrDepth; guard=guardMode; native=nativeMode; return success;
 }
};
struct Context:CWinSystemGbm {
 std::optional<bool> m_cb1LimitedRange=true;
 bool m_cb1RestoringPreferences=false,m_dvStopPending=false,m_hdrConversion=true,m_sdrConversion=true;
 optional<uint64_t> m_hdr10AutoColorFormat=0,m_cb1BroadcastRange=2;
 State m_cb1ConnectorState;
 struct {struct {struct {int gamut=2;}sdr;}policy;unsigned hdr10Reference42212=0;bool hdr10Reference44412{};}m_dvSelection;
 void SetHDR(void*){}
 optional<bool> signalOverride;
 void SetColorimetryForOutput(const int*,bool,optional<bool> yuv){signalOverride=yuv;}
 void StageSignal(){int signal=0;const auto sdrFormat=SDRHDMIOutputFormat();const bool sdrYcbcr=SDRHDMIYcbcr(sdrFormat); OUTPUT_SIGNAL}
 optional<int> m_sdrSignal=DVBRIDGE_GAMUT_BT2020;
 bool SignalChange(bool output,int gamut) {const auto sdrFormat=SDRHDMIOutputFormat();const auto sdrDepth=SDRHDMIExactDepth(sdrFormat);
   const auto nativeGuard=NativeSDRHDMIFormatGuard(sdrFormat);
   SIGNAL_CHANGE return signalChange;}
 bool StageCB1ConnectorPreferences(bool restore);
};
STAGE
int main(){
 Context d;
 assert(d.ConvertedSDRBT2020Yuv422()==3);
 assert(d.GetSDRBT2020Support()==CWinSystemGbm::SDRBT2020Support::Available);
 assert(d.StageCB1ConnectorPreferences(false));
 assert(d.m_cb1ConnectorState.queued==3 && d.m_cb1ConnectorState.depth==16 && d.m_cb1ConnectorState.range==2);
 assert(d.m_convertedSDRYuv422 && !d.IsYuvRequested());
 d.StageSignal();assert(d.signalOverride==true);
 // Changing between RGB and Y422 with an identical wide gamut must restage
 // the matching tag and request a modeset before any asynchronous commit.
 assert(d.SignalChange(true,DVBRIDGE_GAMUT_BT2020) && d.m_DRM->modesets==1);
 d.m_DRM->con.committed=3;assert(!d.SignalChange(true,DVBRIDGE_GAMUT_BT2020));
 d.m_convertedSDRYuv422=false;d.StageSignal();assert(!d.signalOverride.has_value());
 assert(d.SignalChange(true,DVBRIDGE_GAMUT_BT2020) && d.m_DRM->modesets==2);
 d.m_DRM->con.committed=1;assert(!d.SignalChange(true,DVBRIDGE_GAMUT_BT2020));
 assert(d.SignalChange(true,DVBRIDGE_GAMUT_BT709) && d.m_DRM->modesets==3);
 d.disp.rgbDeep=true;assert(!d.ConvertedSDRBT2020Yuv422());
 d.format=ColorFormat::YUV422;assert(d.ConvertedSDRBT2020Yuv422()==3);
 d.format=ColorFormat::RGB;assert(!d.ConvertedSDRBT2020Yuv422());
 d.format=ColorFormat::AUTO;d.disp.rgbDeep=false;d.disp.hdmiKnown=false;assert(!d.ConvertedSDRBT2020Yuv422());
 d.disp.hdmiKnown=true;d.m_DRM->amd=false;assert(!d.ConvertedSDRBT2020Yuv422());
 d.m_DRM->amd=false;assert(d.StageCB1ConnectorPreferences(false));d.StageSignal();assert(!d.signalOverride);
 d.m_DRM->amd=true;d.disp.y422=false;assert(!d.ConvertedSDRBT2020Yuv422());
 d.disp.y422=true;d.disp.ycc=false;assert(!d.ConvertedSDRBT2020Yuv422());
 d.disp.ycc=true;d.m_DRM->con.yccTag=false;assert(!d.ConvertedSDRBT2020Yuv422());
 d.m_DRM->con.yccTag=true;d.m_DRM->con.rangeImmutable=true;assert(!d.ConvertedSDRBT2020Yuv422());
 d.m_DRM->con.rangeImmutable=false;d.maximum.reset();assert(!d.ConvertedSDRBT2020Yuv422());
 d.maximum=16;d.m_dvSelection.policy.sdr.gamut=1;
 assert(d.StageCB1ConnectorPreferences(false));assert(!d.m_cb1ConnectorState.queued&&!d.m_convertedSDRYuv422);
 d.StageSignal();assert(!d.signalOverride.has_value());
 d.m_dvSelection.policy.sdr.gamut=2;assert(d.StageCB1ConnectorPreferences(false));assert(d.m_convertedSDRYuv422);
 d.m_cb1ConnectorState.success=false;assert(!d.StageCB1ConnectorPreferences(false));assert(!d.m_convertedSDRYuv422);
 d.m_cb1ConnectorState.success=true;d.m_cb1ConnectorState.formatCaptured=false;
 assert(!d.StageCB1ConnectorPreferences(false) && !d.m_convertedSDRYuv422);
 d.m_cb1ConnectorState.formatCaptured=true;assert(d.StageCB1ConnectorPreferences(false));
 assert(d.StageCB1ConnectorPreferences(true));assert(d.m_cb1ConnectorState.restored&&!d.m_convertedSDRYuv422);
 for (unsigned requested : {8u, 10u}) {
   d.exactDepth=requested;
   for (int gamut : {DVBRIDGE_GAMUT_BT709, DVBRIDGE_GAMUT_BT2020}) {
     d.m_dvSelection.policy.sdr.gamut=gamut;
     assert(d.StageCB1ConnectorPreferences(false));
     assert(d.m_cb1ConnectorState.queued==1 && d.m_cb1ConnectorState.depth==requested);
     assert(d.m_cb1ConnectorState.guard==SDRHDMIAMDGuard(requested) && !d.m_convertedSDRYuv422);
     d.StageSignal();assert(d.signalOverride==false);
     assert(d.SignalChange(true,gamut));
   }
 }
 assert(d.StageCB1ConnectorPreferences(true) && !d.m_cb1ConnectorState.depth);
 d.m_sdrConversion=false;assert(d.StageCB1ConnectorPreferences(false));assert(d.m_cb1ConnectorState.queued==0&&!d.m_convertedSDRYuv422);
 d.m_sdrConversion=true;
 for (unsigned depth : {0u,8u,10u}) {
   const auto requested=SDRHDMIFormatForSettings(2,depth);
   d.exactDepth=requested;
   assert(d.StageCB1ConnectorPreferences(false));
   assert(d.m_cb1ConnectorState.queued==2);
   assert(d.m_cb1ConnectorState.guard==SDRHDMIAMDGuard(requested));
   assert(d.m_cb1ConnectorState.native==0 && !d.m_convertedSDRYuv422);
   d.StageSignal();assert(d.signalOverride==true);
 }
 d.nativeLimit=6;
 d.exactDepth=SDRHDMIFormatForSettings(2,0);
 d.strict=false;
 assert(d.StageCB1ConnectorPreferences(false));
 assert(d.m_cb1ConnectorState.native==1 && !d.m_cb1ConnectorState.depth);
 assert(d.SignalChange(true,DVBRIDGE_GAMUT_BT2020));
 d.m_DRM->con.nativeGuard=1;
 assert(!d.SignalChange(true,DVBRIDGE_GAMUT_BT2020));
 assert(d.StageCB1ConnectorPreferences(true) && d.m_cb1ConnectorState.native==0);
}
"""
                code = (program.replace("ENUMS", enums).replace("GUARD_FUNCTION", guard)
                        .replace("SELECT", select)
                        .replace("YUV_REQUESTED", yuv_requested).replace("SUPPORT", support)
                        .replace("STAGE", stage).replace("SIGNAL_CHANGE", signal_change).replace("OUTPUT_SIGNAL",output_signal))
                self.compile_run(code)


if __name__ == "__main__":
    unittest.main()
