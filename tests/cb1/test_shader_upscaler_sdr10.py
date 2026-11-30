# SPDX-License-Identifier: MIT
"""The native shader upscaler admits 10-bit SDR without changing colour space."""
import unittest
from test_ai_reentry import execute
from test_native_video_source import TREE


class ShaderUpscalerSDR10(unittest.TestCase):
    def test_sdr10_color_admission(self):
        for api in ('GL', 'GLES'):
            with self.subTest(api=api):
                source = (TREE / ('xbmc/cores/VideoPlayer/VideoRenderers/LinuxRenderer' + api + '.cpp')).read_text()
                function = source[source.index('::RenderShaderUpscaler('):]
                policy = function[:function.index('  CRect src')]
                self.assertIn('GetNativeSpatialSource(hdr, buf.m_srcBits, buf.m_srcColSpace,', policy)
                self.assertIn('!sourceColor', policy)
                # The actual shared helper is executed in test_native_spatial_signal.

    def test_sample_layout(self):
        source = (TREE / 'xbmc/cores/VideoPlayer/VideoRenderers/UpscalerSettings.h').read_text()
        policy = source[source.index('struct ShaderSourceLayout'):source.index('constexpr int Label(')]
        execute('''
#include <cassert>
''' + policy + '''
int main() {
  auto p010 = ShaderSource(false, 10, false, true, false, true);
  assert(p010.planes == 2 && p010.sampleDepth == 16 && p010.bitShift == 6);
  auto planar = ShaderSource(false, 10, false, false, true, false);
  assert(planar.planes == 3 && planar.sampleDepth == 16 && planar.bitShift == 0);
  assert(!ShaderSource(false, 10, false, true, false, false).planes);
  assert(!ShaderSource(false, 10, true, false, false, false).planes);
  assert(!ShaderSource(false, 12, false, true, false, true).planes);
  auto nv12 = ShaderSource(false, 8, false, true, false, false);
  assert(nv12.planes == 2 && nv12.sampleDepth == 8 && nv12.bitShift == 0);
  auto old = ShaderSource(true, 10, false, true, false, false);
  assert(old.planes == 2 && old.sampleDepth == 16 && old.bitShift == 6);
  auto planarHDR = ShaderSource(true, 10, false, false, true, false);
  assert(planarHDR.planes == 3 && planarHDR.sampleDepth == 16 && planarHDR.bitShift == 0);
}
''')
