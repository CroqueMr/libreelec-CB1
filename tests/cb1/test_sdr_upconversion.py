"""SDR upconversion is opt in, source-aware, and has separate transport admission."""
from pathlib import Path
import os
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
        self.assertEqual([o.text for o in row.findall("constraints/options/option")], ["0", "2", "7", "8"])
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
        self.assertIn("dvbridge_prepare_sdr_expansion_curve(", renderer)
        self.assertIn("dvbridge_render_sdr_hdr10_curve(", renderer)
        menu=(TREE/"xbmc/dialogs/DVPlaybackModes.cpp").read_text()
        self.assertIn("dvbridge.sdrplaybackchoice", menu)
        self.assertIn("active.sdrSource", menu)
        managed = body(renderer, "CDVBridgeGLES::FrameStatus CDVBridgeGLES::PrepareCurveFrame(")
        self.assertLess(managed.index("m_pendingExpansion = false"), managed.index("ImportDVLayer("))
        self.assertIn("ImportDVLayer(&imported,m_gl->gpu,base,nullptr,true)", managed)

    def test_curve_waits_for_previous_dv_policy(self):
        renderer = (TREE / "xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp").read_text()
        managed = body(renderer, "CDVBridgeGLES::FrameStatus CDVBridgeGLES::PrepareCurveFrame(")
        admission = managed[1:managed.index("BeginDiagnosticStream(")]
        program = r"""
#include <cassert>
enum Status { DVBRIDGE_DV_FAILED, DVBRIDGE_DV_BUSY, DVBRIDGE_DV_IDLE };
enum class FrameStatus { Failed, Busy, Unsupported, Ready };
struct Context {
  int releases = 0, polls = 0;
  void SourceReadComplete() { ++releases; }
  Status Poll() { ++polls; return DVBRIDGE_DV_IDLE; }
};
struct Layer {
  bool lease = true;
  struct Binding { bool Valid() const { return true; } } binding;
};
Status dvbridge_render_dv_policy_poll(Status* status) { return *status; }
struct Bridge {
  Status status = DVBRIDGE_DV_BUSY;
  Status* m_renderer = &status;
  bool m_scanout = true, m_dvPolicyActive = true;
  Context context;
  Context* m_context = &context;
  FrameStatus prepare(const Layer& base) {
    ADMISSION
    return FrameStatus::Ready;
  }
};
int main() {
  Bridge b;
  assert(b.prepare({}) == FrameStatus::Busy);
  assert(b.m_dvPolicyActive && !b.context.releases && !b.context.polls);
  b.status = DVBRIDGE_DV_IDLE;
  assert(b.prepare({}) == FrameStatus::Ready);
  assert(!b.m_dvPolicyActive && b.context.releases == 1 && b.context.polls == 1);
  b.status = DVBRIDGE_DV_FAILED;
  assert(b.prepare({}) == FrameStatus::Ready);
  assert(b.context.releases == 1 && b.context.polls == 2);
  b.m_dvPolicyActive = true;
  assert(b.prepare({}) == FrameStatus::Failed);
  assert(b.m_dvPolicyActive && b.context.releases == 1 && b.context.polls == 2);
}
""".replace("ADMISSION", admission)
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "curve_retirement"
            subprocess.run(["c++", "-std=c++20", "-x", "c++", "-", "-o", str(exe)],
                           input=program, text=True, check=True)
            subprocess.run([str(exe)], check=True)

    def test_expansion_profiles_reach_the_same_surface_and_keep_raw_wrappers(self):
        engine = Path(os.environ["CB1_TEST_ENGINE"]) / "src"
        window = (TREE / "xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp").read_text()
        expansion = body(window, "if (layer.sdrInput && !m_dvSelection.curve")
        self.assertIn("dv ? CurveCircuit::SdrExpansionDv : CurveCircuit::SdrExpansionHdr10", expansion)
        self.assertIn("HasCurveChoice(circuit, preferences)", expansion)
        self.assertIn("BaseCurveConfig(false, true, preferences)", expansion)
        self.assertIn("config.target_nits = dv ? 600 : 1000;", expansion)
        self.assertIn("config.gamut = DVBRIDGE_GAMUT_BT2020;", expansion)
        self.assertIn("circuit, config, preferences, authoredCurveName", expansion)
        prepare = body(window[window.index("if (layer.sdrInput && !m_dvSelection.curve"):], "const auto prepare =")
        self.assertIn("PrepareHardwareFrame(", prepare)
        self.assertIn("authoredCurve ? &*authoredCurve : nullptr, authoredCurveName", prepare)

        renderer = (TREE / "xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp").read_text()
        hardware = body(renderer, "CDVBridgeGLES::FrameStatus CDVBridgeGLES::PrepareHardwareFrame(")
        self.assertIn("return PrepareFrame(base,nullptr,metadata,geometry,preferences,allowPacked,selected,allowAsync,", hardware)
        self.assertIn("curve,curveName);", hardware)
        hardware = body(renderer, "CDVBridgeGLES::FrameStatus CDVBridgeGLES::PrepareFrame(")
        expansion = body(hardware, "if (expansion)")
        self.assertIn("dvbridge_render_sdr_hdr10_curve(", expansion)
        self.assertIn("&bl.frame,base.pts,geometry,dtm", expansion)
        self.assertIn("dvbridge_prepare_sdr_expansion_curve(", expansion)
        self.assertIn("&bl.frame,base.pts,true,&pq,&description,dtm", expansion)
        self.assertIn("activeCurve->revision = revision;", hardware)
        self.assertIn("m_pendingCurveId = activeCurve->profile_id;", hardware)
        self.assertIn("m_pendingCurveRevision = activeCurve->profile_revision;", hardware)
        self.assertIn("m_pendingIdentity = {base.binding.stream,base.binding.picture,revision};", hardware)
        self.assertIn("m_pendingExpansionL1L3={raw.l1_min,raw.l1_max,raw.l1_avg", expansion)

        bridge = (engine / "dvbridge_render.c").read_text()
        raw_dv = body(bridge, "enum cb1_ai_status dvbridge_prepare_sdr_expansion(")
        self.assertIn("dvbridge_prepare_sdr_expansion_curve(r,id,source,pts,dv,pq,description,NULL)", raw_dv)
        raw_hdr = body(bridge, "bool dvbridge_render_sdr_hdr10(")
        self.assertIn("dvbridge_render_sdr_hdr10_curve(r,policy,id,source,pts,geometry,NULL)", raw_hdr)
        adjusted_dv = body(bridge, "enum cb1_ai_status dvbridge_prepare_sdr_expansion_curve(")
        self.assertIn("cb1_sdr_expansion_prepare_peak(&r->sdr_expansion,r->gpu,r->renderer,id,", adjusted_dv)
        self.assertIn("source,pts,dv,pq,description,profile,r->studio_peak", adjusted_dv)
        self.assertIn("if(status==CB1_AI_INCOMPATIBLE && retire_failed_studio_peak(r))", adjusted_dv)
        self.assertIn("cb1_sdr_expansion_prepare_curve(&r->sdr_expansion,r->gpu,r->renderer,id,", adjusted_dv)
        self.assertIn("source,pts,dv,pq,description,profile);", adjusted_dv)
        adjusted_hdr = body(bridge, "bool dvbridge_render_sdr_hdr10_curve(")
        self.assertIn("(profile && profile->revision!=id->revision)", adjusted_hdr)
        self.assertIn("dvbridge_prepare_sdr_expansion_curve(r,id,source,pts,false,&pq,NULL,profile)", adjusted_hdr)
        self.assertIn("cb1_sdr_expansion_hdr10_into_peak(&r->sdr_expansion,r->gpu,r->renderer,source,r->rgb,&pq,", adjusted_hdr)
        self.assertIn("if(!ok && retire_failed_studio_peak(r))", adjusted_hdr)
        self.assertIn("cb1_sdr_expansion_hdr10_into_curve(&r->sdr_expansion,r->gpu,r->renderer,source,r->rgb,&pq,profile)", adjusted_hdr)

        gpu = (engine / "cb1_sdr_expansion.c").read_text()
        wrapper = body(gpu, "enum cb1_ai_status cb1_sdr_expansion_prepare_curve(")
        self.assertIn("cb1_sdr_expansion_prepare_peak(ptr,gpu,renderer,id,source,pts,dv,pq,description,profile,NULL,NULL)", wrapper)
        prepared = body(gpu, "enum cb1_ai_status cb1_sdr_expansion_prepare_peak(")
        self.assertLess(prepared.index("convert(renderer,source,dv,s->image,&s->frame,profile"),
                        prepared.index("(dv && !measure(s))"))
        self.assertIn("pl_tex input=s->image;", body(gpu, "static bool measure("))
        self.assertIn("s->profile_revision!=profile->profile_revision", prepared)

        menu = (TREE / "xbmc/dialogs/DVPlaybackModes.cpp").read_text()
        target = body(menu, "double CurveTarget(")
        self.assertRegex(target, r"SdrExpansionHdr10\)\s+return 1000;")
        self.assertRegex(target, r"SdrExpansionDv\)\s+return 600;")
        presented = body(menu, "bool CircuitPresented(CurveCircuit circuit, const VideoProcessingInfo& video)\n{")
        self.assertIn("video.output.sdrExpanded && video.outputType ==", presented)
        self.assertIn("circuit == CurveCircuit::SdrExpansionDv ? VideoOutputType::DolbyVision : VideoOutputType::HDR10", presented)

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
        final=body(codec,"CDVDVideoCodec::VCReturn CDVDVideoCodecFFmpeg::GetPairedPicture(")
        pre=body(codec,"bool CDVDVideoCodecFFmpeg::GetPictureCommon(")
        self.assertIn("BindSDRPresentation",final)
        self.assertNotIn("BindSDRPresentation",pre)
        self.assertNotIn("IsSDRExpansionSource",pre)
        menu=(TREE/"xbmc/dialogs/DVPlaybackModes.cpp").read_text()
        self.assertIn("const bool sdrSource=!settingsMenu && nativeSource==StreamHdrType::HDR_TYPE_NONE;",menu)
