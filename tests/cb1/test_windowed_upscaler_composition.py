# SPDX-License-Identifier: MIT
"""Verify that the native shader upscaler retains GUI pixels outside its crop."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from test_native_video_source import TREE, body


class WindowedUpscalerComposition(unittest.TestCase):
    def test_native_shader_pass_preserves_framebuffer(self):
        prefix = os.environ.get("FFMPEG_TEST_PREFIX")
        if not prefix:
            self.skipTest("Matched libplacebo and EGL required")
        root = Path(prefix)
        program = r'''
#include <array>
#include <cassert>
#include <cstdio>
extern "C" {
#include <libplacebo/renderer.h>
#include <libplacebo/opengl.h>
#include <EGL/egl.h>
#include <GLES3/gl3.h>
}
int main() {
  const int w=16,h=12;
  EGLDisplay display=eglGetDisplay(EGL_DEFAULT_DISPLAY);
  assert(eglInitialize(display,nullptr,nullptr) && eglBindAPI(EGL_OPENGL_ES_API));
  EGLConfig config; EGLint count;
  const EGLint attr[]={EGL_SURFACE_TYPE,EGL_PBUFFER_BIT,EGL_RENDERABLE_TYPE,EGL_OPENGL_ES3_BIT,
    EGL_RED_SIZE,8,EGL_GREEN_SIZE,8,EGL_BLUE_SIZE,8,EGL_ALPHA_SIZE,8,EGL_NONE};
  assert(eglChooseConfig(display,attr,&config,1,&count)&&count);
  const EGLint size[]={EGL_WIDTH,w,EGL_HEIGHT,h,EGL_NONE};
  const EGLint ver[]={EGL_CONTEXT_CLIENT_VERSION,3,EGL_NONE};
  auto surface=eglCreatePbufferSurface(display,config,size);
  auto context=eglCreateContext(display,config,EGL_NO_CONTEXT,ver);
  assert(eglMakeCurrent(display,surface,surface,context));
  pl_opengl_params glparams{}; glparams.egl_display=display;glparams.egl_context=context;
  glparams.get_proc_addr=reinterpret_cast<pl_voidfunc_t(*)(const char*)>(eglGetProcAddress);
  glparams.allow_software=true;
  auto gl=pl_opengl_create(nullptr,&glparams);assert(gl);
  const pl_gpu gpu=gl->gpu;
  auto renderer=pl_renderer_create(nullptr,gpu);assert(renderer);
  auto fmt=pl_find_fmt(gpu,PL_FMT_UNORM,4,8,8,static_cast<pl_fmt_caps>(
      PL_FMT_CAP_SAMPLEABLE|PL_FMT_CAP_RENDERABLE));assert(fmt);
  pl_tex_params texparams{};texparams.w=4;texparams.h=4;texparams.format=fmt;
  texparams.sampleable=texparams.host_writable=true;
  auto source=pl_tex_create(gpu,&texparams);assert(source);
  std::array<unsigned char,64> sourcePixels{};
  pl_tex_transfer_params upload{};upload.tex=source;upload.ptr=sourcePixels.data();
  pl_frame image{};image.num_planes=1;image.planes[0].texture=source;image.planes[0].components=4;
  for(int i=0;i<4;i++)image.planes[0].component_mapping[i]=i;
  image.repr=pl_color_repr_rgb;image.color=pl_color_space_bt709;image.crop={0,0,4,4};
  GLuint fbo,texture;
  glGenFramebuffers(1,&fbo);glGenTextures(1,&texture);
  glBindTexture(GL_TEXTURE_2D,texture);
  glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA8,w,h,0,GL_RGBA,GL_UNSIGNED_BYTE,nullptr);
  glBindFramebuffer(GL_FRAMEBUFFER,fbo);glFramebufferTexture2D(GL_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_TEXTURE_2D,texture,0);
  assert(glCheckFramebufferStatus(GL_FRAMEBUFFER)==GL_FRAMEBUFFER_COMPLETE);
  pl_opengl_wrap_params wrap{};wrap.framebuffer=fbo;wrap.width=w;wrap.height=h;wrap.iformat=GL_RGBA8;
  auto target=pl_opengl_wrap(gpu,&wrap);assert(target);
  pl_frame output=image;output.planes[0].texture=target;output.planes[0].flipped=true;
  PRODUCTION_PARAMS
  for(bool limited:{false,true}){
    image.repr.levels=output.repr.levels=limited ? PL_COLOR_LEVELS_LIMITED : PL_COLOR_LEVELS_FULL;
    for(int i=0;i<16;i++){
      sourcePixels[i*4]=limited ? 250 : 255;
      sourcePixels[i*4+1]=sourcePixels[i*4+2]=limited ? 250 : 0;
      sourcePixels[i*4+3]=255;
    }
    assert(pl_tex_upload(gpu,&upload));
    for(int inset:{2,0,3,1,0,2}){
      glBindFramebuffer(GL_FRAMEBUFFER,fbo);glViewport(0,0,w,h);
      glDisable(GL_SCISSOR_TEST);glClearColor(0,0,1,1);glClear(GL_COLOR_BUFFER_BIT);
      output.crop={float(inset),float(inset),float(w-inset),float(h-inset)};
      assert(pl_render_image_rgb_headroom(renderer,&image,&output,&params));
      glBindFramebuffer(GL_FRAMEBUFFER,fbo);
      std::array<unsigned char,w*h*4> pixels{};
      glReadPixels(0,0,w,h,GL_RGBA,GL_UNSIGNED_BYTE,pixels.data());
      for(int y=0;y<h;y++)for(int x=0;x<w;x++){
        const auto* p=&pixels[(y*w+x)*4];
        const bool outside=x<inset||y<inset||x>=w-inset||y>=h-inset;
        if(outside) {
          if(p[0]!=0||p[1]!=0||p[2]!=255||p[3]!=255){
            std::fprintf(stderr,"GUI pixel changed outside crop %d at %d,%d: %u,%u,%u,%u\n",inset,x,y,p[0],p[1],p[2],p[3]);
            return 1;
          }
        } else if(limited) {
          for(int c=0;c<3;c++)
            assert(p[c]>=249 && p[c]<=251);
          assert(p[3]>248);
        } else assert(p[0]>248 && p[1]<7 && p[2]<7 && p[3]>248);
      }
    }
  }
  pl_tex_destroy(gpu,&target);pl_tex_destroy(gpu,&source);pl_renderer_destroy(&renderer);
  glDeleteFramebuffers(1,&fbo);glDeleteTextures(1,&texture);pl_opengl_destroy(&gl);
}
'''
        for name in ("LinuxRendererGL.cpp", "LinuxRendererGLES.cpp"):
            with self.subTest(renderer=name), tempfile.TemporaryDirectory() as temp:
                renderer = body((TREE/"xbmc/cores/VideoPlayer/VideoRenderers"/name).read_text(),
                                "::RenderShaderUpscaler(")
                # Exercise the actual configuration used for rendering the GUI video rectangle.
                params = re.findall(r"^\s*(?:auto params = pl_render_default_params;|params\.(?:border|upscaler|skip_caching_single_frame) = [^;]+;)", renderer, re.M)
                self.assertTrue(params)
                self.assertIn("pl_render_image_rgb_headroom(", renderer)
                source = Path(temp)/"test.cpp"
                binary = Path(temp)/"test"
                source.write_text(program.replace("PRODUCTION_PARAMS", "\n".join(params)))
                subprocess.run(["c++","-std=c++20","-I"+str(root/"include"),str(source),
                                "-L"+str(root/"lib"),"-lplacebo","-lEGL","-lGLESv2","-o",str(binary)],check=True)
                subprocess.run([str(binary)],env=dict(os.environ,LD_LIBRARY_PATH=str(root/"lib"),
                               EGL_PLATFORM="surfaceless",LIBGL_ALWAYS_SOFTWARE="1"),check=True)
