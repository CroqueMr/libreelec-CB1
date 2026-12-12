// SPDX-License-Identifier: GPL-2.0-or-later
#include "ExternalUpscaler.h"

#include <cassert>
#include <cstdio>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>
extern "C"
{
#include <EGL/egl.h>
#include <libplacebo/opengl.h>
#include <libplacebo/renderer.h>
#include <libplacebo/shaders/custom.h>
}
using KODI::VIDEO::UPSCALER::ExternalPasses;

namespace
{
void ObservePasses(void* state, const pl_render_info* info)
{
  if (!info || !info->pass || !info->pass->shader)
    return;
  const auto* shader = info->pass->shader;
  for (int i = 0; i < shader->num_steps; ++i)
    if (shader->steps[i])
      static_cast<ExternalPasses*>(state)->Record(shader->steps[i]);
}

std::vector<unsigned char> Pixels(pl_gpu gpu, pl_tex texture)
{
  std::vector<unsigned char> result(texture->params.w * texture->params.h * 4);
  pl_tex_transfer_params transfer{};
  transfer.tex = texture;
  transfer.ptr = result.data();
  assert(pl_tex_download(gpu, &transfer));
  return result;
}
} // namespace

int main(int argc, char** argv)
{
  assert(argc == 2);
  EGLDisplay display = eglGetDisplay(EGL_DEFAULT_DISPLAY);
  assert(eglInitialize(display, nullptr, nullptr) && eglBindAPI(EGL_OPENGL_ES_API));
  EGLConfig config;
  EGLint count;
  const EGLint attr[] = {EGL_SURFACE_TYPE,EGL_PBUFFER_BIT,EGL_RENDERABLE_TYPE,EGL_OPENGL_ES3_BIT,EGL_NONE};
  assert(eglChooseConfig(display,attr,&config,1,&count) && count);
  const EGLint size[] = {EGL_WIDTH,4,EGL_HEIGHT,4,EGL_NONE};
  const auto surface = eglCreatePbufferSurface(display,config,size);
  const EGLint version[] = {EGL_CONTEXT_CLIENT_VERSION,3,EGL_NONE};
  const auto ctx = eglCreateContext(display,config,EGL_NO_CONTEXT,version);
  assert(eglMakeCurrent(display,surface,surface,ctx));
  pl_log_params logs{};
  logs.log_level = PL_LOG_WARN;
  logs.log_cb = [](void*,pl_log_level,const char* msg){ std::fprintf(stderr,"%s\n",msg); };
  auto log = pl_log_create(PL_API_VER,&logs);
  pl_opengl_params gp{};
  gp.egl_display = display;
  gp.egl_context = ctx;
  gp.get_proc_addr = reinterpret_cast<pl_voidfunc_t (*)(const char*)>(eglGetProcAddress);
  gp.allow_software = true;
  auto gl = pl_opengl_create_with_gles_compute(log, &gp);
  assert(gl && gl->gpu->glsl.compute);
  const auto gpu = gl->gpu;
  auto renderer = pl_renderer_create(log, gpu);
  assert(renderer);
  std::ifstream file(argv[1]);
  const std::string source(std::istreambuf_iterator<char>(file),{});
  auto hook = pl_mpv_user_shader_parse(gpu, source.data(), source.size());
  assert(hook && hook->stages == PL_HOOK_LUMA_INPUT);
  constexpr int width = 53;
  constexpr int height = 37;
  const auto fmt8=pl_find_fmt(gpu,PL_FMT_UNORM,1,8,8,PL_FMT_CAP_SAMPLEABLE);
  pl_tex_params ip{};
  ip.w = width;
  ip.h = height;
  ip.format = fmt8;
  ip.sampleable = true;
  std::vector<unsigned char> data(width * height);
  for (size_t i = 0; i < data.size(); ++i)
    data[i] = 24 + (i * 29) % 200;
  ip.initial_data = data.data();
  auto sourceTex = pl_tex_create(gpu, &ip);
  assert(sourceTex);
  pl_frame input{};
  input.num_planes = 1;
  input.planes[0].texture = sourceTex;
  input.planes[0].components = 1;
  input.repr.sys = PL_COLOR_SYSTEM_BT_709;
  input.repr.levels = PL_COLOR_LEVELS_FULL;
  input.color = pl_color_space_bt709;
  input.crop = {0, 0, width, height};
  pl_tex_params op{};
  op.w = width * 2;
  op.h = height * 2;
  op.host_readable = op.renderable = true;
  op.format=pl_find_fmt(gpu,PL_FMT_UNORM,4,8,8,PL_FMT_CAP_RENDERABLE);
  auto target = pl_tex_create(gpu, &op);
  assert(target);
  pl_frame output{};
  output.num_planes = 1;
  output.planes[0].texture = target;
  output.planes[0].components = 4;
  for (int i = 0; i < 4; ++i)
    output.planes[0].component_mapping[i] = i;
  output.repr = pl_color_repr_rgb;
  output.color = pl_color_space_bt709;
  output.crop = {0, 0, width * 2, height * 2};
  auto params = pl_render_default_params;
  params.hooks = &hook;
  params.num_hooks = 1;
  params.dither_params = nullptr;
  params.border = PL_CLEAR_SKIP;
  ExternalPasses passes;
  assert(passes.Load(source) && passes.Expected() == 8);
  params.info_priv = &passes;
  params.info_callback = ObservePasses;
  assert(pl_render_image(renderer, &input, &output, &params));
  const auto errors = pl_renderer_get_errors(renderer);
  assert(!errors.errors && !errors.num_disabled_hooks && passes.AllExecuted());
  const auto scaled = Pixels(gpu, target);

  params.hooks = nullptr;
  params.num_hooks = 0;
  assert(pl_render_image(renderer, &input, &output, &params));
  assert(Pixels(gpu, target) != scaled);

  params.hooks = &hook;
  params.num_hooks = 1;
  passes.Reset();
  output.crop = {0, 0, width, height};
  assert(pl_render_image(renderer, &input, &output, &params));
  assert(passes.Seen() == 0);
  pl_mpv_user_shader_destroy(&hook);
  pl_tex_destroy(gpu, &target);
  pl_tex_destroy(gpu, &sourceTex);
  pl_renderer_destroy(&renderer);
  pl_opengl_destroy(&gl);
  pl_log_destroy(&log);
  eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
  eglDestroyContext(display, ctx);
  eglDestroySurface(display, surface);
  eglTerminate(display);
}
