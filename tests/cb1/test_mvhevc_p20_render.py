# SPDX-License-Identifier: GPL-2.0-or-later
"""Run the actual Dolby Vision P20 eye reconstruction with Mesa EGL."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class P20RenderTest(unittest.TestCase):
    def test_p20_does_not_wait_for_a_managed_bridge_import(self):
        tree = os.getenv("KODI_NATIVE_SOURCE_TREE")
        if not tree:
            self.skipTest("requires the prepared Kodi source")
        gbm = Path(tree) / "xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp"
        text = gbm.read_text(encoding="utf-8")
        begin = text.index("const DVBRIDGE::OutputPreferences& preferences, bool allowModeSwitch) const")
        caps = text[begin:text.index("if (caps.stereoSource)", begin)]
        p20 = caps[caps.index("if (picture->doviSourceInfo.profile == 20)"):]
        self.assertIn("caps.processingKnown = true;", p20)
        self.assertIn("caps.nativeDV = caps.playerLed = false;", p20)
        self.assertIn("caps.processing.fill(unavailable);", p20)
        self.assertIn("OutputReason::SourceIneligible", p20)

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
