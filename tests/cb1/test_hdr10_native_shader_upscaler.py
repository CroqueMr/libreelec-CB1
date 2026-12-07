from pathlib import Path
import unittest
from test_native_video_source import TREE, body


class HDR10NativeUpscaler(unittest.TestCase):
    def test_shader_scaler_grades_and_publishes_the_same_video_frame(self):
        renderer = (TREE / "xbmc/cores/VideoPlayer/VideoRenderers/LinuxRendererGLES.cpp").read_text()
        upscale = body(renderer, "bool CLinuxRendererGLES::RenderShaderUpscaler(")
        self.assertIn("PrepareNativeCurve(buf, m_currentField, &profile)", upscale)
        self.assertIn("pl_render_image_cb1_curve", upscale)
        self.assertIn("scaler.externalPasses.AllExecuted()", upscale)
        self.assertLess(upscale.index("scaler.redraw.Render("), upscale.index("StageNativeCurve("))
        self.assertIn("profile.hdr_mapping", upscale)

    def test_repeated_upscaled_pictures_keep_the_grade_in_the_cache_identity(self):
        redraw = (TREE / "xbmc/cores/VideoPlayer/VideoRenderers/ShaderUpscalerRedraw.h").read_text()
        self.assertIn("gradeRevision", body(redraw, "struct Key"))
        self.assertIn("gradeRevision", body(redraw, "bool Render("))
