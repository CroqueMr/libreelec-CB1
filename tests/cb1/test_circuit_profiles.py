"""One native Basic circuit-assignment menu, using the existing profile store."""
from pathlib import Path
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

from test_native_video_source import TREE, body


class CircuitProfiles(unittest.TestCase):
    def test_single_action_and_existing_owner(self):
        xml = ET.parse(TREE / "system/settings/settings.xml")
        row = xml.find(".//setting[@id='dvbridge.circuitprofiles']")
        self.assertIsNotNone(row)
        self.assertEqual(row.findtext("level"), "0")
        self.assertEqual(row.get("type"), "action")
        self.assertIsNone(row.find("dependencies"))
        for source in ("dv", "hdr10", "hdr10plus", "hlg", "sdr"):
            self.assertIsNone(xml.find(f".//setting[@id='dvbridge.{source}defaultcurve']"))
        self.assertIsNone(xml.find(".//setting[@id='dvbridge.tonecurves']"))
        scoped = (TREE / "xbmc/dialogs/DVPlaybackModes.cpp").read_text()
        chooser = body(scoped, "void ShowCircuitProfiles(")
        self.assertIn('HandleProcessingRequest({{"version",1},{"op","list"}},true)', chooser)
        self.assertIn('CircuitProfileChoices(list["assignments"])', chooser)
        self.assertIn("SelectProfileItem(", chooser)
        self.assertIn("ChooseCircuitProfile(", chooser)
        self.assertIn("CFileItem item(strings.Get(choice.label));", chooser)
        self.assertIn('source+" · "+strings.Get(42626)+": "+name', chooser)
        self.assertNotIn('CFileItem item(source+', chooser)
        strings = (TREE / "addons/resource.language.en_gb/resources/strings.po").read_text()
        blocks = strings.split("\n\n")
        self.assertNotEqual(next(b for b in blocks if 'msgctxt "#42709"' in b),
                            next(b for b in blocks if 'msgctxt "#42710"' in b))
        self.assertIn('msgid "Circuit profiles"', next(b for b in blocks if 'msgctxt "#42710"' in b))
        picker = body(scoped, "void ChooseCircuitProfile(")
        for expression in ("curve.route == Describe(circuit)->route", "AdaptiveParent(circuit)",
                           '"expectedId"', '"profileRevision"',
                           "HandleProcessingRequest(request,true)", "ProfileFile()"):
            self.assertIn(expression, picker)
        for forbidden in ("SavePreset(", "activeOutputSelectors", "FrameOutputSettings(", "ReadCurveTarget(", '"lldvTarget"'):
            self.assertNotIn(forbidden, picker)
        registration = (TREE / "xbmc/settings/Settings.cpp").read_text()
        self.assertIn('"dvbridge.circuitprofiles"', registration)
        self.assertNotIn("defaultcurve", registration)
        display = body(scoped, "nlohmann::json CDVPlaybackModes::StudioDisplayState(")
        self.assertIn("ReadCurveTarget(CurveCircuit::DvToLldv,DefaultOutputSettings())", display)
        self.assertIn('"defaultLldvTarget",defaultToken', display)
        self.assertIn('"lldvTarget",token', display)

    def test_catalogue_visibility_and_source_order(self):
        native = (TREE / "xbmc/dialogs/DVPlaybackModes.cpp").read_text()
        implementation = body(native, "std::vector<CB1::ToneCurves::PlaybackChoice> CircuitProfileChoices(")
        program = r'''
#include "cores/VideoPlayer/DVDCodecs/Video/DVOutputTransport.h"
#include <nlohmann/json.hpp>
#include <algorithm>
#include <array>
#include <cassert>
#include <optional>
#include <vector>
struct CDVPlaybackModes {
  static inline DVBRIDGE::OutputTransport transport{};
  static auto DefaultDolbyVisionTransport() { return transport; }
};
namespace CB1::ToneCurves {
enum class CurveSource { Sdr, Hdr10, Hdr10Plus, Hlg, Dv };
enum class CurveCircuit { DV, HDR, PLUS, HLG, SDR, Hidden };
struct PlaybackChoice {
  CurveSource source;
  std::optional<CurveCircuit> circuit;
  bool adaptive{};
};
DVBRIDGE::OutputTransport ChoiceTransport(const PlaybackChoice& choice) {
  return choice.circuit==CurveCircuit::DV ? DVBRIDGE::OutputTransport::TVLed
                                          : DVBRIDGE::OutputTransport::Auto;
}
const std::array PLAYBACK_CHOICES{
  PlaybackChoice{CurveSource::Sdr,CurveCircuit::SDR},
  PlaybackChoice{CurveSource::Hdr10Plus,CurveCircuit::PLUS},
  PlaybackChoice{CurveSource::Dv,CurveCircuit::DV},
  PlaybackChoice{CurveSource::Dv,CurveCircuit::DV,true},
  PlaybackChoice{CurveSource::Dv,CurveCircuit::Hidden},
  PlaybackChoice{CurveSource::Hlg,CurveCircuit::HLG},
  PlaybackChoice{CurveSource::Hdr10,std::nullopt},
  PlaybackChoice{CurveSource::Hdr10,CurveCircuit::HDR}};
struct Signature {const char* key;};
const Signature* Describe(CurveCircuit c){
  static const Signature keys[]={{"dv"},{"hdr"},{"plus"},{"hlg"},{"sdr"},{"hidden"}};
  return &keys[static_cast<int>(c)];
}
}
using namespace CB1::ToneCurves;
std::vector<PlaybackChoice> CircuitProfileChoices(const nlohmann::json& assignments) BODY
int main(){
  nlohmann::json assignments={{"dv",0},{"hdr",7},{"plus",9},{"sdr",0},{"hlg",0}};
  auto choices=CircuitProfileChoices(assignments);
  assert(choices.size()==5);
  const std::array order{CurveCircuit::DV,CurveCircuit::HDR,CurveCircuit::PLUS,CurveCircuit::HLG,CurveCircuit::SDR};
  for (size_t i=0;i<order.size();++i)assert(choices[i].circuit==order[i]&&!choices[i].adaptive);
  assignments.erase("plus");
  choices=CircuitProfileChoices(assignments);
  assert(choices.size()==4&&choices[2].circuit==CurveCircuit::HLG);
  CDVPlaybackModes::transport=DVBRIDGE::OutputTransport::LLDV;
  choices=CircuitProfileChoices(assignments);
  assert(choices.size()==3&&choices.front().circuit==CurveCircuit::HDR);
}
'''.replace("BODY", implementation)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            src = root / "test.cpp"
            src.write_text(program)
            binary = root / "test"
            subprocess.run(["c++", "-std=c++20", "-Wall", "-Wextra", "-Werror",
                            "-I" + str(TREE / "lib/nlohmann-json"), "-I" + str(TREE / "xbmc"), str(src), "-o", str(binary)], check=True)
            subprocess.run([str(binary)], check=True)
