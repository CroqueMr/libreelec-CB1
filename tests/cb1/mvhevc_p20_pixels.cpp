// SPDX-License-Identifier: GPL-2.0-or-later
#include "cores/VideoPlayer/VideoRenderers/P20GLESRenderer.h"
#include "cores/VideoPlayer/DVDCodecs/Video/DVMetadataBuffer.h"
#include <EGL/egl.h>
#include <GLES3/gl3.h>
#include <GLES2/gl2ext.h>
#include <array>
#include <cassert>
#include <cstdio>
extern "C"
{
#include <libavutil/dovi_meta.h>
#include <libavutil/mem.h>
}

static CDVMetadataBuffer Metadata()
{
  size_t bytes{};
  AVDOVIMetadata* m = av_dovi_metadata_alloc(&bytes);
  assert(m);
  auto* h = av_dovi_get_header(m);
  h->disable_residual_flag = 1;
  h->bl_bit_depth = h->el_bit_depth = 10;
  h->vdr_bit_depth = 12;
  h->coef_log2_denom = 12;
  auto* color = av_dovi_get_color(m);
  color->signal_eotf = 65535;
  color->source_min_pq = 7;
  color->source_max_pq = 3079;
  for (int c = 0; c < 3; ++c)
  {
    color->ycc_to_rgb_offset[c] = {0, 1};
    for (int n = 0; n < 3; ++n)
      color->ycc_to_rgb_matrix[c*3+n] = color->rgb_to_lms_matrix[c*3+n] = {c == n, 1};
    auto& curve = av_dovi_get_mapping(m)->curves[c];
    curve.num_pivots = 2;
    curve.pivots[1] = 1023;
    curve.mapping_idc[0] = AV_DOVI_MAPPING_POLYNOMIAL;
    curve.poly_order[0] = 1;
    curve.poly_coef[0][1] = 4096;
  }
  CDVMetadataBuffer buffer;
  assert(buffer.Assign(reinterpret_cast<const uint8_t*>(m), bytes));
  av_free(m);
  return buffer;
}

static void Planes(dvbridge_gl_plane (&planes)[3], bool packed, bool left = true)
{
  GLuint tex[3];
  glGenTextures(3, tex);
  for (int i = 0; i < 3; ++i)
  {
    const int sub = i ? 2 : 1;
    const int width = (packed ? 32 : 16) / sub;
    const int height = 16 / sub;
    std::array<uint16_t, 16 * 32> data{};
    for (int y = 0; y < height; ++y)
      for (int x = 0; x < width; ++x)
        data[y * width + x] = ((packed ? x >= width / 2 : !left) ? 415 : 330) + y * sub * 4;
    glBindTexture(GL_TEXTURE_2D, tex[i]);
    glTexStorage2D(GL_TEXTURE_2D, 1, GL_R16_EXT, width, height);
    glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, width, height, GL_RED, GL_UNSIGNED_SHORT, data.data());
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    planes[i] = {tex[i], width, height};
  }
  assert(glGetError() == GL_NO_ERROR);
}

