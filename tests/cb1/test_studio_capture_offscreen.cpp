/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "rendering/capture/CaptureReadback.h"
#include "rendering/capture/CaptureConvert.h"
#include "rendering/capture/CaptureTypes.h"
#include <EGL/egl.h>
#include <GLES3/gl3.h>
#include <cassert>
#include <cstring>
#include <vector>
extern "C" {
#include <libswscale/swscale.h>
}

using namespace KODI::RENDERING::CAPTURE;
// Stub only unrelated engine/LLDV setup; the extracted managed SDR tap calls
// the real GPU downscaler and existing range/gamma normalization.
#include "cores/VideoPlayer/VideoRenderers/DVBridgeScreenshot.h"
enum { DVBRIDGE_MODE_MASTER_REFERENCE, DVBRIDGE_MODE_REFERENCE_COMPACT, DVBRIDGE_MODE_SDR, DVBRIDGE_MODE_STANDARD,
       DVBRIDGE_MODE_HDR10, PL_COLOR_PRIM_BT_2020, PL_COLOR_PRIM_BT_709,
       PL_INTENT_RELATIVE_COLORIMETRIC };
struct pl_tex_params { int w{1280}, h{720}, format{}; bool renderable{}, sampleable{}; };
struct Texture { pl_tex_params params; GLuint texture{}, framebuffer{}; };
using pl_tex = Texture*;
unsigned allocations{}, resolves{};
pl_tex pl_tex_create(int, const pl_tex_params* params)
{
  assert(params->w == 640 && params->h == 360 && params->renderable);
  ++allocations;
  GLint read{}, draw{}, binding{};
  glGetIntegerv(GL_READ_FRAMEBUFFER_BINDING, &read);
  glGetIntegerv(GL_DRAW_FRAMEBUFFER_BINDING, &draw);
  glGetIntegerv(GL_TEXTURE_BINDING_2D, &binding);
  auto* result = new Texture{*params};
  glGenTextures(1, &result->texture);
  glBindTexture(GL_TEXTURE_2D, result->texture);
  glTexImage2D(GL_TEXTURE_2D, 0, GL_RGB10_A2, params->w, params->h, 0, GL_RGBA,
               GL_UNSIGNED_INT_2_10_10_10_REV, nullptr);
  glGenFramebuffers(1, &result->framebuffer);
  glBindFramebuffer(GL_DRAW_FRAMEBUFFER, result->framebuffer);
  glFramebufferTexture2D(GL_DRAW_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, result->texture, 0);
  assert(glCheckFramebufferStatus(GL_DRAW_FRAMEBUFFER) == GL_FRAMEBUFFER_COMPLETE);
  glBindFramebuffer(GL_DRAW_FRAMEBUFFER, draw);
  glBindFramebuffer(GL_READ_FRAMEBUFFER, read);
  glBindTexture(GL_TEXTURE_2D, binding);
  return result;
}
void pl_tex_destroy(int, pl_tex* texture)
{
  if (!*texture) return;
  glDeleteFramebuffers(1, &(*texture)->framebuffer);
  glDeleteTextures(1, &(*texture)->texture);
  delete *texture;
  *texture = nullptr;
}
void pl_opengl_unwrap(int, pl_tex texture, void*, void*, GLuint* framebuffer)
{
  *framebuffer = texture->framebuffer;
}
// Model the engine's equal-size resolve contract. Its color transform is tested separately.
bool dvbridge_resolve_player_led_rgb10(int, int*, pl_tex linear, pl_tex pq, bool flip)
{
  assert(!flip && linear->params.sampleable && linear->params.w == pq->params.w &&
         linear->params.h == pq->params.h);
  ++resolves;
  const bool scissor = glIsEnabled(GL_SCISSOR_TEST);
  glDisable(GL_SCISSOR_TEST);
  glBindFramebuffer(GL_READ_FRAMEBUFFER, linear->framebuffer);
  glBindFramebuffer(GL_DRAW_FRAMEBUFFER, pq->framebuffer);
  glBlitFramebuffer(0, 0, 640, 360, 0, 0, 640, 360, GL_COLOR_BUFFER_BIT, GL_NEAREST);
  if (scissor) glEnable(GL_SCISSOR_TEST);
  return glGetError() == GL_NO_ERROR;
}
struct pl_matrix3x3 { float m[3][3]; };
const pl_matrix3x3 pl_matrix3x3_identity{{{1,0,0},{0,1,0},{0,0,1}}};
int pl_raw_primaries_get(int primary) { return primary; }
pl_matrix3x3 pl_get_color_mapping_matrix(int, int, int) { return pl_matrix3x3_identity; }
struct EngineOutput { struct { int primaries; } container; };
struct CDVBridgeGLES {
  bool m_prepared{true}, m_direct{true}, m_hdr10{true}, m_playerLed{}, m_pendingExpansion{}, m_hdr10Limited{};
  Texture scanout;
  pl_tex m_scanout{&scanout}, m_playerLedPicture{};
  unsigned m_scanoutFramebuffer{}, m_outputBits{8};
  int m_effectiveMode{DVBRIDGE_MODE_SDR}, m_renderer{}, m_playerLedPolicy{};
  struct { int gpu{}; } gl;
  decltype(gl)* m_gl{&gl};
  struct { int sdrPreset{1}; double sdrGamma{2.2}; } m_requested;
  bool RegradedNativeDV() const { return false; }
  bool StandardDVScreenshot() const { return m_effectiveMode == DVBRIDGE_MODE_STANDARD; }
  bool ResolvedPolicyDVScreenshot() const
  {
    // This GPU fixture uses only SDR, HDR10 and player-led, which do not use
    // the serialized TV-led carrier (covered by the master readback fixture).
    assert(m_hdr10 || m_playerLed || m_effectiveMode == DVBRIDGE_MODE_SDR);
    return false;
  }
  GLuint GetPQFramebuffer(bool forGUI) { assert(!forGUI); return 0; }
  const EngineOutput* HDR10Output() const { return nullptr; }
  bool ReadScreenshot(ReadbackBuffer&, bool, unsigned, unsigned, StudioReferenceCarrier*) { return false; }
  bool ReadScaledScreenshot(ReadbackBuffer&, unsigned, unsigned, StudioReferenceCarrier* = nullptr);
};
#include "bridge_impl.h"


