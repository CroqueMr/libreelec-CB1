"""Check the real Dolby Vision output policy with both menus' circuit catalogue."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_video_source import TREE


class DolbyVisionOutput(unittest.TestCase):
    def test_edid_selection_and_existing_circuit_filter(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "probe.cpp"
            binary = Path(folder) / "probe"
            source.write_text(r"""
#include "cores/VideoPlayer/CB1ToneCurveChoices.h"
#include <cassert>
#include <tuple>
using namespace DVBRIDGE;
using namespace CB1::ToneCurves;
int main()
{
  using T = OutputTransport;
  static_assert(ResolveOutputTransport(0, true, true) == T::TVLed);
  static_assert(ResolveOutputTransport(0, true, false) == T::TVLed);
  static_assert(ResolveOutputTransport(0, false, true) == T::LLDV);
  static_assert(ResolveOutputTransport(0, false, false) == T::Auto);
  static_assert(ResolveOutputTransport(1, false, true) == T::TVLed);
  static_assert(ResolveOutputTransport(2, true, false) == T::LLDV);
  static_assert(ResolveOutputTransport(9, true, true) == T::TVLed);
  static_assert(ResolveDolbyVisionDefault(OutputMode::MasterReference, T::LLDV)
                == OutputMode::PlayerLed);
  static_assert(ResolveDolbyVisionDefault(OutputMode::PlayerLed, T::TVLed)
                == OutputMode::MasterReference);
  static_assert(ResolveDolbyVisionDefault(OutputMode::HDR10, T::LLDV) == OutputMode::HDR10);
  static_assert(ResolveDolbyVisionDefault(OutputMode::SDR, T::TVLed) == OutputMode::SDR);
  static_assert(ResolveDolbyVisionDefault(OutputMode::PlayerLed, T::Auto) == OutputMode::PlayerLed);
  assert(VisiblePlaybackChoiceIndices(PlaybackChoices(CurveSource::Dv, true), true, T::LLDV)
         == (std::vector<int>{3, 4, 5, 6, 7, 8}));
  assert(VisiblePlaybackChoiceIndices(PlaybackChoices(CurveSource::Dv, true), false, T::TVLed)
         == (std::vector<int>{0, 1, 3, 4, 5, 6, 7}));
  for (const auto& [source, selector, circuit] : {
      std::tuple{CurveSource::Hdr10, HDR10_LLDV, CurveCircuit::Hdr10ToLldv},
      std::tuple{CurveSource::Hdr10Plus, HDR10PLUS_LLDV, CurveCircuit::Hdr10PlusToLldv},
      std::tuple{CurveSource::Hlg, HLG_LLDV, CurveCircuit::HlgToLldv},
      std::tuple{CurveSource::Sdr, SDR_LLDV, CurveCircuit::SdrToLldv}})
  {
    const auto choices = PlaybackChoices(source, true);
    unsigned converted = 0;
    for (auto i : VisiblePlaybackChoiceIndices(choices, true, T::LLDV))
    {
      const auto& choice = choices[i];
      if (ChoiceTransport(choice) == T::Auto) continue;
      assert(ChoiceTransport(choice) == T::LLDV && choice.output == selector && choice.circuit==circuit);
      ++converted;
    }
    assert(converted == 1);
    for (auto i : VisiblePlaybackChoiceIndices(choices, true, T::TVLed))
      assert(ChoiceTransport(choices[i]) != T::LLDV);
  }
}
""")
            subprocess.run(
                ["c++", "-std=c++20", "-I", str(TREE / "xbmc"), str(source), "-o", str(binary)],
                check=True,
            )
            subprocess.run([binary], check=True)
