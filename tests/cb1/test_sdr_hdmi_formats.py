"""The HDMI format preference has a wire encoding and only verified exact precision."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_video_source import TREE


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
