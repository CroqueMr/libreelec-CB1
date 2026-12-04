"""Run private generated-curve admission against saved lab assignments and the actual capture decision."""
from pathlib import Path
import json
import subprocess
import tempfile
import unittest

from test_native_video_source import TREE, body
from test_ai_reentry import execute


class PrivateGeneratedAdmissionTests(unittest.TestCase):
    def test_queue_and_renderer_use_the_same_curve_admission(self):
        renderer = (TREE / 'xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp').read_text()
        queue = body(renderer, 'HDR10AISource::Decision CDVBridgeGLES::Context::PrepareHDR10AIQueue(')
        self.assertLess(queue.index('GeneratedDVCircuit('), queue.index('HasCurveChoice(*circuit'))
        self.assertLess(queue.index('HasCurveChoice(*circuit'), queue.index('ConfiguredCurve(*circuit'))
        source = body(renderer, 'bool CDVBridgeGLES::Context::HDR10AICurveSourceMatches(')
        self.assertIn('GeneratedDVCircuit(', source)
        correction = body(renderer, 'const pl_frame* CDVBridgeGLES::Context::CorrectHDR10AI(')
        self.assertLess(correction.index('if (!curve) return &source;'), correction.index('cb1_hdr10_ai_curve_render('))
        window = (TREE / 'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text()
        refusal = body(window, 'bool CWinSystemGbmGLESContext::RejectGeneratedDVCurve(')
        self.assertLess(refusal.index('GeneratedDVCircuit('), refusal.index('FinishOutputCurveSwitch('))

    def test_saved_profiles_share_menu_and_lookahead_admission(self):
        video = TREE / 'xbmc/cores/VideoPlayer'
        runtime = (video / 'CB1ToneCurveRuntime.h').read_text()
        settings = (video / 'DVDCodecs/Video/DVOutputSettings.h').read_text()
        capture = body((video / 'VideoRenderers/LinuxRendererGLES.cpp').read_text(),
                       'CLinuxRendererGLES::CaptureHDR10AIQueue(')
        capture = capture[capture.index('const auto preferences ='):capture.index('for (const auto idx : queue)')]
        capture = capture[capture.index(';') + 1:]
        mode = 'enum class HDR10SourceMode : int'
        functions = runtime[runtime.index('inline std::optional<CurveCircuit> GeneratedDVCircuit'):
                            runtime.index('inline std::string ProfileFile()')]
        program = """
#include "cores/VideoPlayer/CB1ToneCurveChoices.h"
#include "cores/VideoPlayer/CB1StudioLiveEdit.h"
#include <cassert>
#include <iostream>
using namespace CB1::ToneCurves;
namespace DVBRIDGE {
""" + mode + body(settings, mode) + """;
struct OutputPreferences { HDR10SourceMode hdr10Source; decltype(Snapshot::assignments) curveChoices; CB1::Studio::FrameDraft studioDraft{}; };
}
namespace CB1::ToneCurves {
""" + functions + """
}
enum class StreamHdrType { HDR_TYPE_HDR10, HDR_TYPE_HLG, HDR_TYPE_HDR10PLUS };
struct Head { StreamHdrType hdrType; };
struct Window { bool metadata; bool HDR10AIMetadataOnly() const { return metadata; } };
bool metadataOnly(const Head* head, const Window* window, const DVBRIDGE::OutputPreferences& preferences) {
""" + capture + """
  return metadataOnly;
}
int main(int argc, char** argv) {
  using Mode = DVBRIDGE::HDR10SourceMode;
  assert(argc == 2 && CIRCUITS.size() == 24);
  Library library(argv[1]);
  Snapshot current;
  assert(library.Read(current));
  const std::array expected{CurveCircuit::Hdr10ToDv, CurveCircuit::HlgToDv, CurveCircuit::Hdr10PlusToDv};
  const std::array sources{CurveSource::Hdr10, CurveSource::Hlg, CurveSource::Hdr10Plus};
  const std::array types{StreamHdrType::HDR_TYPE_HDR10, StreamHdrType::HDR_TYPE_HLG, StreamHdrType::HDR_TYPE_HDR10PLUS};
  bool valid = true;
  for (unsigned i = 0; i < expected.size(); ++i) {
    const bool plus = i == 2;
    const bool hlg = i == 1;
    const Mode mode = plus ? Mode::HDR10PlusDV : Mode::ReferenceDV;
    const auto id = expected[i];
    assert(static_cast<unsigned>(id) == 17+i && current.Assigned(id)->id == 25);
    const auto publicCurve = PlaybackCurve(sources[i], static_cast<int>(mode));
    const auto candidate = GeneratedDVCircuit(plus, hlg, mode);
    assert(!GeneratedDVCircuit(plus, hlg, Mode::Native));
    assert(!GeneratedDVCircuit(plus, hlg, Mode::EnhancedDV));
    assert(!GeneratedDVCircuit(plus, hlg, plus ? Mode::ReferenceDV : Mode::HDR10PlusDV));
    const DVBRIDGE::OutputPreferences saved{mode, current.assignments}, none{mode, {}};
    const bool bound = candidate && HasCurveChoice(*candidate, saved);
    assert(!(candidate && HasCurveChoice(*candidate, none)));
    const Head head{types[i]};
    const Window one{true}, full{false};
    assert(metadataOnly(&head, &one, none) && !metadataOnly(&head, &full, saved));
    const bool only = metadataOnly(&head, &one, saved);
    valid &= candidate == publicCurve && only == !(plus && publicCurve);
    std::cout << Describe(id)->key << " persisted=25 public=" << bool(publicCurve)
              << " runtimeCandidate=" << bound << " metadataOnly=" << only << '\\n';
  }
  assert(library.Assign(CurveCircuit::DvToHdr10, 25) == Result::Ok && library.Read(current));
  for (const auto id : expected) assert(current.Assigned(id)->id == 25);
  return valid ? 0 : 3;
}
"""
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            profile = work / 'profile.json'
            profile.write_text(json.dumps({
                'version': 2,
                'curves': [{'id': 25, 'revision': 3, 'route': 3, 'name': 'Film',
                            'targetNits': 1000, 'points': [[0, 0], [100, 80], [10000, 1000]]}],
                'assignments': dict.fromkeys(('hdr10-dv', 'hlg-dv', 'hdr10plus-dv'), 25),
            }))
            cpp = work / 'check.cpp'
            cpp.write_text(program)
            exe = work / 'check'
            subprocess.run(['g++', '-std=c++20', '-Wall', '-Wextra', '-Werror',
                            '-I', str(TREE / 'xbmc'), str(cpp), '-lpcre2-8', '-ltinyxml2', '-o', str(exe)], check=True)
            subprocess.run([str(exe), str(profile)], check=True)

    def test_vaapi_admits_generated_processing_without_regressing_p012_or_range(self):
        video = TREE / "xbmc/cores/VideoPlayer"
        source = (video / "VideoRenderers/HwDecRender/RendererVAAPIGLES.cpp").read_text()
        layer = body(source, "bool CRendererVAAPIGLES::BuildDVBridgeLayer(")
        pre = layer[layer.index("if (hdr10 && source.hdrType"):layer.index("  layer.scalingMethod")]
        generated = layer[layer.index("const bool pq ="):layer.index("  layer.hdr10PlusSource")]
        picture = (video / "DVDCodecs/Video/DVDVideoCodec.h").read_text()
        limited_hlg = body(picture, "bool IsLimitedHLG8() const")
        execute(r"""
#include <cassert>
#include <initializer_list>
enum class StreamHdrType { HDR_TYPE_HDR10, HDR_TYPE_HDR10PLUS, HDR_TYPE_HLG };
enum { AVCOL_PRI_BT2020, AVCOL_PRI_BT709, AVCOL_SPC_BT2020_NCL, AVCOL_SPC_BT709,
       AVCOL_TRC_SMPTE2084, AVCOL_TRC_ARIB_STD_B67, AVCOL_TRC_BT709 };
enum { VA_FOURCC_NV12, VA_FOURCC_P010, VA_FOURCC_P012, VA_FOURCC_P016 };
enum { DVBRIDGE_NV12, DVBRIDGE_P010, DVBRIDGE_P012, DVBRIDGE_P016 };
struct Source {
  StreamHdrType hdrType=StreamHdrType::HDR_TYPE_HDR10;
  int color_primaries=AVCOL_PRI_BT2020, color_space=AVCOL_SPC_BT2020_NCL;
  int color_transfer=AVCOL_TRC_SMPTE2084, colorBits=10;
  bool color_range=false, colorPrimariesGuessed=false;
  struct { int profile=0; } doviSourceInfo;
  bool IsLimitedHLG8() const """ + limited_hlg + r"""
};
bool admitted(const Source& source, bool hdr10, int m_vaapiFourcc) {
  struct { int layout{}; bool generatedCurveSource{}; } layer;
  """ + pre + generated + r"""
  return layer.generatedCurveSource;
}
int main() {
  Source source;
  for (int format : {VA_FOURCC_P010, VA_FOURCC_P012}) {
    for (auto type : {StreamHdrType::HDR_TYPE_HDR10, StreamHdrType::HDR_TYPE_HDR10PLUS}) {
      source.hdrType=type;
      assert(admitted(source,true,format));
      assert(!admitted(source,false,format));
      source.color_range=true;
      assert(!admitted(source,true,format));
      source.color_range=false;
    }
  }
  assert(!admitted(source,true,VA_FOURCC_NV12));
  assert(!admitted(source,true,VA_FOURCC_P016));
  source.hdrType=StreamHdrType::HDR_TYPE_HLG;
  source.color_transfer=AVCOL_TRC_ARIB_STD_B67;
  assert(admitted(source,true,VA_FOURCC_P010) && admitted(source,true,VA_FOURCC_P012));
  assert(!admitted(source,true,VA_FOURCC_NV12)); // NV12 requires an actual 8-bit HLG source.
  source.colorBits=8;
  assert(admitted(source,true,VA_FOURCC_NV12));
  source.color_range=true;
  assert(!admitted(source,true,VA_FOURCC_NV12));
  assert(!admitted(source,true,VA_FOURCC_P010) && !admitted(source,true,VA_FOURCC_P012));
  source.color_range=false;
  source.color_primaries=AVCOL_PRI_BT709;
  assert(!admitted(source,true,VA_FOURCC_NV12));
  assert(!admitted(source,true,VA_FOURCC_P010) && !admitted(source,true,VA_FOURCC_P012));
  source.color_primaries=AVCOL_PRI_BT2020;
  source.color_space=AVCOL_SPC_BT709;
  assert(!admitted(source,true,VA_FOURCC_NV12));
  assert(!admitted(source,true,VA_FOURCC_P010) && !admitted(source,true,VA_FOURCC_P012));
  source.color_space=AVCOL_SPC_BT2020_NCL;
  source.colorPrimariesGuessed=true;
  assert(!admitted(source,true,VA_FOURCC_NV12));
}
""")


if __name__ == '__main__':
    unittest.main()
