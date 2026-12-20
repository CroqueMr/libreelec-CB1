"""Render Kodi's direct SDR GUI on Mesa and check black and white at each depth."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_video_source import TREE, body

ROOT = Path(__file__).resolve().parents[2]


class SDRGuiRange(unittest.TestCase):
    def test_depth_changes_without_leaving_limited_range(self):
        fixture = (ROOT / 'CB1/tests/gui_final_hdr10.cpp').read_text()
        helpers = fixture[fixture.index('GLuint shader('):fixture.index('struct GUIFramebuffer')]
        egl = fixture[fixture.index('EGLDisplay display='):fixture.index('std::ifstream file(argv')]
        source = (TREE / 'xbmc/rendering/RenderSystem.cpp').read_text()
        defines = body(source, 'std::string CRenderSystemBase::GuiRangeDefines()')
        program = r'''
#include <EGL/egl.h>
#include <GLES3/gl3.h>
#include <fmt/format.h>
#include <cassert>
#include <cmath>
#include <fstream>
#include <iostream>
#include "utils/SDROutputGamut.h"
HELPERS
int depth, m_guiLimitedDepth;
int GuiLimitedDepth() { return depth; }
std::string GuiRangeDefines() DEFINES
int main(int argc, char** argv) {
  constexpr int width=1, height=1;
  SETUP
  std::ifstream file(argv[1]);
  const std::string source((std::istreambuf_iterator<char>(file)), {});
  framebuffer(texture(1,1,nullptr));
  const float quad[]={-1,-1,1,-1,-1,1,1,1};
  const float identity[]={1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1};
  for (int bits : {0,8,10,12,8,0}) {
    depth=bits;
    std::string code=source;
    code.insert(code.find('\n',code.find("#version"))+1,GuiRangeDefines());
    assert(m_guiLimitedDepth==bits);
    GLuint id=program(code);
    glUseProgram(id);
    glUniformMatrix4fv(glGetUniformLocation(id,"u_proj"),1,GL_FALSE,identity);
    GLint pos=glGetAttribLocation(id,"a_pos");
    glVertexAttribPointer(pos,2,GL_FLOAT,GL_FALSE,0,quad);
    glEnableVertexAttribArray(pos);
    for (float level : {0.f,1.f}) {
      glUniform4f(glGetUniformLocation(id,"m_unicol"),level,level,level,1);
      glDrawArrays(GL_TRIANGLE_STRIP,0,4);
      float rgba[4]{};
      glReadPixels(0,0,1,1,GL_RGBA,GL_FLOAT,rgba);
      assert(glGetError()==GL_NO_ERROR && rgba[3]==1);
      for (int c=0;c<3;c++) {
        if (bits)
          assert(std::lround(rgba[c]*((1<<bits)-1))==((level?235:16)<<(bits-8)));
        else
          assert(rgba[c]==level);
      }
    }
    glDeleteProgram(id);
  }
}
'''
        program = program.replace('HELPERS', helpers).replace('SETUP', egl)
        program = program.replace('DEFINES', defines.replace('StringUtils::Format', 'fmt::format'))
        with tempfile.TemporaryDirectory() as work:
            exe = Path(work) / 'gui'
            subprocess.run(['c++', '-std=c++20', '-I', TREE/'xbmc', '-x', 'c++', '-',
                            '-lfmt', '-lEGL', '-lGLESv2', '-o', exe],
                           input=program, text=True, check=True)
            subprocess.run([exe, TREE/'system/shaders/GLES/2.0/gles_shader_default.frag'],
                           env=dict(os.environ, EGL_PLATFORM='surfaceless',
                                    LIBGL_ALWAYS_SOFTWARE='1'), check=True)