static void CheckCarrier(unsigned width, unsigned bound, unsigned expectedWidth)
{
  constexpr unsigned height = 13;
  std::vector<uint8_t> bytes(width * height * 4);
  for (unsigned y = 0; y < height; ++y)
    for (unsigned x = 0; x < width; ++x)
    {
      auto* pixel = &bytes[(y * width + x) * 4];
      pixel[0] = x;
      pixel[1] = x >> 8;
      pixel[2] = y;
      pixel[3] = 255;
    }
  GLuint texture{}, framebuffer{};
  glGenTextures(1, &texture);
  glBindTexture(GL_TEXTURE_2D, texture);
  glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, width, height, 0, GL_RGBA, GL_UNSIGNED_BYTE, bytes.data());
  glGenFramebuffers(1, &framebuffer);
  glBindFramebuffer(GL_READ_FRAMEBUFFER, framebuffer);
  glFramebufferTexture2D(GL_READ_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, texture, 0);
  assert(glCheckFramebufferStatus(GL_READ_FRAMEBUFFER) == GL_FRAMEBUFFER_COMPLETE);
  ReadbackBuffer out;
  assert(ReadScaledFramebufferRegion(0, 0, width, height, bound, 360, 8, true, out, true));
  assert(out.width == expectedWidth && out.stride == -int(4 * expectedWidth));
  for (unsigned y = 0; y < out.height; ++y)
    for (unsigned col = 0; col < out.width; col += 2)
    {
      const unsigned srcX = ((col + 1) * width / (2 * out.width)) * 2;
      const unsigned srcY = (2 * y + 1) * height / (2 * out.height);
      assert(!std::memcmp(&out.pixels[(y * out.width + col) * 4],
                          &bytes[(srcY * width + srcX) * 4], 8));
    }
  assert(!ReadScaledFramebufferRegion(1, 0, width - 2, height, bound, 360, 8, true, out, true));
  GLint read{}, draw{}, boundTex{};
  glGetIntegerv(GL_READ_FRAMEBUFFER_BINDING, &read);
  glGetIntegerv(GL_DRAW_FRAMEBUFFER_BINDING, &draw);
  glGetIntegerv(GL_TEXTURE_BINDING_2D, &boundTex);
  assert(read == int(framebuffer) && draw == 0 && boundTex == int(texture));
  assert(glIsEnabled(GL_SCISSOR_TEST));
  glDeleteFramebuffers(1, &framebuffer);
  glDeleteTextures(1, &texture);
}

