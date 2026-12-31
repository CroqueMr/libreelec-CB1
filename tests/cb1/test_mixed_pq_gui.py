"""Exercise mixed PQ subtitles, native Master admission and GUI ownership."""
from pathlib import Path
import os
import re
import subprocess
import tempfile
import unittest
from test_native_video_source import TREE, body


class MixedPQGUI(unittest.TestCase):
    def test_reference_colours_with_and_without_pgs(self):
        # Exercise the two shipped conversions at a pixel away from the subtitle.
        root = Path(__file__).resolve().parents[2]
        engine = Path(os.environ.get('CB1_TEST_ENGINE', root / 'CB1'))
        fixture = (root / 'CB1/tests/gui_final_hdr10.cpp').read_text()
        shader = (TREE / 'xbmc/rendering/gles/GuiCompositeShaderGLES.cpp').read_text()
        program = (fixture[:fixture.index('struct GUIFramebuffer')] +
                   shader[shader.index('namespace\n{'):shader.index('} // namespace') + 1] + '\n' +
                   '#include "cb1_composite_glsl.h"\n' +
                   fixture[fixture.index('int main('):fixture.index('  nativeProgram=compositeProgram')])
        program += r'''
  const std::string prefix = "#version 300 es\n";
  const std::string vertex = prefix +
      "out highp vec2 v_tex;void main(){v_tex=vec2((gl_VertexID<<1)&2,gl_VertexID&2);"
      "gl_Position=vec4(2.0*v_tex-1.0,0.,1.);}";
  GLuint mixed = program(prefix + content.str(), false, vertex);
  GLuint native = program(prefix +
      "precision highp float;in highp vec2 v_tex;out vec4 colour;"
      "uniform highp sampler2D u_samp,subtitle_degamma,subtitle_pq;"
      "const mat3 overlay_decode=mat3(1),overlay_linear=mat3(1);const vec3 overlay_offset=vec3(0);\n"
      "#define CB1_NATIVE_OVERLAY\n#define CB1_REFERENCE_TRANSPORT\n"
      CB1_COMPOSITE_HEADER_GLSL
      "void main(){vec4 g=texture(u_samp,v_tex);"
      "colour=vec4(cb1_gui_pq(g.a>0.?g.rgb/g.a:vec3(0))*g.a,g.a);}",false,vertex);

  // The same opaque Ink stops and partially covered seek-bar pixels.
  const unsigned stops[width]={0,0x030b17,0x020918,0x0a1730,0x0f243d,0x101010,0x808080,0xffffff};
  for(int i=0;i<width*height;++i){
    float a=i<width?1.f:(i==width?0.f:.5f);
    gui[i*4+3]=a;
    for(int c=0;c<3;c++)gui[i*4+c]=a*((stops[i%width]>>(16-8*c))&255)/255.f;
  }
  framebuffer(texture(width,height,nullptr,GL_RGBA16F));
  texture(width,height,gui.data(),GL_RGBA16F);
  for(unsigned unit:{1,2}){
    float lut[256];
    for(int i=0;i<256;i++)
      lut[i]=unit==1?SRGBToLinear(i/255.f):ForwardPQ(.0203f*i/255.f);
    glActiveTexture(GL_TEXTURE0+unit);
    texture(256,1,nullptr,GL_RGBA16F);
    glTexImage2D(GL_TEXTURE_2D,0,GL_R16F,256,1,0,GL_RED,GL_FLOAT,lut);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
  }
  std::array<float,width*height*4> result[2];
  for(int i:{0,1}){
    GLuint p=i?mixed:native;
    glUseProgram(p);
    glUniform1i(glGetUniformLocation(p,"u_samp"),0);
    glUniform1i(glGetUniformLocation(p,i?"u_lutDegamma":"subtitle_degamma"),1);
    glUniform1i(glGetUniformLocation(p,i?"u_lutTF":"subtitle_pq"),2);
    if(i){
      glUniform2f(glGetUniformLocation(p,"u_outputRange"),1,0);
      glUniform1i(glGetUniformLocation(p,"u_mergePQGui"),1);
      glEnable(GL_BLEND);
      glBlendFuncSeparate(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA,GL_ONE,GL_ONE_MINUS_SRC_ALPHA);
    }
    glClear(GL_COLOR_BUFFER_BIT);
    glDrawArrays(GL_TRIANGLES,0,3);
    glReadPixels(0,0,width,height,GL_RGBA,GL_FLOAT,result[i].data());
    assert(glGetError()==GL_NO_ERROR);
    assert(result[i][5]>.1f && result[i][7]==1.f && result[i][4*width+3]==0.f);
  }
  for(size_t j=0;j<gui.size();j++)
    assert(std::abs(result[0][j]-result[1][j])*1023.f<=1.f);

  // An opaque PQ glyph beneath the menu must survive clear pixels, blend once
  // under the seek gradient and disappear entirely behind opaque Player Info.
  glClearColor(.5f,.5f,.5f,1.f);
  glClear(GL_COLOR_BUFFER_BIT);
  glDrawArrays(GL_TRIANGLES,0,3);
  glReadPixels(0,0,width,height,GL_RGBA,GL_FLOAT,result[1].data());
  assert(glGetError()==GL_NO_ERROR);
  for(size_t j=0;j<gui.size();j+=4){
    for(size_t c=0;c<3;c++){
      float expected=result[0][j+c]+.5f*(1.f-gui[j+3]);
      assert(std::abs(result[1][j+c]-expected)*1023.f<=1.f);
    }
    assert(result[1][j+3]==1.f);
  }
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            src, exe = Path(tmp)/'colours.cpp', Path(tmp)/'colours'
            src.write_text(program)
            subprocess.run(['c++', '-std=c++20', '-I', engine/'src', '-I', TREE/'xbmc',
                            src, '-lEGL', '-lGLESv2', '-o', exe], check=True)
            subprocess.run([exe, TREE/'system/shaders/GLES/2.0/gles_gui_composite.frag'],
                           env=dict(os.environ, EGL_PLATFORM='surfaceless',
                                    LIBGL_ALWAYS_SOFTWARE='1'), check=True)

    def test_master_mixed_overlay_and_generation_ownership(self):
        tree = TREE
        window = (tree/'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text()
        bridge = (tree/'xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp').read_text()
        header = (tree/'xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.h').read_text()
        render = body(window, 'bool CWinSystemGbmGLESContext::RenderDVBridge(')
        start = '  const bool mergedPQGUI =' if '  const bool mergedPQGUI =' in render else '  const bool subtitlesOnly ='
        end = render.index(';', render.index('  const bool fullGUI ='))
        route = render[render.index(start):end + 1]
        merge = body(window, 'bool CWinSystemGbmGLESContext::ComposeDVPQGUI(') if 'bool CWinSystemGbmGLESContext::ComposeDVPQGUI(' in window else '{return false;}'
        begin = body(window, 'bool CWinSystemGbmGLESContext::BeginGuiComposite(')
        reset = begin[begin.index('  m_dvSubtitleBounds = {};'):begin.index('#endif', begin.index('  m_dvSubtitleBounds = {};'))]
        if 'm_dvPQGuiMergeAttempted = m_dvPQGuiComposed = false;' in begin:
            reset = 'm_dvPQGuiMergeAttempted = m_dvPQGuiComposed = false;\n'+reset
        prepare = body(bridge, 'bool CDVBridgeGLES::Prepare(')
        direct = re.search(r'if \(!m_hdr10 && allowPacked.*?\n\s*\{', prepare, re.S).group(0)
        prepared = re.search(r'  m_prepared = m_direct \|\| .*?;', prepare, re.S).group(0)
        composite = body(window, 'void CWinSystemGbmGLESContext::CompositeGui(')
        gui_empty = composite[composite.index('    const bool guiEmpty ='):composite.index('    m_guiFboClean = guiEmpty;')]
        draw_tail = composite[composite.index('  if (!m_guiFboClean'):]
        sdr_draw = draw_tail[:draw_tail.index('\n  {')]
        constants = sorted((set(re.findall(r'\bGL_[A-Z0-9_]+\b', merge)) | {'GL_VIEWPORT'}) - {'GL_NO_ERROR', 'GL_FALSE', 'GL_TRUE'})
        calls = set(re.findall(r'\b(gl[A-Z]\w+)\(', merge))
        special = {'glGetError','glIsEnabled','glGetIntegerv','glGetBooleanv','glGenBuffers','glGenVertexArrays','glDrawArrays'}
        boundary = '\n'.join('template<class... T> void '+name+'(T...) {}' for name in sorted(calls-special))
        program = r'''
