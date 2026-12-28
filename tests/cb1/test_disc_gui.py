"""Disc palettes and source order through Kodi's actual GLES framebuffer passes."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from gui_composite_fixture import stereo_helpers
from shipped_kodi import shipped_code
from test_native_video_source import TREE, body

ROOT = Path(__file__).resolve().parents[2]


def disc_program():
    native = shipped_code('xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp')
    shader = shipped_code('xbmc/rendering/gles/GuiCompositeShaderGLES.cpp')
    renderers = 'xbmc/cores/VideoPlayer/VideoRenderers/'
    bridge = shipped_code(renderers + 'DVBridgeGLES.h')
    render = shipped_code(renderers + 'OverlayRenderer.cpp')
    container = shipped_code('xbmc/cores/VideoPlayer/DVDOverlayContainer.cpp')
    utility = shipped_code(renderers + 'OverlayRendererUtil.cpp')
    image = shipped_code(renderers + 'OverlayRendererGLES.cpp')
    upload = image[image.index('    m_pma = !!USE_PREMULTIPLIED_ALPHA;') if 'UploadPQPalette(' in image
                   else image.index('    std::vector<uint32_t> rgba(o.width * o.height);'):
                   image.index('  glBindTexture(GL_TEXTURE_2D, 0);', image.index('if (o.palette.empty()'))]
    fixture = (ROOT / 'CB1/tests/gui_final_hdr10.cpp').read_text()
    program = fixture[:fixture.index('int main(')].replace('width=8,height=2;', 'width=8,height=12;')
    program += (ROOT / 'CB1/tests/gui_disc_layers.cpp').read_text()
    replacements = {
        'GUI_STEREO_HELPERS': stereo_helpers(native),
        'GUI_COMPOSITE_BODY': body(native, 'void CWinSystemGbmGLESContext::CompositeGui()'),
        'GUI_SHADER_ENABLE_BODY': body(shader, 'bool CGuiCompositeShaderGLES::OnEnabled()'),
        'GUI_HDR_TARGET_BODY': body(bridge, 'bool GetHDR10OutputTarget('),
        'BEGIN_SUBTITLE': body(native, 'bool CWinSystemGbmGLESContext::BeginDVPQSubtitle('),
        'END_SUBTITLE': body(native, 'void CWinSystemGbmGLESContext::EndDVPQSubtitle('),
        'RECORD_SUBTITLE': body(native, 'void CWinSystemGbmGLESContext::RecordDVSubtitle('),
        'OVERLAY_RENDER': body(render, 'void CRenderer::Render(int idx, float depth)'),
        'SELECT_OVERLAYS': body(render, 'void CRenderer::UpdateOverlays('),
        'ADD_OVERLAY': body(container, 'void CDVDOverlayContainer::ProcessAndAddOverlayIfValid('),
        'CLEAN_OVERLAYS': body(container, 'void CDVDOverlayContainer::CleanUp('),
        'CONVERT_PALETTE': body(utility, 'void convert_rgba(const CDVDOverlayImage&'),
        'PQ_UPLOAD': body(utility, 'bool UploadPQPalette(') if 'bool UploadPQPalette(' in utility else '{return false;}',
        'PACK_COLOR': body(utility, 'static uint32_t build_rgba(int a,'),
        'PALETTE_UPLOAD': upload.rsplit('}', 1)[0],
        'SAMPLE_SETUP': fixture[fixture.index('int main('):fixture.index('  // Dyadic PQ inputs')],
    }
    for key, value in replacements.items():
        program = program.replace(key, value)
    return program


class DiscGUI(unittest.TestCase):
    def test_disc_palette_and_layer_order(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            cpp, binary = directory / 'check.cpp', directory / 'check'
            cpp.write_text(disc_program())
            (directory / 'PlatformDefs.h').write_text('')
            build = subprocess.run(['c++', '-std=c++20', '-I', str(directory), '-I', str(ROOT / 'CB1/src'),
                                    '-I', str(TREE / 'xbmc'), str(cpp), '-lEGL', '-lGLESv2',
                                    '-o', str(binary)], capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stderr)
            run = subprocess.run([str(binary), str(TREE / 'system/shaders/GLES/2.0/gles_gui_composite.frag')],
                                 capture_output=True, text=True,
                                 env=dict(os.environ, EGL_PLATFORM='surfaceless',
                                          LIBGL_ALWAYS_SOFTWARE='1'))
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