static void checkTransfer(int depth)
{
  ReadbackBuffer reference, pending;
  assert(ReadFramebufferRegion(0, 0, 1280, 720, depth, true, reference));
  GLuint bound{};
  glGenBuffers(1, &bound);
  glBindBuffer(GL_PIXEL_PACK_BUFFER, bound);
  glPixelStorei(GL_PACK_ALIGNMENT, 8);
  glPixelStorei(GL_PACK_ROW_LENGTH, 1300);
  glPixelStorei(GL_PACK_SKIP_ROWS, 1);
  glPixelStorei(GL_PACK_SKIP_PIXELS, 4);
  CReadbackTransfer transfer;
  pending.transfer = &transfer;
  assert(ReadFramebufferRegion(0, 0, 1280, 720, depth, true, pending));
  assert(transfer.Active() && !pending.pixels);
  assert(pending.format == reference.format && pending.stride == reference.stride);
  GLint current{};
  glGetIntegerv(GL_PIXEL_PACK_BUFFER_BINDING, &current);
  assert(static_cast<unsigned>(current) == bound);
  glGetIntegerv(GL_PACK_ALIGNMENT, &current);
  assert(current == 8);
  glGetIntegerv(GL_PACK_ROW_LENGTH, &current);
  assert(current == 1300);
  glGetIntegerv(GL_PACK_SKIP_ROWS, &current);
  assert(current == 1);
  glGetIntegerv(GL_PACK_SKIP_PIXELS, &current);
  assert(current == 4);
  glPixelStorei(GL_PACK_ALIGNMENT, 4);
  glPixelStorei(GL_PACK_ROW_LENGTH, 0);
  glPixelStorei(GL_PACK_SKIP_ROWS, 0);
  glPixelStorei(GL_PACK_SKIP_PIXELS, 0);
  glFinish();
  assert(transfer.Poll(pending.pixels) == CReadbackTransfer::Status::COMPLETE);
  assert(!std::memcmp(pending.pixels.get(), reference.pixels.get(), 720 * -reference.stride));
  transfer.Reset();
  assert(!transfer.Active());
  glGetIntegerv(GL_PIXEL_PACK_BUFFER_BINDING, &current);
  assert(static_cast<unsigned>(current) == bound);
  assert(ReadFramebufferRegion(0, 0, 1280, 720, depth, true, pending));
  transfer.Reset();
  assert(transfer.Poll(pending.pixels) == CReadbackTransfer::Status::FAILED);
  glDeleteBuffers(1, &bound);
  assert(glGetError() == GL_NO_ERROR);
}