int main()
{
  EGLDisplay display = eglGetDisplay(EGL_DEFAULT_DISPLAY);
  assert(eglInitialize(display, nullptr, nullptr));
  assert(eglBindAPI(EGL_OPENGL_ES_API));
  const EGLint props[] = {EGL_SURFACE_TYPE, EGL_PBUFFER_BIT, EGL_RENDERABLE_TYPE, 0x40,
                          EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8, EGL_NONE};
  EGLConfig config;
  EGLint count;
  assert(eglChooseConfig(display, props, &config, 1, &count) && count == 1);
  const EGLint dimensions[] = {EGL_WIDTH, 48, EGL_HEIGHT, 24, EGL_NONE};
  const EGLint version[] = {EGL_CONTEXT_CLIENT_VERSION, 3, EGL_NONE};
  EGLSurface surface = eglCreatePbufferSurface(display, config, dimensions);
  EGLContext context = eglCreateContext(display, config, EGL_NO_CONTEXT, version);
  assert(eglMakeCurrent(display, surface, surface, context));
  printf("P20 GLES renderer: %s\n", glGetString(GL_RENDERER));
  {
    glViewport(0, 0, 48, 24);
    GLuint sdrFramebuffer, sdrTexture;
    glGenFramebuffers(1, &sdrFramebuffer);
    glBindFramebuffer(GL_FRAMEBUFFER, sdrFramebuffer);
    glGenTextures(1, &sdrTexture);
    glBindTexture(GL_TEXTURE_2D, sdrTexture);
    glTexStorage2D(GL_TEXTURE_2D, 1, GL_RGBA8, 48, 24);
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, sdrTexture, 0);
    assert(glCheckFramebufferStatus(GL_FRAMEBUFFER) == GL_FRAMEBUFFER_COMPLETE);
    auto metadata = Metadata();
    dvbridge_gl_plane packed[3], left[3], right[3];
    Planes(packed, true);
    Planes(left, false);
    Planes(right, false, false);
    CP20GLESRenderer renderer;
    const CRect view(0, 0, 16, 16);
    const CRect both(0, 0, 32, 16);
    const CRect full(0, 0, 48, 24);
    const CRect leftDest(0, 0, 24, 24);
    const CRect rightDest(24, 0, 48, 24);
    const auto draw = [&](auto& planes, bool stereo, const CRect& from, const CRect& to,
                          bool hdr = false, const CDVMetadataBuffer* input = nullptr) {
      return renderer.Render(DVBRIDGE_YUV420P10, planes, stereo ? 32 : 16, 16, stereo, from, to,
                             48, 24, hdr, false, AVCHROMA_LOC_LEFT, input ? *input : metadata);
    };
    using Pixels = std::array<uint8_t, 48 * 24 * 4>;
    const auto read = [] {
      Pixels p{};
      glReadPixels(0, 0, 48, 24, GL_RGBA, GL_UNSIGNED_BYTE, p.data());
      assert(glGetError() == GL_NO_ERROR);
      return p;
    };

    assert(draw(packed, true, both, full));
    auto pair = read();
    assert(draw(left, false, view, leftDest) && draw(right, false, view, rightDest));
    auto independent = read();
    assert(pair == independent);
    assert(pair[4 * 3] < pair[4 * 41]);
    assert(pair[4 * 3] > pair[48 * 22 * 4 + 4 * 3]);

    glClearColor(0, 0, 0, 1);
    glClear(GL_COLOR_BUFFER_BIT);
    glEnable(GL_SCISSOR_TEST);
    glScissor(0, 0, 24, 24);
    assert(draw(packed, true, view, leftDest));
    GLint scissor[4]{};
    glGetIntegerv(GL_SCISSOR_BOX, scissor);
    assert(glIsEnabled(GL_SCISSOR_TEST) && scissor[2] == 24);
    glScissor(24, 0, 24, 24);
    assert(draw(packed, true, CRect(16, 0, 32, 16), rightDest));
    glDisable(GL_SCISSOR_TEST);
    assert(read() == pair);
    printf("SDR packed eyes and scissor-correct individual eyes match independent reconstruction.\n");

    // Reproduce the two projected viewports of a vertically frame-packed scanout,
    // with an active-space gap. The two eyes must never spill into that gap.
    const CRect top(0, 0, 48, 10);
    const CRect bottom(0, 14, 48, 24);
    glClear(GL_COLOR_BUFFER_BIT);
    glEnable(GL_SCISSOR_TEST);
    glViewport(0, 14, 48, 10);
    glScissor(0, 14, 48, 10);
    assert(draw(packed, true, view, top));
    glViewport(0, 0, 48, 10);
    glScissor(0, 0, 48, 10);
    assert(draw(packed, true, CRect(16, 0, 32, 16), bottom));
    GLint viewport[4]{};
    glGetIntegerv(GL_VIEWPORT, viewport);
    assert(viewport[1] == 0 && viewport[3] == 10);
    auto vertical = read();
    glDisable(GL_SCISSOR_TEST);
    glViewport(0, 0, 48, 24);
    glClear(GL_COLOR_BUFFER_BIT);
    assert(draw(left, false, view, top) && draw(right, false, view, bottom));
    assert(read() == vertical);
    for (unsigned y = 10; y < 14; ++y)
      for (unsigned x = 0; x < 48; ++x)
        assert(vertical[4 * (y * 48 + x)] == 0);
    printf("Vertically packed eyes preserve the active-space gap and GL viewport.\n");

    CDVMetadataBuffer invalid;
    assert(!draw(packed, true, both, full, false, &invalid));
    assert(!draw(packed, true, both, full, true));

    GLuint fb, tex;
    glGenFramebuffers(1, &fb);
    glBindFramebuffer(GL_FRAMEBUFFER, fb);
    glGenTextures(1, &tex);
    glBindTexture(GL_TEXTURE_2D, tex);
    glTexStorage2D(GL_TEXTURE_2D, 1, GL_RGB10_A2, 48, 24);
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, tex, 0);
    assert(glCheckFramebufferStatus(GL_FRAMEBUFFER) == GL_FRAMEBUFFER_COMPLETE);
    assert(draw(packed, true, both, full, true));
    const auto readHDR = [] {
      std::array<uint32_t, 48 * 24> p{};
      glReadPixels(0, 0, 48, 24, GL_RGBA, GL_UNSIGNED_INT_2_10_10_10_REV, p.data());
      assert(glGetError() == GL_NO_ERROR);
      return p;
    };
    auto hdrPair = readHDR();
    assert(draw(left, false, view, leftDest, true) && draw(right, false, view, rightDest, true));
    assert(readHDR() == hdrPair);
    assert((hdrPair[3] & 1023) < (hdrPair[41] & 1023));
    assert((hdrPair[3] & 1023) > (hdrPair[48 * 22 + 3] & 1023));
    printf("10-bit PQ eyes match independent reconstruction. 8-bit HDR and missing metadata refused.\n");
    glDeleteFramebuffers(1, &fb);
    glDeleteTextures(1, &tex);
    glDeleteFramebuffers(1, &sdrFramebuffer);
    glDeleteTextures(1, &sdrTexture);
  }
  eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
  eglDestroyContext(display, context);
  eglDestroySurface(display, surface);
  eglTerminate(display);
}
