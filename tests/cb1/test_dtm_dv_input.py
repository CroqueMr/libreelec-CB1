from pathlib import Path
import os
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET


def read(file):
    tree = os.environ.get("KODI_NATIVE_SOURCE_TREE")
    if not tree:
        raise unittest.SkipTest("requires unpacked and patched Kodi")
    return (Path(tree) / file).read_text()

ENGINE = "xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp"
WINDOW = "xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp"
RUNTIME = "xbmc/cores/VideoPlayer/CB1ToneCurveRuntime.h"

class DolbyVisionInputCurves(unittest.TestCase):
    def test_active_circuits_match_presented_output(self):
        from test_native_video_source import TREE, body
        code = read("xbmc/dialogs/DVPlaybackModes.cpp")
        signature = "bool CircuitPresented(CurveCircuit circuit, const VideoProcessingInfo& video)"
        presented = body(code, signature + "\n{")
        adaptive = "\n".join(signature+" "+body(code,signature) for signature in (
            "bool AdaptiveParent(CurveCircuit circuit)", "int AdaptiveLabel(CurveCircuit circuit)"))
        active = code[code.index("std::optional<CurveCircuit> ActiveCurveCircuit("):
                      code.index("bool CircuitPresented(")]
        program = r"""
#include "cores/VideoProcessingInfo.h"
#include "cores/VideoPlayer/CB1ToneCurveChoices.h"
#include <cassert>
using CB1::ToneCurves::CurveSource;
using CB1::ToneCurves::CurveCircuit;
ADAPTIVE
enum class StreamHdrType { HDR_TYPE_NONE, HDR_TYPE_HDR10, HDR_TYPE_HDR10PLUS,
                           HDR_TYPE_HLG, HDR_TYPE_DOLBYVISION };
namespace DVBRIDGE
{
struct OutputPreferences
{
  int sdrSource{}, hdr10Source{}, hdr10PlusSource{}, hlgSource{}, method{};
  OutputMode output{OutputMode::Standard};
  bool hdr10TransportFallback{};
};
}
ACTIVE
struct CDVPlaybackInfo { enum { SDR=32 }; };
enum { AVCOL_TRC_SMPTE2084=16, AVCOL_TRC_ARIB_STD_B67=18 };
enum { DVBRIDGE_MODE_STANDARD=1, DVBRIDGE_MODE_HDR10_BASIC=2, DVBRIDGE_MODE_HDR10_EXPERT=3, DVBRIDGE_MODE_MASTER_REFERENCE=5, DVBRIDGE_MODE_HDR10PLUS=6 };
SIGNATURE BODY
void TestProjectorFallback();
int main()
{
  TestProjectorFallback();
  VideoProcessingInfo v{};
  v.output.stream=1; v.output.revision=3;
  v.output.flags=CDVPlaybackInfo::SDR;
  v.outputType=VideoOutputType::SDR;
  v.output.sdrSource=VideoSdrSource::HLG;
  assert(CircuitPresented(CurveCircuit::HlgToSdr,v));
  assert(!CircuitPresented(CurveCircuit::Hdr10PlusToSdr,v));
  // Only a new accepted picture may change the acknowledged source.
  v.output.sdrSource=VideoSdrSource::HDR10Plus;
  assert(!CircuitPresented(CurveCircuit::HlgToSdr,v));
  assert(CircuitPresented(CurveCircuit::Hdr10PlusToSdr,v));
  v.output.sdrSource=VideoSdrSource::Unknown;
  assert(!CircuitPresented(CurveCircuit::HlgToSdr,v));
  assert(!CircuitPresented(CurveCircuit::Hdr10PlusToSdr,v));
  v.profile=7; v.output.effective=DVBRIDGE_MODE_STANDARD;
  v.outputType=VideoOutputType::DolbyVision;
  assert(CircuitPresented(CurveCircuit::DvToDvReference,v));
  assert(!CircuitPresented(CurveCircuit::DvToDvMaster,v));
  v.output.effective=DVBRIDGE_MODE_MASTER_REFERENCE;
  assert(CircuitPresented(CurveCircuit::DvToDvMaster,v));
  assert(!CircuitPresented(CurveCircuit::DvToDvReference,v));
  v.profile=0;
  assert(!CircuitPresented(CurveCircuit::DvToDvMaster,v));
  v.informationGeneration=2; v.output.flags=0; v.tags.transfer=1; v.outputType=VideoOutputType::SDR;
  assert(CircuitPresented(CurveCircuit::SdrDefault,v));
  assert(!CircuitPresented(CurveCircuit::Hdr10Native,v));
  v.tags.transfer=AVCOL_TRC_SMPTE2084; v.outputType=VideoOutputType::HDR10;
  assert(CircuitPresented(CurveCircuit::Hdr10Native,v));
  assert(!CircuitPresented(CurveCircuit::SdrDefault,v));
}

void TestProjectorFallback()
{
  const auto source = StreamHdrType::HDR_TYPE_DOLBYVISION;
  DVBRIDGE::OutputPreferences prefs;
  prefs.output = DVBRIDGE::OutputMode::MasterReference;
  assert(ActiveCurveCircuit(source, prefs) == CurveCircuit::DvToDvMaster);
  prefs.output = DVBRIDGE::OutputMode::PlayerLed;
  assert(ActiveCurveCircuit(source, prefs) == CurveCircuit::DvToLldv);
  prefs.hdr10TransportFallback = true;
  for (auto requested : {DVBRIDGE::OutputMode::MasterReference, DVBRIDGE::OutputMode::PlayerLed})
  {
    prefs.output = requested;
    const auto active = ActiveCurveCircuit(source, prefs);
    assert(active == CurveCircuit::DvToHdr10);
    VideoProcessingInfo v{};
    v.output.effective = DVBRIDGE_MODE_HDR10_BASIC;
    v.outputType = VideoOutputType::HDR10;
    assert(!CircuitPresented(*active, v));
    v.output.stream = 1;
    v.output.revision = 3;
    v.outputType = VideoOutputType::DolbyVision;
    assert(!CircuitPresented(*active, v));
    v.outputType = VideoOutputType::HDR10;
    assert(CircuitPresented(*active, v));
  }
  assert(ActiveCurveCircuit(StreamHdrType::HDR_TYPE_NONE, prefs) == CurveCircuit::SdrDefault);
}
""".replace("ADAPTIVE",adaptive).replace("ACTIVE", active).replace("SIGNATURE", signature).replace("BODY", presented)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "presented.cpp").write_text(program, encoding="utf-8")
            build = subprocess.run(["c++", "-std=c++20", "-I" + str(TREE / "xbmc"),
                                    str(root / "presented.cpp"), "-o", str(root / "presented")],
                                   capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stderr)
            subprocess.run([str(root / "presented")], check=True)
        self.assertIn("output.sdrSource = m_pendingSdrSource;", read(ENGINE))
        self.assertIn("accepted.sdrSource=output.sdrSource;",
                      read("xbmc/cores/VideoPlayer/DVDCodecs/Video/DVProcessingInfo.h"))

    def test_dynamic_input_sdr_curves_keep_the_existing_policy(self):
        dialog = read("xbmc/dialogs/DVPlaybackModes.cpp")
        window = read(WINDOW)
        settings = ET.fromstring(read("system/settings/settings.xml"))
        action = settings.find(".//setting[@id='dvbridge.circuitprofiles']")
        self.assertIsNotNone(action)
        self.assertIsNone(action.find("dependencies"))
        self.assertIn("ShowCircuitProfiles()", dialog)
        self.assertIn('CircuitProfileChoices(list["assignments"])', dialog)
        for source, mode, circuit in (
            ("hlg", "2", "HlgToSdr"),
            ("hdr10plus", "4", "Hdr10PlusToSdr"),
        ):
            self.assertIsNone(settings.find(f".//setting[@id='dvbridge.{source}defaultcurve']"))
            registry = read("xbmc/cores/VideoPlayer/CB1ToneCurveChoices.h")
            source_name = "Hlg" if source == "hlg" else "Hdr10Plus"
            self.assertIn(f"PlaybackChoice{{CurveSource::{source_name}, {mode}, 0, 41130, CurveCircuit::{circuit}", registry)
        self.assertIn("HasCurveChoice(*sdrCircuit, preferences)", window)
        self.assertIn("authoredDV && m_hdrConversion && !m_sdrConversion", window)
        self.assertIn("playerLedCurveRequested = m_dvSelection.route == DVBRIDGE::OutputRoute::PlayerLed", window)
        self.assertIn("(authoredDV || !layer.sourceInfo.profile)", window)
        self.assertIn("policy.lldv_edid_generation == m_dvSelection.lldvEdidGeneration", window)
        self.assertIn("HasCurveChoice(lldvCurve, preferences)", window)

    def test_rpu_and_fel_stay_on_the_original_render_path(self):
        code = read(WINDOW)
        for statement in (
            "const bool authoredDV = layer.sourceInfo.profile && metadata.Data();",
            "if (m_dvSelection.curve && !authoredDV)",
            "PrepareHardwareFrame(layer, enhancement, enhancementBinding,",
            "metadata, geometry, preferences,",
            "authoredCurve ? &*authoredCurve : nullptr, authoredCurveName"
        ):
            self.assertTrue(statement in code, statement)
        implementation = read(ENGINE)
        self.assertTrue("enhancementBinding != base.binding" in implementation)
        self.assertTrue("frame,metadata.Data(),metadata.Size(),ptsSeconds,elPts,geometry" in implementation)

    def test_attachment_follows_three_accepted_policy_targets(self):
        code = read(WINDOW)
        for statement in (
            "SourceSdrCurve(authoredDV, layer.sourceInfo.profile != 0,",
            "PlaybackCurve(CurveSource::Dv, 1, 0)",
            "PlaybackCurve(CurveSource::Dv, 1, 1)",
            "dvbridge_sdr_target(&policy.sdr, &peak, &gamma, &black)",
            "m_hdr10Session->target.hdr.max_luma",
            "policy.tv.peak_nits",
            "policy.expert_black_nits",
            "RunningCurves::Get().ConfiguredCurve(*circuit, config, preferences, authoredCurveName)"
        ):
            self.assertTrue(statement in code, statement)
        runtime = read(RUNTIME)
        self.assertTrue("ApplyCurvePoints(config, *curve, true, circuit, preferences.fixedTonePeak.nits)" in runtime)
        self.assertTrue("preferences.curveChoices[signature - CIRCUITS.data()]" in runtime)

    def test_single_correction_in_each_existing_variant(self):
        implementation = read(ENGINE)
        for fn in ("hdr10_direct", "hdr10_rgb", "hdr10_policy_direct", "hdr10_policy_rgb",
                   "sdr_policy_direct", "sdr_policy_resolve"):
            self.assertTrue("dvbridge_render_" + fn + "_curve(" in implementation, fn)
        self.assertTrue("activeCurve->revision = revision" in implementation)
        self.assertTrue("sameTransaction &&" in implementation)
        self.assertTrue("if (!m_pendingSourceInfo.profile)" in implementation)

    def test_adjusted_basic_uses_the_same_mastering_and_clears_obsolete_light_levels(self):
        code = read(WINDOW)
        self.assertTrue("const bool adjusted = m_dvBridge->HasPreparedToneCurve();" in code)
        self.assertTrue("adjusted ? 0 : metadata.max_cll, adjusted ? 0 : metadata.max_fall" in code)
        self.assertTrue("m_hdr10BasicSignal->lightMetadata = {signal[2], signal[3]};" in code)
        self.assertTrue("guardedCurve || authoredHDR10" in code)
        self.assertTrue("SetHDR(m_hdr10BasicSignal.get())" in code)

if __name__ == "__main__":
    unittest.main()
