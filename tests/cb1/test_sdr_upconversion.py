"""SDR upconversion is opt in, source-aware, and has separate transport admission."""
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from test_native_video_source import TREE, body

VIDEO = TREE / "xbmc/cores/VideoPlayer/DVDCodecs/Video"

class SDRUpconversionTests(unittest.TestCase):
    def test_native_default_and_output_choices(self):
        settings = ET.parse(TREE / "system/settings/settings.xml").getroot()
        row = settings.find(".//setting[@id='dvbridge.sdrsource']")
        self.assertIsNotNone(row)
        self.assertEqual(row.findtext("default"), "0")
        self.assertEqual([o.text for o in row.findall("constraints/options/option")], ["0", "1", "2"])
        selectors = (VIDEO / "DVOutputSettings.h").read_text()
        self.assertIn("SDRSourceMode::Native", selectors)
        self.assertIn('GetInt("dvbridge.sdrsource")', selectors)
        self.assertIn("preferences.sdrSource=sdrSource", selectors)

    def test_sdr_transfer_and_color_admission(self):
        source = (VIDEO / "SDRSourceType.h").read_text()
        fn = body(source, "inline bool IsSDRExpansionColor(")
        program = r"""
#include <cassert>
extern "C" {
#include <libavutil/pixfmt.h>
}
bool valid(AVColorTransferCharacteristic transfer, AVColorSpace matrix, AVColorPrimaries primaries) BODY
int main() {
  assert(valid(AVCOL_TRC_BT709, AVCOL_SPC_BT709, AVCOL_PRI_BT709));
  assert(valid(AVCOL_TRC_SMPTE170M, AVCOL_SPC_SMPTE170M, AVCOL_PRI_SMPTE170M));
  assert(valid(AVCOL_TRC_BT2020_10, AVCOL_SPC_BT2020_NCL, AVCOL_PRI_BT2020));
  assert(valid(AVCOL_TRC_UNSPECIFIED, AVCOL_SPC_UNSPECIFIED, AVCOL_PRI_BT709));
  assert(!valid(AVCOL_TRC_SMPTE2084, AVCOL_SPC_BT2020_NCL, AVCOL_PRI_BT2020));
  assert(!valid(AVCOL_TRC_ARIB_STD_B67, AVCOL_SPC_BT2020_NCL, AVCOL_PRI_BT2020));
  assert(!valid(AVCOL_TRC_LINEAR, AVCOL_SPC_BT709, AVCOL_PRI_BT709));
  assert(!valid(AVCOL_TRC_BT709, AVCOL_SPC_BT2020_CL, AVCOL_PRI_BT2020));
}
""".replace("BODY", fn)
        import os
        prefix = Path(os.environ["FFMPEG_TEST_PREFIX"])
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "test"
            build = subprocess.run(["c++","-std=c++20","-I"+str(prefix/"include"),"-x","c++","-","-o",str(exe)], input=program,text=True,capture_output=True)
            self.assertEqual(build.returncode,0,build.stderr)
            subprocess.run([str(exe)],check=True)

    def test_transport_and_source_are_independent(self):
        decision = (VIDEO / "DVOutputSelection.h").read_text()
        branch = body(decision, "inline OutputSelection SelectSDRExpansionOutput(")
        self.assertIn("caps.isSDR", branch)
        self.assertIn("caps.HDR10DepthLimited()", branch)
        self.assertIn("caps.nativeDV", branch)
        self.assertIn("caps.hdr10", branch)
        self.assertIn("OutputRoute::HDR10", branch)
        self.assertIn("OutputRoute::NativeDV", branch)
        self.assertIn("OutputRoute::Vanilla", branch)
        for api in ("GL", "GLES"):
            ctx=(TREE / f"xbmc/windowing/gbm/WinSystemGbm{api}Context.cpp").read_text()
            self.assertIn("IsSDRExpansionSource", ctx)
            self.assertIn("ConfigureHDR10Conversion", ctx)
            self.assertIn("sdrInput", ctx)
            self.assertIn("m_dvBridge->PlayerLed() || layer.sdrInput", ctx)
        renderer=(TREE/"xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp").read_text()
        self.assertIn("dvbridge_prepare_sdr_expansion(", renderer)
        self.assertIn("dvbridge_render_sdr_hdr10(", renderer)
        menu=(TREE/"xbmc/dialogs/DVPlaybackModes.cpp").read_text()
        self.assertIn("dvbridge.sdrplaybackchoice", menu)
        self.assertIn("active.sdrSource", menu)

    def test_postprocessed_sdr_presentation_identity_and_mixed_cadence(self):
        source = (VIDEO / "SDRSourceType.h").read_text()
        plain = body(source, "inline bool IsPlainSDRSource(")
        eligible = body(source, "inline bool IsSDRExpansionSource(")
        bind = body(source, "inline void BindSDRPresentation(")
        color = body(source, "inline bool IsSDRExpansionColor(")
        program = r"""
#include <cassert>
#include <cstdint>
#include <string>
extern "C" {
#include <libavutil/pixfmt.h>
#include <libavutil/avutil.h>
}
enum class StreamHdrType { HDR_TYPE_NONE, HDR_TYPE_HDR10, HDR_TYPE_DOLBYVISION };
constexpr unsigned DVP_FLAG_INTERLACED=1;
struct SourceBinding { uint64_t stream=0,picture=0,revision=0; };
struct SourceOwner { uint64_t picture=0,revision=1; SourceBinding NextPicture(){return {1,++picture,revision};} };
struct VideoPicture {
  StreamHdrType hdrType=StreamHdrType::HDR_TYPE_NONE;
  struct {unsigned profile=0;} doviSourceInfo;
  struct {bool Data()const{return false;}} doviMetadata;
  bool doviRpu=false,sdrExpansionBlocked=false;
  std::string stereoMode="mono";
  unsigned iFlags=DVP_FLAG_INTERLACED,colorBits=8;
  AVColorTransferCharacteristic color_transfer=AVCOL_TRC_BT709;
  AVColorSpace color_space=AVCOL_SPC_BT709;
  AVColorPrimaries color_primaries=AVCOL_PRI_BT709;
  int64_t doviSourcePts=40000;
  double pts=40000;
  SourceBinding doviSourceBinding{};
};
bool IsSDRExpansionColor(AVColorTransferCharacteristic transfer,AVColorSpace matrix,AVColorPrimaries primaries) COLOR
bool IsPlainSDRSource(const VideoPicture& picture) PLAIN
bool IsSDRExpansionSource(const VideoPicture& picture) ELIGIBLE
void BindSDRPresentation(VideoPicture& picture,SourceOwner& owner,bool& streamBlocked) BIND
int main(){
  SourceOwner owner;bool blocked=false;
  VideoPicture decoded;
  assert(!IsSDRExpansionSource(decoded));
  // VAAPI emits two progressive field outputs from one decoded source PTS.
  auto top=decoded,bottom=decoded;top.iFlags=0;bottom.iFlags=0;bottom.pts+=20000;
  BindSDRPresentation(top,owner,blocked);BindSDRPresentation(bottom,owner,blocked);
  assert(IsSDRExpansionSource(top)&&IsSDRExpansionSource(bottom)&&!blocked);
  assert(top.doviSourceBinding.picture==1&&bottom.doviSourceBinding.picture==2);
  assert(top.doviSourcePts==bottom.doviSourcePts&&top.pts!=bottom.pts);
  auto progressive=top;progressive.doviSourcePts+=40000;BindSDRPresentation(progressive,owner,blocked);
  assert(IsSDRExpansionSource(progressive)&&progressive.doviSourceBinding.picture==3);
  auto again=decoded;again.iFlags=0;BindSDRPresentation(again,owner,blocked);
  assert(IsSDRExpansionSource(again)&&again.doviSourceBinding.picture==4);
  // Only an output that is still interlaced blocks expansion for this stream.
  auto raw=decoded;BindSDRPresentation(raw,owner,blocked);
  assert(blocked&&!IsSDRExpansionSource(raw)&&raw.doviSourceBinding.picture==5);
  auto later=progressive;BindSDRPresentation(later,owner,blocked);
  assert(!IsSDRExpansionSource(later));
  ++owner.revision;BindSDRPresentation(later,owner,blocked);
  assert(!IsSDRExpansionSource(later)&&later.doviSourceBinding.revision==2);
  auto hdr=top;hdr.hdrType=StreamHdrType::HDR_TYPE_HDR10;hdr.doviSourceBinding={9,8,7};
  BindSDRPresentation(hdr,owner,blocked);assert(hdr.doviSourceBinding.stream==9);
  auto next=top;blocked=false;BindSDRPresentation(next,owner,blocked);assert(IsSDRExpansionSource(next));
  auto unknown=decoded;unknown.iFlags=0;unknown.doviSourcePts=AV_NOPTS_VALUE;
  BindSDRPresentation(unknown,owner,blocked);assert(unknown.doviSourceBinding.picture==0);
}
""".replace("PLAIN",plain).replace("ELIGIBLE",eligible).replace("BIND",bind).replace("COLOR",color)
        import os
        prefix=Path(os.environ["FFMPEG_TEST_PREFIX"])
        with tempfile.TemporaryDirectory() as tmp:
            exe=Path(tmp)/"mixed"
            build=subprocess.run(["c++","-std=c++20","-I"+str(prefix/"include"),"-x","c++","-","-o",str(exe)],input=program,text=True,capture_output=True)
            self.assertEqual(build.returncode,0,build.stderr)
            subprocess.run([str(exe)],check=True)
        codec=(VIDEO/"DVDVideoCodecFFmpeg.cpp").read_text()
        final=body(codec,"CDVDVideoCodec::VCReturn CDVDVideoCodecFFmpeg::GetPicture(")
        pre=body(codec,"bool CDVDVideoCodecFFmpeg::GetPictureCommon(")
        self.assertIn("BindSDRPresentation",final)
        self.assertNotIn("BindSDRPresentation",pre)
        self.assertNotIn("IsSDRExpansionSource",pre)
        menu=(TREE/"xbmc/dialogs/DVPlaybackModes.cpp").read_text()
        self.assertIn("const bool sdrSource=!settingsMenu && nativeSource==StreamHdrType::HDR_TYPE_NONE;",menu)
