"""The HDMI format preference has a wire encoding and only verified exact precision."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_video_source import TREE, body


class SDRHDMIFormats(unittest.TestCase):
    def test_driver_guards_keep_format_and_exact_depth_independent(self):
        code = r'''
#include "windowing/gbm/SDROutputGamut.h"
using namespace KODI::WINDOWING::GBM;
static_assert(SDRHDMIFormatForSettings(0, 0) == 0);
static_assert(SDRHDMIFormatForSettings(0, 8) == SDRHDMIFormatForSettings(1, 8));
static_assert(SDRHDMIFormatForSettings(0, 10) == SDRHDMIFormatForSettings(1, 10));
static_assert(SDRHDMIExactDepth(0) == 0);
static_assert(SDRHDMIExactDepth(SDRHDMIFormatForSettings(2, 0)) == 0);
static_assert(SDRHDMIExactDepth(SDRHDMIFormatForSettings(2, 8)) == 8);
static_assert(SDRHDMIExactDepth(SDRHDMIFormatForSettings(2, 10)) == 10);
static_assert(SDRHDMIAMDGuard(SDRHDMIFormatForSettings(2, 0)) == 4);
static_assert(SDRHDMIAMDGuard(SDRHDMIFormatForSettings(2, 8)) == 5);
static_assert(SDRHDMIAMDGuard(SDRHDMIFormatForSettings(2, 10)) == 6);
static_assert(SDRHDMIAMDGuard(SDRHDMIFormatForSettings(1, 0)) == 7);
static_assert(SDRHDMIAMDGuard(SDRHDMIFormatForSettings(1, 8)) == 2);
static_assert(SDRHDMIAMDGuard(SDRHDMIFormatForSettings(1, 10)) == 3);
static_assert(SDRHDMINativeGuard(SDRHDMIFormatForSettings(2, 0)) == 1);
static_assert(SDRHDMINativeGuard(SDRHDMIFormatForSettings(2, 8)) == 2);
static_assert(SDRHDMINativeGuard(SDRHDMIFormatForSettings(2, 10)) == 3);
static_assert(SDRHDMINativeGuard(SDRHDMIFormatForSettings(1, 0)) == 4);
static_assert(SDRHDMINativeGuard(SDRHDMIFormatForSettings(1, 8)) == 5);
static_assert(SDRHDMINativeGuard(SDRHDMIFormatForSettings(1, 10)) == 6);
int main() {}
'''
        with tempfile.TemporaryDirectory() as work:
            result = subprocess.run(
                ["c++", "-std=c++20", "-Wall", "-Wextra", "-Werror",
                 "-I" + str(TREE / "xbmc"), "-x", "c++", "-", "-o", str(Path(work) / "check")],
                input=code, text=True, capture_output=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_auto_ycbcr_keeps_deep_scanout_without_forcing_link_depth(self):
        source = (TREE / "xbmc/windowing/gbm/WinSystemGbm.cpp").read_text()
        code = r'''
#include "windowing/gbm/SDROutputGamut.h"
#include <cassert>
using namespace KODI::WINDOWING::GBM;
struct Screen {
  bool deep{true};
  bool SupportsHDMI10Bit(bool ycc) const { return ycc && deep; }
};
struct Window {
  Screen* m_info;
  unsigned mode{1};
  unsigned m_defaultMaxBpc{12};
  bool surface{true};
  unsigned SDRHDMIOutputFormat(bool wide) const { return wide ? 0 : mode; }
  unsigned GetEffectiveMaxBpc(unsigned value) const { return value; }
  bool HasLldvRgb10Scanout() const { return surface; }
  bool SDRBT2020DeepColorSupported() const { return false; }
  int depth(bool wide = false) const BODY
};
int main()
{
  Screen sink;
  Window window{&sink};
  assert(window.depth() == 10 && window.depth(true) == 8);
  window.m_defaultMaxBpc = 8;
  assert(window.depth() == 8);
  window.m_defaultMaxBpc = 10;
  window.surface = false;
  assert(window.depth() == 8);
  window.surface = true;
  sink.deep = false;
  assert(window.depth() == 8);
  sink.deep = true;
  for (auto mode : {0, 2, 4, 8, 3, 10}) {
    window.mode = mode;
    assert(window.depth() == (SDRHDMIExactDepth(mode) == 10 ? 10 : 8));
  }
}
'''.replace('BODY', body(source, 'int CWinSystemGbm::SDRScanoutDepth('))
        with tempfile.TemporaryDirectory() as work:
            exe = Path(work) / "check"
            subprocess.run(
                ["c++", "-std=c++20", "-Wall", "-Wextra", "-Werror",
                 "-I" + str(TREE / "xbmc"), "-x", "c++", "-", "-o", str(exe)],
                input=code, text=True, check=True,
            )
            subprocess.run([exe], check=True)
