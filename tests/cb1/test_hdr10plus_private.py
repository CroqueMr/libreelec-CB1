"""Exercise private HDR10+ routing and same-frame commit guards from the patched Kodi tree."""
import json
import os
import re
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_video_source import TREE, body


class PrivateHDR10PlusTests(unittest.TestCase):
    def test_saved_profiles_gate_capture_and_wire_confirmation(self):
        video = TREE / 'xbmc/cores/VideoPlayer'
        renderer = (video / 'VideoRenderers/LinuxRendererGLES.cpp').read_text()
        window = (TREE / 'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text()
        runtime = (video / 'CB1ToneCurveRuntime.h').read_text()
        raw_gates = []
        for signature in ('CLinuxRendererGLES::PrepareNativeCurve(', 'CLinuxRendererGLES::PrepareUnsupportedNativeCurve('):
            prepare = body(renderer, signature)
            gate = 'if (draw.circuit == CurveCircuit::Hdr10PlusNative'
            start = prepare.index(gate)
            self.assertLess(start, prepare.index('preferences.curveChoices'))
            raw_gates.append(prepare[start:prepare.index('{',start)] + body(prepare, gate))
        start = window.index('else if (authoredDV && policy.mode==DVBRIDGE_MODE_HDR10PLUS')
        dv_selection = window[start:window.index('{', start)].strip()[len('else if '):]
        start = renderer.index('if (curveDraw->pixelsChanged && curveDraw->circuit')
        capture = renderer[start:renderer.index('{', start)].strip()[len('if '):]
        stage = body(window, 'int CWinSystemGbmGLESContext::StageNativeHDR10Plus()')
        start = stage.index('if (m_nativeCurveDraw &&')
        strict_packet = stage[start:stage.index('{', start)].strip()[len('if '):]
        start = window.index('const bool asynchronous = !guardedCurve')
        async_choice = window[start:window.index(';', start) + 1]
        start = window.index('submitted.hdr10plusAccepted = presented')
        ack = window[start:window.index(';', start) + 1]
        program = r"""
#include "cores/VideoPlayer/CB1ToneCurveChoices.h"
#include "cores/VideoPlayer/CB1StudioLiveEdit.h"
#include <cassert>
#include <set>
using namespace CB1::ToneCurves;
namespace DVBRIDGE {
enum class HDR10SourceMode { Native, HDR10PlusPassthrough };
enum class HLGSourceMode { Native };
enum class SDRSourceMode { Native };
struct OutputPreferences {
  OutputMode output{OutputMode::Standard}; HDR10SourceMode hdr10PlusSource{}, hdr10Source{};
  HLGSourceMode hlgSource{}; SDRSourceMode sdrSource{}; decltype(Snapshot::assignments) curveChoices{}; CB1::Studio::FrameDraft studioDraft{};
};
bool awaiting=false;
bool AwaitingCurveSwitch(unsigned) {return awaiting;}
}
enum class StreamHdrType { HDR_TYPE_DOLBYVISION, HDR_TYPE_HDR10PLUS, HDR_TYPE_HDR10, HDR_TYPE_HLG, HDR_TYPE_NONE };
namespace KODI::WINDOWING::GBM {
struct CWinSystemGbmGLESContext {static bool HDR10PlusCurveLab(){return HDR10PlusCurveLabEnabled();}};
}
std::optional<CurveCircuit> native(StreamHdrType type, const DVBRIDGE::OutputPreferences& preferences) NATIVE
bool HasCurveChoice(CurveCircuit circuit, const DVBRIDGE::OutputPreferences& preferences) HAS
bool HDR10PlusCurveLab(){return HDR10PlusCurveLabEnabled();}
constexpr int DVBRIDGE_MODE_HDR10PLUS = 3;
struct Policy {int mode;};
bool dv(bool authoredDV, Policy policy, const DVBRIDGE::OutputPreferences& preferences){return DV_GATE;}
struct Draw { bool pixelsChanged; CurveCircuit circuit; };
struct NativeDraw {
  CurveCircuit circuit{CurveCircuit::Hdr10PlusNative};
  uint64_t selectionRevision{1},curveId{},profileRevision{};
  bool pixelsChanged{},available{},rejected{};
};
std::optional<NativeDraw> rawSupported(){NativeDraw draw{}; RAW_SUPPORTED return {};}
std::optional<NativeDraw> rawUnsupported(){NativeDraw draw{}; RAW_UNSUPPORTED return {};}
bool capture(const Draw* curveDraw){return CAPTURE;}
bool strictWire(const Draw* m_nativeCurveDraw){return STRICT_WIRE;}
struct Sub {bool requireHDR10Plus; bool hdr10plusAccepted{}; int selectionRevision{1};};
struct DRM {bool fellBack{};bool HDR10PlusActive(){return true;} bool LastCommitFellBack(){return fellBack;}};
int exported{};
bool CreateCB1GPUFence(const Sub&){++exported;return true;}
bool async(Sub submitted,bool separate=false){bool guardedCurve=false,signalChange=false; ASYNC return asynchronous;}
bool applied(Sub submitted, DRM* drm){bool presented=true; ACK return submitted.hdr10plusAccepted;}
int main(int argc,char** argv) {
  const bool enabled=argc==3;
  assert(enabled==HDR10PlusCurveLabEnabled());
  static_assert(int(CurveCircuit::Hdr10PlusNative)==20 && int(CurveCircuit::DvToHdr10Plus)==21);
  static_assert(CIRCUITS.size()==28);
  static_assert(int(CurveCircuit::SdrToLldv)==24 && int(CurveCircuit::HlgToLldv)==27);
  Snapshot saved; assert(Library(argv[1]).Read(saved));
  DVBRIDGE::OutputPreferences preferences; preferences.curveChoices=saved.assignments;
  for(auto id:{CurveCircuit::Hdr10PlusNative,CurveCircuit::DvToHdr10Plus}){
    assert(saved.Assigned(id) && saved.Assigned(id)->id==25);assert(bool(VisibleCurve(id))==enabled);
  }
  std::set<CurveCircuit> visible;
  for(auto source:{CurveSource::Sdr,CurveSource::Hdr10,CurveSource::Hdr10Plus,CurveSource::Hlg,CurveSource::Dv})
    for(const auto& choice:PlaybackChoices(source,true)) if(choice.circuit) visible.insert(*choice.circuit);
  assert(visible.size()==(enabled ? 25 : 23));
  assert(native(StreamHdrType::HDR_TYPE_HDR10PLUS,preferences)==CurveCircuit::Hdr10PlusKodiDefault);
  preferences.hdr10PlusSource=DVBRIDGE::HDR10SourceMode::HDR10PlusPassthrough;
  assert(native(StreamHdrType::HDR_TYPE_HDR10PLUS,preferences)==CurveCircuit::Hdr10PlusNative);
  assert(HasCurveChoice(CurveCircuit::Hdr10PlusNative,preferences)); // Stored assignment is not permission.
  for(auto observe:{rawSupported,rawUnsupported}){
    const auto raw=observe();
    assert(bool(raw)==!enabled); // A lab-off draw is observation only.
    if(raw) assert(!raw->curveId && !raw->profileRevision && !raw->pixelsChanged &&
                  !raw->available && !raw->rejected);
    DVBRIDGE::awaiting=true;assert(!observe());DVBRIDGE::awaiting=false;
  }
  assert(dv(true,{DVBRIDGE_MODE_HDR10PLUS},preferences)==enabled);
  assert(!dv(false,{DVBRIDGE_MODE_HDR10PLUS},preferences));
  preferences.curveChoices={};assert(!dv(true,{DVBRIDGE_MODE_HDR10PLUS},preferences));
  Draw draw{false,CurveCircuit::Hdr10PlusNative};
  assert(!capture(&draw)&&!strictWire(&draw)&&!strictWire(nullptr));
  draw.pixelsChanged=true;assert(capture(&draw)&&strictWire(&draw));
  DRM drm;Sub strict{true},plain{false};
  assert(!async(strict)&&!exported);
  assert(!async(plain,true)&&!exported);
  assert(async(plain)&&exported==1);
  assert(applied(strict,&drm));drm.fellBack=true;
  assert(!applied(strict,&drm)&&applied(plain,&drm));
}
"""
        parts = {
            'NATIVE': body(renderer, 'std::optional<CB1::ToneCurves::CurveCircuit> NativeCircuitForFrame('),
            'RAW_SUPPORTED': raw_gates[0], 'RAW_UNSUPPORTED': raw_gates[1],
            'HAS': body(runtime, 'inline bool HasCurveChoice('),
            'DV_GATE': dv_selection, 'CAPTURE': capture, 'STRICT_WIRE': strict_packet,
            'ASYNC': async_choice, 'ACK': ack,
        }
        program = re.sub(r'\b(' + '|'.join(parts) + r')\b', lambda match: parts[match[1]], program)
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            profile = work / 'profile.json'
            profile.write_text(json.dumps({
                'version': 2, 'curves': [{'id': 25, 'revision': 1, 'route': 3, 'name': 'PQ',
                'targetNits': 1000, 'points': [[0, 0], [100, 80], [10000, 1000]]}],
                'assignments': {'hdr10plus-native': 25, 'dv-hdr10plus': 25},
            }))
            source = work / 'test.cpp'
            source.write_text(program)
            exe = work / 'test'
            subprocess.run(['g++', '-std=c++20', '-Wall', '-Wextra', '-Werror',
                            '-I', str(TREE / 'xbmc'), str(source), '-lpcre2-8', '-ltinyxml2', '-o', str(exe)], check=True)
            for flag in (None, '0', 'true', '1'):
                env = os.environ.copy()
                env.pop('CB1_HDR10PLUS_CURVE_LAB', None)
                if flag is not None:
                    env['CB1_HDR10PLUS_CURVE_LAB'] = flag
                args = [exe, profile, 'on'] if flag in (None, '1') else [exe, profile]
                subprocess.run(args, env=env, check=True)