#include <algorithm>
#include <cassert>
#include <cstdint>
#include <iterator>
#define HAVE_DVBRIDGE 1
using GLenum=unsigned;using GLuint=unsigned;using GLint=int;using GLfloat=float;using GLboolean=bool;
enum {GL_NO_ERROR=0,GL_FALSE=0,GL_TRUE=1,@@CONSTANTS@@};
unsigned draws=0;GLenum error=0;bool failDraw=false;
GLenum glGetError(){auto e=error;error=0;return e;}bool glIsEnabled(GLenum){return false;}
void glGetIntegerv(GLenum key,GLint* p){std::fill_n(p,key==GL_VIEWPORT?4:1,0);}
void glGetBooleanv(GLenum,GLboolean* p){std::fill_n(p,4,true);}
void glGenBuffers(int,GLuint* p){*p=1;}void glGenVertexArrays(int,GLuint* p){*p=2;}
void glDrawArrays(GLenum,int,int){++draws;if(failDraw)error=99;}
@@BOUNDARY@@
#include "dvbridge_policy.h"
struct CDVBridgeGLES {static bool CanComposeSDRGUI(bool enabled,bool hdr10,bool capture,int width,int height,unsigned pqDraws) @@COMPOSE@@};
struct CRect {};
struct FBO{bool IsValid(){return true;}bool BeginRender(){return true;}GLuint Texture(){return 1;}};
struct Shader{const float* projection=nullptr;void SetInputPQ(bool){}void SetProjection(const float*p){projection=p;}
 bool mergePQGui=false;void SetMergePQGui(bool b){mergePQGui=b;}
 int GetPosLoc(){return 0;}int GetTexLoc(){return 1;}bool Enable(){assert(mergePQGui);return true;}void Disable(){}};
