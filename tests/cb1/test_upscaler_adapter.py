# SPDX-License-Identifier: MIT
"""""Numerical range and colour round trip using the production spatial adapter."""""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
from test_native_video_source import TREE


class UpscalerAdapter(unittest.TestCase):
    def test_artcnn_executes_on_gles_compute(self):
        prefix = os.environ.get("FFMPEG_TEST_PREFIX")
        if not prefix:
            self.skipTest("Pinned libplacebo test prefix is required")
        root = Path(prefix)
        fixture = Path(__file__).with_name("artcnn_shader.cpp")
        repository = fixture.resolve().parents[2]
        shader = repository / "projects/Generic/filesystem/usr/share/kodi/system/shaders/cb1/ArtCNN_C4F16.glsl"
        headers = TREE / "xbmc/cores/VideoPlayer/VideoRenderers"
        with tempfile.TemporaryDirectory() as work:
            binary = Path(work) / "artcnn"
            subprocess.run(["c++", "-std=c++20", "-Wall", "-Wextra", "-Werror",
                            "-I" + str(headers), "-I" + str(root / "include"),
                            str(fixture), "-L" + str(root / "lib"), "-lplacebo",
                            "-lEGL", "-lGLESv2", "-o", str(binary)], check=True)
            env = dict(os.environ, LD_LIBRARY_PATH=str(root / "lib"), EGL_PLATFORM="surfaceless",
                       LIBGL_ALWAYS_SOFTWARE="1", GALLIUM_DRIVER="llvmpipe")
            subprocess.run([str(binary), str(shader)], env=env, check=True, timeout=60)

    def test_float_adapter_retains_signal(self):
        prefix = os.environ.get("FFMPEG_TEST_PREFIX")
        if not prefix:
            self.skipTest("Pinned libplacebo test prefix is required")
        root = Path(prefix)
        adapter = (TREE / "xbmc/cores/VideoPlayer/VideoRenderers/ShaderUpscalerPresets.h").read_text()
        adapter = adapter[adapter.index("inline bool AdaptExternalInput"):
                          adapter.index("inline void ObserveExternalPasses")]
        adapter = adapter.replace("storage.sampleable = storage.renderable = true;",
                                  "storage.sampleable = storage.renderable = storage.host_readable = true;")
        program = r"""

#include <span>
#include <array>
#include <cassert>
#include <cmath>
#include <cstdio>
extern "C" {
#include <libplacebo/renderer.h>
#include <libplacebo/opengl.h>
#include <EGL/egl.h>
#include <GLES3/gl3.h>
}
ADAPTER
int main(){
 EGLDisplay display=eglGetDisplay(EGL_DEFAULT_DISPLAY);
 assert(eglInitialize(display,nullptr,nullptr) && eglBindAPI(EGL_OPENGL_ES_API));
 EGLConfig config;EGLint count;
 const EGLint attr[]={EGL_SURFACE_TYPE,EGL_PBUFFER_BIT,EGL_RENDERABLE_TYPE,EGL_OPENGL_ES3_BIT,EGL_NONE};
 assert(eglChooseConfig(display,attr,&config,1,&count)&&count);
 const EGLint size[]={EGL_WIDTH,4,EGL_HEIGHT,4,EGL_NONE};
 auto surf=eglCreatePbufferSurface(display,config,size);
 const EGLint ver[]={EGL_CONTEXT_CLIENT_VERSION,3,EGL_NONE};
 auto context=eglCreateContext(display,config,EGL_NO_CONTEXT,ver);
 assert(eglMakeCurrent(display,surf,surf,context));
 pl_opengl_params glparams{};glparams.egl_display=display;glparams.egl_context=context;glparams.get_proc_addr=reinterpret_cast<pl_voidfunc_t(*)(const char*)>(eglGetProcAddress);glparams.allow_software=true;
 auto gl=pl_opengl_create(nullptr,&glparams);assert(gl);
 pl_gpu gpu=gl->gpu;
 auto format=pl_find_fmt(gpu,PL_FMT_FLOAT,4,32,32,static_cast<pl_fmt_caps>(PL_FMT_CAP_RENDERABLE|PL_FMT_CAP_SAMPLEABLE));
 assert(format);
 pl_tex_params p{};p.w=p.h=4;p.format=format;p.sampleable=p.renderable=p.host_writable=p.host_readable=true;
 auto tex=pl_tex_create(gpu,&p);assert(tex);
 auto renderer=pl_renderer_create(nullptr,gpu);assert(renderer);
 pl_frame src{};src.num_planes=1;src.planes[0].texture=tex;src.planes[0].components=4;
 for(int i=0;i<4;i++)src.planes[0].component_mapping[i]=i;
 src.repr=pl_color_repr_rgb;src.crop={0,0,4,4};
 std::array<pl_tex,2> adaptedTex{};float data[64]{},result[64]{};
 for(int signal=0;signal<2;signal++){
  src.color=signal?pl_color_space_hdr10:pl_color_space_bt709;
  for(float value:{0.0f,0.2f,0.5f,0.9f,1.0f}){
   for(int i=0;i<16;i++){data[i*4]=data[i*4+1]=data[i*4+2]=value;data[i*4+3]=1;}
   pl_tex_transfer_params transfer{};transfer.tex=tex;transfer.ptr=data;assert(pl_tex_upload(gpu,&transfer));
   pl_frame adapted{};assert(AdaptExternalInput(gpu,renderer,adaptedTex,src,signal,adapted));
   transfer.tex=adaptedTex[0];transfer.ptr=result;assert(pl_tex_download(gpu,&transfer));
   float nominal=(signal?4096.f/65535:16.f/255)+(signal?56064.f/65535:219.f/255)*value;
   assert(std::abs(result[0]-nominal)<0.001f);
  }
 }

 auto dest=pl_tex_create(gpu,&p);assert(dest);
 auto out=src;out.planes[0].texture=dest;
 for(int domain=0;domain<4;domain++){
  src.repr=pl_color_repr_rgb;
  src.color=domain?pl_color_space_hdr10:pl_color_space_bt709;
  if(domain==2)src.color.transfer=PL_COLOR_TRC_HLG;
  if(domain==3){src.repr.sys=PL_COLOR_SYSTEM_BT_2020_NC;src.repr.levels=PL_COLOR_LEVELS_FULL;src.repr.bits.sample_depth=src.repr.bits.color_depth=16;}
  out.repr=src.repr;out.color=src.color;
  for(float v:{0.12f,0.3f,0.5f,0.8f}){
   for(int i=0;i<16;i++){data[i*4]=v;data[i*4+1]=domain==3?.48f:v*.9f;data[i*4+2]=domain==3?.52f:v*.8f;data[i*4+3]=1;}
   pl_tex_transfer_params transfer{};transfer.tex=tex;transfer.ptr=data;assert(pl_tex_upload(gpu,&transfer));
   pl_frame adapted{};assert(AdaptExternalInput(gpu,renderer,adaptedTex,src,domain!=0,adapted));
   auto params=pl_render_default_params;params.min_fbo_precision=32;params.dither_params=nullptr;params.peak_detect_params=nullptr;params.sigmoid_params=nullptr;params.disable_linear_scaling=true;
   assert(pl_render_image(renderer,&adapted,&out,&params));
   transfer.tex=dest;transfer.ptr=result;assert(pl_tex_download(gpu,&transfer));
   float maxerr=0;for(int i=0;i<3;i++)maxerr=std::max(maxerr,std::abs(data[i]-result[i]));
   assert(maxerr<0.003f);
  }
 }
 pl_tex_destroy(gpu,&dest);
 for(auto& x:adaptedTex)pl_tex_destroy(gpu,&x);pl_tex_destroy(gpu,&tex);pl_renderer_destroy(&renderer);pl_opengl_destroy(&gl);
}
""".replace("ADAPTER", adapter)
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "adapter.cpp"
            binary = Path(temporary) / "adapter"
            source.write_text(program)
            subprocess.run(["c++", "-std=c++20", "-I" + str(root / "include"),
                            str(source), "-L" + str(root / "lib"), "-lplacebo",
                            "-lEGL", "-lGLESv2", "-o", str(binary)], check=True)
            env = dict(os.environ, LD_LIBRARY_PATH=str(root / "lib"),
                       EGL_PLATFORM="surfaceless", LIBGL_ALWAYS_SOFTWARE="1", GALLIUM_DRIVER="llvmpipe")
            subprocess.run([str(binary)], env=env, check=True)
