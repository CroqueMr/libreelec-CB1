"""Check the Pascal HDR10 scanout format negotiation and GLES copy."""
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from shipped_kodi import shipped_code


class PascalHDR10Scanout(unittest.TestCase):
    def test_scanout_uses_the_plane_format_through_gbm_egl_and_drm(self):
        tree = os.environ.get("KODI_NATIVE_SOURCE_TREE")
        if not tree:
            self.skipTest("Requires the selected Kodi source and header")
        directory = Path(tree) / "xbmc/windowing/gbm"
        source = (directory / "PascalHDR10Scanout.cpp").read_text()
        methods = []
        for signature in (
            "CPascalHDR10Scanout::Create(",
            "CPascalHDR10Scanout::CreatePacked422(",
            "CPascalHDR10Scanout::~CPascalHDR10Scanout",
            "CPascalHDR10Scanout::Init",
        ):
            method = re.search(r"^[^\n]*" + re.escape(signature) + r".*?^}", source, re.S | re.M)
            self.assertIsNotNone(method, signature)
            methods.append(method.group())

        fixture = Path(__file__).with_name("nvidia_pascal") / "hdr10_scanout.cpp"
        program = fixture.read_text().replace("// PASCAL_SCANOUT_METHODS", "\n\n".join(methods))
        with tempfile.TemporaryDirectory() as tmp:
            code = Path(tmp) / "scanout.cpp"
            binary = Path(tmp) / "scanout"
            code.write_text(program)
            subprocess.run(["c++", "-std=c++17", "-I", str(directory), str(code), "-o",
                            str(binary)], check=True)
            subprocess.run([str(binary)], check=True)

    def test_native_hdr10_packed_codes(self):
        tree = os.environ.get("KODI_NATIVE_SOURCE_TREE")
        if not tree:
            self.skipTest("Requires the selected Kodi source")
        env = os.environ.copy()
        if prefix := env.get("FFMPEG_TEST_PREFIX"):
            env["CPATH"] = os.pathsep.join(filter(None, (env.get("CPATH"), f"{prefix}/include")))
        subprocess.run(["python3", str(Path(tree) / "tools/test_native_hdr10.py")],
                       check=True, env=env)

    def test_gpu_flip_keeps_ten_bit_codes(self):
        source = shipped_code("xbmc/windowing/gbm/PascalHDR10Scanout.cpp")
        method = re.search(r"bool FlipHDR10Frame\(.*?^}", source, re.S | re.M)
        self.assertIsNotNone(method, "Pascal scanout has no GLES flip")
        bindings = re.search(r"struct FramebufferBindings\n\{.*?^};", source, re.S | re.M)
        self.assertIsNotNone(bindings, "GLES blit must restore the framebuffer bindings")
        probe = re.search(r"bool CPascalHDR10Scanout::Probe\(.*?^}", source, re.S | re.M)
        self.assertIsNotNone(probe, "Pascal scanout must verify both 10-bit carriers")
        program = r'''
#include <EGL/egl.h>
#include <GLES3/gl3.h>
#include <array>
#include <cassert>

struct CPascalHDR10Scanout
{
  struct Buffer
  {
    GLuint framebuffer;
  };
  std::array<Buffer, 2> m_buffers;
  GLuint m_source;
  int m_width{2}, m_height{2};
  bool Probe(bool copyForReadback) const;
};

METHOD

int main()
{
  const EGLDisplay display = eglGetDisplay(EGL_DEFAULT_DISPLAY);
  assert(eglInitialize(display, nullptr, nullptr));
  assert(eglBindAPI(EGL_OPENGL_ES_API));
  const EGLint attributes[] = {EGL_SURFACE_TYPE, EGL_PBUFFER_BIT,
                              EGL_RENDERABLE_TYPE, EGL_OPENGL_ES3_BIT, EGL_NONE};
  EGLConfig config;
  EGLint count;
  assert(eglChooseConfig(display, attributes, &config, 1, &count) && count);
  const EGLint contextAttributes[] = {EGL_CONTEXT_CLIENT_VERSION, 3, EGL_NONE};
  const auto context = eglCreateContext(display, config, EGL_NO_CONTEXT, contextAttributes);
  const EGLint pbufferAttributes[] = {EGL_WIDTH, 2, EGL_HEIGHT, 2, EGL_NONE};
  const auto surface = eglCreatePbufferSurface(display, config, pbufferAttributes);
  assert(eglMakeCurrent(display, surface, surface, context));

  GLuint fb[3], textures[3];
  glGenFramebuffers(3, fb);
  glGenTextures(3, textures);
  for (int i = 0; i < 3; ++i)
  {
    glBindTexture(GL_TEXTURE_2D, textures[i]);
    glTexStorage2D(GL_TEXTURE_2D, 1, GL_RGB10_A2, 2, 2);
    glBindFramebuffer(GL_FRAMEBUFFER, fb[i]);
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, textures[i], 0);
    assert(glCheckFramebufferStatus(GL_FRAMEBUFFER) == GL_FRAMEBUFFER_COMPLETE);
  }
  glBindFramebuffer(GL_FRAMEBUFFER, fb[0]);
  glClearColor(0, 0, 0, 1);
  glClear(GL_COLOR_BUFFER_BIT);
  glEnable(GL_SCISSOR_TEST);
  glScissor(0, 0, 2, 1);
  glClearColor(65.f / 1023, 513.f / 1023, 937.f / 1023, 1);
  glClear(GL_COLOR_BUFFER_BIT);
  assert(FlipHDR10Frame(fb[0], fb[1], 2, 2));
  assert(glIsEnabled(GL_SCISSOR_TEST));
  GLint bound;
  glGetIntegerv(GL_DRAW_FRAMEBUFFER_BINDING, &bound);
  assert(static_cast<GLuint>(bound) == fb[0]);
  glBindFramebuffer(GL_READ_FRAMEBUFFER, fb[1]);
  GLuint pixels[2];
  glReadPixels(0, 0, 1, 2, GL_RGBA, GL_UNSIGNED_INT_2_10_10_10_REV, pixels);
  assert(glGetError() == GL_NO_ERROR);
  assert((pixels[0] & 0x3fffffff) == 0);
  assert(pixels[1] == (65u | (513u << 10) | (937u << 20) | (3u << 30)));

  const CPascalHDR10Scanout scanout{{{{fb[1]}, {fb[2]}}}, fb[0]};
  assert(scanout.Probe(true));
  assert(glIsEnabled(GL_SCISSOR_TEST));
  glDisable(GL_SCISSOR_TEST);
  assert(scanout.Probe(false));
  assert(!glIsEnabled(GL_SCISSOR_TEST));
  eglTerminate(display);
}
'''.replace("METHOD", "\n".join((bindings.group(), method.group(), probe.group())))
        with tempfile.TemporaryDirectory() as tmp:
            code = Path(tmp) / "flip.cpp"
            binary = Path(tmp) / "flip"
            code.write_text(program)
            subprocess.run(["c++", "-std=c++17", str(code), "-o", str(binary),
                            "-lEGL", "-lGLESv2"], check=True)
            subprocess.run(["env", "EGL_PLATFORM=surfaceless", "LIBGL_ALWAYS_SOFTWARE=1",
                            str(binary)], check=True)


if __name__ == "__main__":
    unittest.main()
