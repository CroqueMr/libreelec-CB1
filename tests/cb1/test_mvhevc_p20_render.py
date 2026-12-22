# SPDX-License-Identifier: GPL-2.0-or-later
"""Run the actual Dolby Vision P20 eye reconstruction with Mesa EGL."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class P20RenderTest(unittest.TestCase):
    def test_packed_or_ineligible_p20_does_not_wait_for_a_managed_bridge_import(self):
        tree = os.getenv("KODI_NATIVE_SOURCE_TREE")
        if not tree:
            self.skipTest("requires the prepared Kodi source")
        gbm = Path(tree) / "xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp"
        text = gbm.read_text(encoding="utf-8")
        begin = text.index("const DVBRIDGE::OutputPreferences& preferences, bool allowModeSwitch) const")
        caps = text[begin:text.index("if (caps.stereoSource)", begin)]
        p20 = caps[caps.index("if (DVBRIDGE::P20CompatibilityOnly(*picture)"):]
        self.assertIn("caps.processingKnown = true;", p20)
        self.assertIn("caps.nativeDV = caps.playerLed = false;", p20)
        self.assertIn("caps.processing.fill(unavailable);", p20)
        self.assertIn("OutputReason::SourceIneligible", p20)

    def test_mono_dolby_requires_a_valid_base_and_frame_bound_metadata(self):
        tree = os.getenv("KODI_NATIVE_SOURCE_TREE")
        if not tree:
            self.skipTest("requires the prepared Kodi source")
        source = r'''
#include "cores/VideoPlayer/DVDCodecs/Video/DVPlaybackPolicy.h"
#include <cassert>
#include <string_view>
struct Source {
  struct {
    unsigned dv_profile=20, dv_bl_signal_compatibility_id=0, dv_md_compression=0;
    bool bl_present_flag=true, el_present_flag=false, rpu_present_flag=true;
  } dovi;
  bool multiview=false;
  std::string_view stereo_mode="mono";
};
struct Frame {
  struct { int profile=20; bool p20Dolby=true; } doviSourceInfo;
  struct Epoch { int id=1; bool Valid() const { return id>0; }
                 bool operator==(const Epoch&) const = default; } doviSourceBinding;
  struct { Epoch source{}; bool data=true;
           Epoch Binding() const {return source;}
           const void* Data() const {return data?this:nullptr;} } doviMetadata;
  std::string_view stereoMode="";
};
int main() {
  using namespace DVBRIDGE;
  for(unsigned base=0; base<16; ++base)
    for(unsigned compression=0; compression<4; ++compression)
      for(unsigned flags=0; flags<8; ++flags) {
        Source src;
        src.dovi={20,base,compression,bool(flags&1),bool(flags&2),bool(flags&4)};
        const bool ok=(base==0||base==4)&&compression==0&&flags==5;
        assert(DolbyStream(src)==ok);
        src.stereo_mode="";
        assert(DolbyStream(src)==ok);
        src.multiview=true;
        assert(StereoStream(src)&&!DolbyStream(src));
        src.multiview=false;
        src.stereo_mode="left_right";
        assert(StereoStream(src)&&!DolbyStream(src));
      }
  assert(P20IPT(20,0)&&!P20IPT(20,4));
  Frame frame;
  assert(!P20CompatibilityOnly(frame));
  frame.stereoMode="right_left";
  assert(P20CompatibilityOnly(frame));
  frame.stereoMode="mono";
  assert(!P20CompatibilityOnly(frame));
  frame.doviSourceBinding.id=2;
  assert(P20CompatibilityOnly(frame));
  frame.doviMetadata.source.id=2;
  assert(!P20CompatibilityOnly(frame));
  frame.doviMetadata.data=false;
  assert(P20CompatibilityOnly(frame));
  frame.doviMetadata.data=true;
  frame.doviSourceInfo.p20Dolby=false;
  assert(P20CompatibilityOnly(frame));
  for (auto profile : {5,7,8,10}) {
    Source src;
    src.dovi.dv_profile=profile;
    src.stereo_mode="";
    assert(!StereoStream(src)&&DolbyStream(src));
    assert(!P20IPT(profile,0));
    frame.doviSourceInfo.profile=profile;
    assert(!P20CompatibilityOnly(frame));
  }
}
'''
        with tempfile.TemporaryDirectory() as work:
            cpp = Path(work) / 'admission.cpp'
            cpp.write_text(source)
            binary = str(Path(work) / 'admission')
            self.run_command(['c++', '-std=c++20', '-Wall', '-Wextra', '-Werror',
                              '-I' + str(Path(tree) / 'xbmc'), str(cpp), '-o', binary])
            self.run_command([binary])

    def test_isolated_eyes_in_sdr_and_pq(self):
        required = ("CB1_TEST_ENGINE", "FFMPEG_TEST_PREFIX", "KODI_NATIVE_SOURCE_TREE")
        if not all(os.getenv(name) for name in required):
            self.skipTest("requires the prepared CB1, FFmpeg and Kodi sources")

        engine, prefix, kodi = (Path(os.environ[name]) for name in required)
        engine /= "src"
        kodi /= "xbmc"
        source = Path(__file__).with_name("mvhevc_p20_pixels.cpp").resolve()
        implementation = kodi / "cores/VideoPlayer/VideoRenderers/P20GLESRenderer.cpp"
        with tempfile.TemporaryDirectory() as directory:
            build = Path(directory)
            objects = []
            for name in ("dvbridge_placebo", "dvbridge_gl_frame"):
                output = build / f"{name}.o"
                self.run_command([
                    "gcc", "-std=gnu11", "-O2", "-ffunction-sections",
                    "-I" + str(engine), "-I" + str(prefix / "include"),
                    "-c", str(engine / (name + ".c")), "-o", str(output),
                ])
                objects.append(str(output))
            binary = str(build / "p20-pixels")
            self.run_command([
                "g++", "-std=c++20", "-O2", "-Wall", "-Wextra", "-Werror",
                "-I" + str(engine), "-I" + str(prefix / "include"), "-I" + str(kodi),
                str(source), str(implementation), *objects, "-Wl,--gc-sections",
                "-L" + str(prefix / "lib"), "-lplacebo", "-lavutil", "-lEGL", "-lGLESv2",
                "-o", binary,
            ])
            env = dict(os.environ, EGL_PLATFORM="surfaceless", LIBGL_ALWAYS_SOFTWARE="1",
                       GALLIUM_DRIVER="llvmpipe")
            env["LD_LIBRARY_PATH"] = os.pathsep.join(
                filter(None, [str(prefix / "lib"), env.get("LD_LIBRARY_PATH")]))
            output = self.run_command([binary], env)
            self.assertIn("Vertically packed eyes preserve the active-space gap", output)
            self.assertIn("8-bit HDR and missing metadata refused", output)

    def run_command(self, command, env=None):
        result = subprocess.run(command, env=env, text=True, capture_output=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout
