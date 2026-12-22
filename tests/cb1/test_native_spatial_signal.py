# SPDX-License-Identifier: MIT
"""Compile the native source colour and framebuffer admission used by both GL renderers."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
from test_native_video_source import TREE, body

class NativeSpatialSignal(unittest.TestCase):
    def test_native_color_and_target_contract(self):
        prefix = os.environ.get("FFMPEG_TEST_PREFIX")
        if not prefix:
            self.skipTest("Pinned libplacebo test prefix is required")
        p = Path(prefix)
        source = (TREE / "xbmc/cores/VideoPlayer/VideoRenderers/ShaderUpscalerPresets.h").read_text()
        start = source.index("struct NativeSpatialSource")
        stop = source.index("inline void DestroyHooks", start)
        helper = source[start:stop]
        for name in ("LinuxRendererGL.cpp", "LinuxRendererGLES.cpp"):
            renderer = body((TREE / "xbmc/cores/VideoPlayer/VideoRenderers" / name).read_text(),
                            "::RenderShaderUpscaler(")
            call = renderer.split("GetNativeSpatialSource(", 1)[1].split(");", 1)[0]
            self.assertEqual([arg.strip() for arg in call.split(",")][-2:],
                             ["m_sourceWidth", "m_sourceHeight"])
            self.assertIn("NativeSpatialTarget8(", renderer)
            self.assertIn("NativeSpatialOutput(", renderer)
        code = r"""
#include <cassert>
#include <optional>
#include <initializer_list>
extern "C" {
#include <libplacebo/renderer.h>
#include <libavutil/pixfmt.h>
}
#include "NativeSpatialSource.h"
using namespace KODI::VIDEO::UPSCALER;
HELPER
int main() {
 for (int bits : {8, 10}) {
  const auto sdr = [bits](unsigned width, unsigned height, AVColorSpace matrix = AVCOL_SPC_UNSPECIFIED) {
   return GetNativeSpatialSource(false, bits, matrix, AVCOL_PRI_UNSPECIFIED,
                                 AVCOL_TRC_UNSPECIFIED, width, height).value().system;
  };
  assert(sdr(768, 576) == PL_COLOR_SYSTEM_BT_601);
  assert(sdr(1024, 599) == PL_COLOR_SYSTEM_BT_601);
  assert(sdr(1025, 576) == PL_COLOR_SYSTEM_BT_709);
  assert(sdr(720, 600) == PL_COLOR_SYSTEM_BT_709);
  assert(sdr(1280, 720) == PL_COLOR_SYSTEM_BT_709);
  assert(sdr(768, 576, AVCOL_SPC_BT709) == PL_COLOR_SYSTEM_BT_709);
  assert(sdr(1920, 1080, AVCOL_SPC_BT470BG) == PL_COLOR_SYSTEM_BT_601);
  assert(sdr(1920, 1080, AVCOL_SPC_SMPTE170M) == PL_COLOR_SYSTEM_BT_601);
  assert(GetNativeSpatialSource(false,bits,AVCOL_SPC_BT709,AVCOL_PRI_BT709,AVCOL_TRC_BT709));
 }
 for (auto trc : {AVCOL_TRC_SMPTE2084, AVCOL_TRC_ARIB_STD_B67})
  assert(!GetNativeSpatialSource(true,10,AVCOL_SPC_UNSPECIFIED,AVCOL_PRI_BT2020,trc,768,576));
 assert(!GetNativeSpatialSource(false,12,AVCOL_SPC_BT709,AVCOL_PRI_BT709,AVCOL_TRC_BT709));
 assert(GetNativeSpatialSource(true,10,AVCOL_SPC_BT2020_NCL,AVCOL_PRI_BT2020,AVCOL_TRC_SMPTE2084));
 assert(!GetNativeSpatialSource(false,10,AVCOL_SPC_BT2020_NCL,AVCOL_PRI_BT2020,AVCOL_TRC_SMPTE2084));
 auto ntsc=GetNativeSpatialSource(false,8,AVCOL_SPC_SMPTE170M,AVCOL_PRI_SMPTE170M,AVCOL_TRC_SMPTE170M);
 assert(ntsc && ntsc->system==PL_COLOR_SYSTEM_BT_601 && ntsc->color.primaries==PL_COLOR_PRIM_BT_601_525);
 auto pal=GetNativeSpatialSource(false,8,AVCOL_SPC_BT470BG,AVCOL_PRI_BT470BG,AVCOL_TRC_GAMMA28);
 assert(pal && pal->color.primaries==PL_COLOR_PRIM_BT_601_625 && pal->color.transfer==PL_COLOR_TRC_GAMMA28);
 auto wide=GetNativeSpatialSource(false,10,AVCOL_SPC_BT2020_NCL,AVCOL_PRI_BT2020,AVCOL_TRC_BT2020_10);
 assert(wide && wide->system==PL_COLOR_SYSTEM_BT_2020_NC && wide->color.primaries==PL_COLOR_PRIM_BT_2020);
 assert(NativeSpatialOutput(*ntsc,false,false).primaries==PL_COLOR_PRIM_BT_709);
 assert(NativeSpatialOutput(*ntsc,false,true).primaries==PL_COLOR_PRIM_BT_2020);
 auto hlg=GetNativeSpatialSource(true,8,AVCOL_SPC_BT2020_NCL,AVCOL_PRI_BT2020,AVCOL_TRC_ARIB_STD_B67);
 assert(hlg && hlg->color.transfer==PL_COLOR_TRC_HLG);
 assert(NativeSpatialOutput(*hlg,true,true).transfer==PL_COLOR_TRC_HLG);
 assert(NativeSpatialTarget8(true,true,8));
 assert(!NativeSpatialTarget8(true,false,8));
 assert(!NativeSpatialTarget8(true,true,10));
 assert(NativeSpatialTarget8(false,false,10));
 assert(!GetNativeSpatialSource(true,8,AVCOL_SPC_BT2020_NCL,AVCOL_PRI_BT2020,AVCOL_TRC_SMPTE2084));
 assert(!GetNativeSpatialSource(false,8,AVCOL_SPC_BT709,AVCOL_PRI_BT709,AVCOL_TRC_ARIB_STD_B67));
}
""".replace("HELPER", helper)
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "probe.cpp"
            exe = Path(tmp) / "probe"
            src.write_text(code)
            subprocess.run(["c++", "-std=c++20", "-I"+str(p/"include"),
                            "-I"+str(TREE/"xbmc/cores/VideoPlayer/VideoRenderers"),
                            str(src), "-L"+str(p/"lib"), "-L"+str(p/"lib64"),
                            "-Wl,-rpath,"+str(p/"lib"),
                            "-Wl,-rpath,"+str(p/"lib64"), "-lplacebo", "-o", str(exe)], check=True)
            subprocess.run([str(exe)], check=True)