int main()
{
  StudioPresentedDynamicPeak dynamic;
  const StudioFrameIdentity frame{7, 42, 1530, 3, 5, 6};
  const std::array<float, 3> measured{33.4f, 1000, 20};
  const std::array<float, 3> repaint{0, 1000, 0};
  assert(dynamic.Resolve(frame, repaint) == repaint);
  dynamic.Remember(frame, measured);
  assert(dynamic.Resolve(frame, repaint) == measured);
  dynamic.Remember(frame, repaint);
  assert(dynamic.Resolve(frame, repaint) == measured);
  auto afterSeek = frame;
  ++afterSeek.generation;
  assert(dynamic.Resolve(afterSeek, repaint) == repaint);
  auto afterEdit = frame;
  ++afterEdit.profileRevision;
  assert(dynamic.Resolve(afterEdit, repaint) == repaint);
  auto afterResume = frame;
  ++afterResume.picture;
  assert(dynamic.Resolve(afterResume, repaint) == repaint);
  const std::array<float, 3> unsupported{-1, 1000, 0};
  assert(dynamic.Resolve(frame, unsupported) == unsupported);
  dynamic.Remember(frame, unsupported);
  assert(dynamic.Resolve(frame, repaint) == repaint);

  assert(dvbridge_mode_native_reference(DVBRIDGE_MODE_MASTER_REFERENCE));
  assert(dvbridge_mode_native_reference(DVBRIDGE_MODE_REFERENCE_COMPACT));
  assert(!dvbridge_mode_native_reference(DVBRIDGE_MODE_STANDARD));
  const EGLDisplay display = eglGetDisplay(EGL_DEFAULT_DISPLAY);
  assert(eglInitialize(display, nullptr, nullptr));
  assert(eglBindAPI(EGL_OPENGL_ES_API));
  const EGLint configAttrs[] = {EGL_SURFACE_TYPE, EGL_PBUFFER_BIT, EGL_RENDERABLE_TYPE,
                               EGL_OPENGL_ES3_BIT, EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8,
                               EGL_BLUE_SIZE, 8, EGL_NONE};
  EGLConfig config;
  EGLint count{};
  assert(eglChooseConfig(display, configAttrs, &config, 1, &count) && count);
  const EGLint surfaceAttrs[] = {EGL_WIDTH, 1280, EGL_HEIGHT, 720, EGL_NONE};
  const EGLSurface surface = eglCreatePbufferSurface(display, config, surfaceAttrs);
  const EGLint contextAttrs[] = {EGL_CONTEXT_CLIENT_VERSION, 3, EGL_NONE};
  const EGLContext context = eglCreateContext(display, config, EGL_NO_CONTEXT, contextAttrs);
  assert(eglMakeCurrent(display, surface, surface, context));
  glClearColor(1, 0, 0, 1);
  glClear(GL_COLOR_BUFFER_BIT);
  glEnable(GL_SCISSOR_TEST);
  glScissor(0, 360, 1280, 360);
  glClearColor(0, 0, 1, 1);
  glClear(GL_COLOR_BUFFER_BIT);

  ReadbackBuffer result;
  checkTransfer(8);
  assert(ReadScaledFramebufferRegion(0, 0, 1280, 720, 640, 360, 8, true, result));
  assert(result.width == 640 && result.height == 360);
  assert(result.stride == -2560);
  assert(result.pixels[0] > 240 && result.pixels[2] < 8);
  assert(result.pixels[359 * 2560] < 8 && result.pixels[359 * 2560 + 2] > 240);
  assert(glIsEnabled(GL_SCISSOR_TEST));
  GLint read{}, draw{};
  glGetIntegerv(GL_READ_FRAMEBUFFER_BINDING, &read);
  glGetIntegerv(GL_DRAW_FRAMEBUFFER_BINDING, &draw);
  assert(read == 0 && draw == 0);

  assert(ReadScaledFramebufferRegion(0, 0, 720, 720, 640, 360, 8, true, result));
  assert(result.width == 360 && result.height == 360);
  assert(!ReadScaledFramebufferRegion(0, 0, 1280, 720, 0, 360, 8, true, result));
  // The actual GBM SDR conversion scanout is framebuffer zero, not missing.
  CDVBridgeGLES bridge;
  assert(bridge.ReadScaledScreenshot(result,640,360));
  assert(result.width==640 && result.height==360 && result.stride==-640*8);
  assert(result.format==AV_PIX_FMT_RGBA64LE && result.colorEncodingVerified);
  const auto* decoded=reinterpret_cast<const uint16_t*>(result.pixels.get());
  assert(decoded[0]==65535 && decoded[2]==0);
  assert(decoded[359*640*4]==0 && decoded[359*640*4+2]==65535);
  bridge.m_effectiveMode=DVBRIDGE_MODE_HDR10;
  bridge.m_direct=false;
  assert(!bridge.ReadScaledScreenshot(result,640,360)); // missing logical PQ FBO

  CheckCarrier(3840, 640, 640);
  CheckCarrier(3840, 960, 960);
  CheckCarrier(1920, 960, 960);
  CheckCarrier(74, 33, 32);

  // Deep logical PQ pixels preserve the code until the consumer-side CMS.
  GLuint texture{}, framebuffer{};
  glGenTextures(1, &texture);
  glBindTexture(GL_TEXTURE_2D, texture);
  glTexImage2D(GL_TEXTURE_2D, 0, GL_RGB10_A2, 2048, 1088, 0, GL_RGBA,
               GL_UNSIGNED_INT_2_10_10_10_REV, nullptr);
  glGenFramebuffers(1, &framebuffer);
  glBindFramebuffer(GL_FRAMEBUFFER, framebuffer);
  glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D,
                         texture, 0);
  assert(glCheckFramebufferStatus(GL_FRAMEBUFFER) == GL_FRAMEBUFFER_COMPLETE);
  glDisable(GL_SCISSOR_TEST);
  // Cross a slice boundary with different data on either side. An aborted
  // transfer must never publish a prefix or keep it for the next image.
  glClearColor(0, 1, 0, 1);
  glClear(GL_COLOR_BUFFER_BIT);
  glEnable(GL_SCISSOR_TEST);
  glScissor(0, 1024, 2048, 64);
  glClearColor(0, 0, 1, 1);
  glClear(GL_COLOR_BUFFER_BIT);
  glDisable(GL_SCISSOR_TEST);
  ReadbackBuffer original, sliced;
  assert(ReadFramebufferRegion(0, 0, 2048, 1088, 10, true, original));
  CReadbackTransfer transfer;
  sliced.transfer = &transfer;
  for (int attempt = 0; attempt < 2; ++attempt)
  {
    assert(ReadFramebufferRegion(0, 0, 2048, 1088, 10, true, sliced));
    glFinish();
    assert(transfer.Poll(sliced.pixels) == CReadbackTransfer::Status::PENDING);
    assert(!sliced.pixels);
    if (attempt)
    {
      assert(transfer.Poll(sliced.pixels) == CReadbackTransfer::Status::COMPLETE);
      assert(!std::memcmp(sliced.pixels.get(), original.pixels.get(), 1088 * -original.stride));
    }
    transfer.Reset();
  }
  glTexImage2D(GL_TEXTURE_2D, 0, GL_RGB10_A2, 1280, 720, 0, GL_RGBA,
               GL_UNSIGNED_INT_2_10_10_10_REV, nullptr);
  glClearColor(0.5f, 0.6f, 0.75f, 1.0f);
  glClear(GL_COLOR_BUFFER_BIT);
  checkTransfer(10);
  assert(ReadScaledFramebufferRegion(0, 0, 1280, 720, 640, 360, 10, false, result));
  assert(result.width == 640 && result.height == 360);
  assert(result.colorEncodingVerified);
  assert(result.format == AV_PIX_FMT_X2BGR10LE);
  uint32_t packed{};
  std::memcpy(&packed, result.pixels.get(), sizeof(packed));
  assert((packed & 1023) >= 511 && (packed & 1023) <= 512);
  assert(((packed >> 10) & 1023) >= 613 && ((packed >> 10) & 1023) <= 615);
  assert(((packed >> 20) & 1023) >= 766 && ((packed >> 20) & 1023) <= 768);
  ReadbackBuffer preview;
  preview.transfer = &transfer;
  assert(ReadScaledFramebufferRegion(0, 0, 1280, 720, 640, 360, 10, false, preview));
  assert(!preview.pixels && preview.format == result.format && preview.stride == result.stride);
  glFinish();
  assert(transfer.Poll(preview.pixels) == CReadbackTransfer::Status::COMPLETE);
  assert(!std::memcmp(preview.pixels.get(), result.pixels.get(), 360 * result.stride));
  transfer.Reset();
  assert(!ReadScaledFramebufferRegion(0, 0, 1280, 720, 640, 360, 8, true, preview, true));
  glGetIntegerv(GL_READ_FRAMEBUFFER_BINDING, &read);
  glGetIntegerv(GL_DRAW_FRAMEBUFFER_BINDING, &draw);
  assert(read == int(framebuffer) && draw == int(framebuffer));

  // The fitted LLDV picture is already display-linear. Sample it on GPU
  // before the equal-size gamut/PQ resolve, keeping both allocations bounded.
  Texture fitted;
  fitted.framebuffer = framebuffer;
  bridge.m_playerLedPicture = &fitted;
  bridge.m_playerLed = true;
  glEnable(GL_SCISSOR_TEST);
  assert(bridge.ReadScaledScreenshot(result, 640, 360));
  assert(allocations == 2 && resolves == 1 && result.width == 640 && result.height == 360);
  assert(result.format == AV_PIX_FMT_X2BGR10LE && result.stride == 640 * 4);
  assert(!std::memcmp(result.pixels.get(), &packed, sizeof(packed)));
  assert(!std::memcmp(result.pixels.get() + 4 * (640 * 360 - 1), &packed, sizeof(packed)));
  assert(glIsEnabled(GL_SCISSOR_TEST));
  glGetIntegerv(GL_READ_FRAMEBUFFER_BINDING, &read);
  glGetIntegerv(GL_DRAW_FRAMEBUFFER_BINDING, &draw);
  assert(read == int(framebuffer) && draw == int(framebuffer));

  CaptureResult pq, sdr;
  pq.pixels = std::make_shared<CHeapCapturePixels>(std::move(result.pixels));
  pq.width = result.width;
  pq.height = result.height;
  pq.stride = result.stride;
  pq.format = result.format;
  pq.color = {AVCOL_PRI_BT2020, AVCOL_TRC_SMPTE2084, AVCOL_RANGE_JPEG};
  pq.colorEncodingVerified = false;
  assert(!CaptureToDisplaySDR(pq, sdr));
  pq.colorEncodingVerified = true;
  assert(CaptureToDisplaySDR(pq, sdr));
  assert(sdr.width == 640 && sdr.height == 360 && sdr.stride > 0);
  assert(sdr.color.primaries == AVCOL_PRI_BT709);
  assert(sdr.color.transfer == AVCOL_TRC_IEC61966_2_1);
  assert(sdr.color.range == AVCOL_RANGE_JPEG);
  assert(sdr.format == AV_PIX_FMT_RGBA64LE);
  CScopedCapturePixels locked(*sdr.pixels);
  const auto* rgb = reinterpret_cast<const uint16_t*>(locked.data());
  assert(rgb[0] != (packed & 1023) * 64); // transformed, not relabelled
  assert(rgb[1] > rgb[0] && rgb[2] > rgb[1]);

  // The Studio worker reuses just the conversion graph; native FFmpeg must
  // still honor the current picture's color metadata and dimensions.
  SwsContext* cached = nullptr;
  auto compareCached = [&] {
    CaptureResult fresh, reused;
    assert(CaptureToDisplaySDR(pq, fresh));
    assert(CaptureToDisplaySDR(pq, reused, &cached));
    assert(cached && fresh.width == reused.width && fresh.height == reused.height &&
           fresh.stride == reused.stride && fresh.format == reused.format);
    CScopedCapturePixels a(*fresh.pixels), b(*reused.pixels);
    assert(!std::memcmp(a.data(), b.data(), size_t(fresh.stride) * fresh.height));
  };
  compareCached();
  auto* originalContext = cached;
  compareCached();
  assert(cached == originalContext);
  pq.hasDisplayMetadata = true;
  pq.displayMetadata.has_luminance = 1;
  pq.displayMetadata.min_luminance = {0, 1};
  pq.displayMetadata.max_luminance = {4000, 1};
  compareCached();
  pq.color.transfer = AVCOL_TRC_ARIB_STD_B67;
  compareCached();
  pq.hasDisplayMetadata = false;
  pq.color.transfer = AVCOL_TRC_SMPTE2084;
  compareCached();
  pq.colorEncodingVerified = false;
  CaptureResult rejected;
  assert(!CaptureToDisplaySDR(pq, rejected, &cached));
  pq.colorEncodingVerified = true;
  compareCached();
  sws_free_context(&cached);
  eglTerminate(display);
}