struct Window {
 bool m_dvPQGuiMergeAttempted=false,m_dvPQGuiComposed=false,m_guiWillRender=true,m_hdrConversion=false,guiAvailable=true;
 bool m_dvPQSubtitleCleared=false,m_cb1FramePending=false,m_dvFrame=false,m_dvNativeGui=false;
 unsigned m_dvGUIContentGeneration=0,m_dvSubtitleDraws=0,m_dvPQSubtitleDraws=0,m_dvSubtitleContent=0,count=0;
 int m_guiFboWidth=8,m_guiFboHeight=6,m_nWidth=8,m_nHeight=6,m_dvPQSubtitleWidth=8,m_dvPQSubtitleHeight=6;
 FBO m_guiFbo,m_dvPQSubtitleFbo;Shader shader;Shader* m_compositeShader=&shader;CRect m_dvSubtitleBounds;
 struct{struct{int mode=DVBRIDGE_MODE_STANDARD;}policy;}m_dvSelection;
 struct{bool Captured(){return true;}}m_dvState;
 unsigned GetGUIElementCount(){return count;}
 void Redraw(){@@RESET@@}
 bool ComposeDVPQGUI() @@MERGE@@
 bool GUIIsClean(){bool hasPQSubtitles=m_dvPQSubtitleDraws!=0;@@GUI_EMPTY@@return guiEmpty;}
 bool SDRConsumed(){bool hasPQSubtitles=m_dvPQSubtitleDraws!=0;bool m_guiFboClean=GUIIsClean();@@SDR_DRAW@@
 {return false;}return true;}
 bool Ready(bool pgs,unsigned gui,int mode){
  count=1+gui;m_dvSubtitleDraws=1;m_dvPQSubtitleDraws=pgs?1:0;m_dvSelection.policy.mode=mode;
  bool capturing=false,masterCapture=false;struct{bool optimizedDV=true;}preferences;
  struct Meta{void*Data(){return (void*)1;}int Size(){return 1;}}metadata;
  @@ROUTE@@
  (void)enhancedSubtitles;(void)pqSubtitles;
  // Valid native wrapping is the external boundary; retain the shipped direct/RGB selection.
  bool m_hdr10plusGraded=false,m_hdr10plusCurveSource=false;bool allowPacked=fullGUI||subtitlesOnly,m_hdr10=false,m_directUsable=true,m_scanout=true,m_direct=false,m_prepared=false,hdr10plus=false;
  int m_effectiveMode=mode,m_renderer=0,hdrSession=0;int*m_hdr10Session=&hdrSession;
  struct{int frame=0;}bl;struct{double pts=0;}base;const double ptsSeconds=base.pts,elPts=ptsSeconds;
  struct{int x=0,y=0,width=8,height=6,target_width=8,target_height=6;}geometry;
  const void* curve=nullptr;
  auto dvbridge_render_hdr10plus_rgb_curve=[](auto...){assert(false);return false;};
  auto dvbridge_render_hdr10plus_probe=[](auto...){assert(false);return false;};
  auto dvbridge_render_hdr10_rgb_curve=[](auto...){return true;};auto dvbridge_render_rgb=[](auto...){return true;};
  @@DIRECT@@m_direct=true;}
  @@PREPARED@@
  return m_prepared;
 }
};
int main(){
 for(auto nativeMode:{DVBRIDGE_MODE_MASTER_REFERENCE,DVBRIDGE_MODE_REFERENCE_COMPACT}){
   draws=0;failDraw=false;
   Window w;w.Redraw();assert(w.Ready(false,0,nativeMode));assert(w.Ready(false,3,nativeMode));assert(w.Ready(true,0,nativeMode));assert(w.Ready(true,3,DVBRIDGE_MODE_STANDARD));
   w.Redraw();assert(w.Ready(true,3,nativeMode)&&"Master PGS+GUI must prepare");const auto once=draws;
   assert(!w.GUIIsClean()&&"merging must not mark the physically dirty SDR source clean");
   assert(once==1);assert(w.Ready(true,3,nativeMode)&&draws==once&&"same GUI generation must not blend twice");
   assert(!w.shader.mergePQGui);
   assert(w.shader.projection==nullptr&&"shared shader must not retain stack projection");
   w.Redraw();assert(w.Ready(true,3,nativeMode)&&draws==once+1&&"paused redraw must merge exactly once again");
   w.Redraw();assert(w.Ready(true,0,nativeMode)&&draws==once+1&&"menu close returns to PGS-only without stale GUI");
   w.Redraw();assert(w.Ready(true,3,DVBRIDGE_MODE_STANDARD)&&draws==once+1);assert(w.Ready(true,3,nativeMode)&&draws==once+2&&"actual selected mode must admit first Master frame");
   assert(w.Ready(true,3,DVBRIDGE_MODE_STANDARD)&&w.SDRConsumed()&&"same-generation Master-to-Standard must consume merged PQ once, not redraw SDR");
   w.Redraw();assert(w.Ready(true,3,DVBRIDGE_MODE_STANDARD)&&!w.SDRConsumed()&&"ordinary Standard generation retains its two-layer compositor");
   w.Redraw();failDraw=true;assert(!w.Ready(true,3,nativeMode)&&!w.m_dvPQGuiComposed);const auto failed=draws;
   assert(!w.shader.mergePQGui);
   failDraw=false;assert(!w.Ready(true,3,nativeMode)&&draws==failed&&"failed generation cannot accumulate");
   w.Redraw();assert(w.Ready(true,3,nativeMode)&&draws==failed+1);
 }
}
'''
        for key, value in {'CONSTANTS': ','.join(constants), 'BOUNDARY': boundary,
                           'COMPOSE': body(header, 'static constexpr bool CanComposeSDRGUI('),
                           'RESET': reset, 'MERGE': merge, 'ROUTE': route, 'DIRECT': direct,
                           'PREPARED': prepared, 'GUI_EMPTY': gui_empty, 'SDR_DRAW': sdr_draw}.items():
            program = program.replace('@@'+key+'@@', value)
        with tempfile.TemporaryDirectory() as temporary:
            source, binary = Path(temporary)/'check.cpp', Path(temporary)/'check'
            source.write_text(program)
            built = subprocess.run(['c++','-std=c++20','-I'+str(Path(os.environ.get('CB1_TEST_ENGINE', str(Path(__file__).resolve().parents[2] / 'CB1'))) / 'src'),str(source),'-o',str(binary)],capture_output=True,text=True)
            self.assertEqual(built.returncode,0,built.stderr)
            ran = subprocess.run([str(binary)],capture_output=True,text=True)
            self.assertEqual(ran.returncode,0,ran.stderr)


if __name__ == '__main__':
    unittest.main()
