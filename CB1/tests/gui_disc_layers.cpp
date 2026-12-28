/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Appended to the real GLES final-composition fixture by test_disc_gui.py. */
#include <algorithm>
#include <bit>
#include <mutex>
#include <vector>
#include "cores/VideoPlayer/DVDCodecs/Overlay/DVDOverlayImage.h"

constexpr int PIXEL_ASHIFT=24, PIXEL_RSHIFT=16, PIXEL_GSHIFT=8, PIXEL_BSHIFT=0;
constexpr bool USE_PREMULTIPLIED_ALPHA=true;
constexpr unsigned PQ_PALETTE_HIGH_PRECISION=4;
bool UploadPQPalette(const CDVDOverlayImage& image, const std::vector<uint32_t>& palette) PQ_UPLOAD
static uint32_t build_rgba(int a,int r,int g,int b,bool mergealpha) PACK_COLOR
void convert_rgba(const CDVDOverlayImage& o,bool mergealpha,std::vector<uint32_t>& rgba,
                  const std::vector<uint32_t>* paletteOverride) CONVERT_PALETTE
void LoadTexture(GLenum target,int w,int h,int,float*,float*,bool,const void* pixels)
{
  glTexImage2D(target,0,GL_RGBA8,w,h,0,GL_RGBA,GL_UNSIGNED_BYTE,pixels);
}

GLuint uploadBitmap(const CDVDOverlayImage& o,unsigned m_paletteOutputState)
{
  GLuint id=texture(o.width,o.height,nullptr,GL_RGBA8);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR);
  const std::vector<uint32_t>* paletteOverride=nullptr;
  const bool m_isHDROverlay=true;
  bool m_pma=false;
  float m_u=1,m_v=1;
  PALETTE_UPLOAD
  assert(m_pma && m_u==1 && m_v==1);
  return id;
}

constexpr int LOGERROR=1;
namespace DVBRIDGE {void DiagnosticLog(int,const char*){}}
struct Window : CWinSystemGbmGLESContext
{
  int m_dvPQPreviousFbo{},m_dvPQSubtitleWidth{},m_dvPQSubtitleHeight{};
  unsigned m_dvSubtitleDraws{};
  uint64_t m_dvSubtitleContent{};
  CRect m_dvSubtitleBounds;
  bool m_dvPQSubtitleCleared{},m_dvPQSubtitleRendering{},m_guiCompositing=true;
  bool GetEnabledFrontToBackRendering() const{return false;}
  bool HasDVBridgeScreenshot() const{return true;}
  bool IsHdrComposite() const{return true;}
  bool BeginDVPQSubtitle(bool behindMenu=false) BEGIN_SUBTITLE
  void EndDVPQSubtitle() END_SUBTITLE
  void RecordDVSubtitle(const CRect& rect,unsigned texture) RECORD_SUBTITLE
  Window(bool dv,unsigned bits)
  {
    m_dvPQSubtitleFbo={};
    m_guiFbo.fbo=framebuffer(guiTexture);
    expert=m_hdrConversion=!dv;
    m_dvState.captured=m_dvBridge->playerLed=dv;
    m_dvBridge->m_direct=!dv;
    m_dvBridge->m_outputBits=bits;
    if(dv)m_dvSelection.route=DVBRIDGE::OutputRoute::PlayerLed;
  }
  std::array<float,width*height*4> result()
  {
    const auto target=expert?finalFramebuffer:pqFramebuffer;
    glBindFramebuffer(GL_FRAMEBUFFER,target);
    glClearColor(0,0,0,1);
    glClear(GL_COLOR_BUFFER_BIT);
    CompositeGui();
    std::array<float,width*height*4> pixels{};
    glReadPixels(0,0,width,height,GL_RGBA,GL_FLOAT,pixels.data());
    assert(glGetError()==GL_NO_ERROR);
    return pixels;
  }
};
namespace KODI::WINDOWING::GBM {using CWinSystemGbmDVContext=Window;}
struct CServiceBroker {
  static inline Window* window;
  static Window* GetWinSystem(){return window;}
};
bool ShouldConvertPQPaletteToSRGB(bool){return false;}
namespace KODI::VIDEO::SUBTITLES {
  bool ShouldRenderStereoOverlay(DVDOverlayStereoView,RenderStereoView,int){return true;}
}

void patch(int x,int w,float rgb,float a)
{
  glEnable(GL_SCISSOR_TEST);glScissor(x,0,w,height);
  glClearColor(rgb,rgb,rgb,a);glClear(GL_COLOR_BUFFER_BIT);glDisable(GL_SCISSOR_TEST);
}

void checkSubtitleClip(bool dv,unsigned bits)
{
  Window w(dv,bits);
  w.m_guiFbo.BeginRender();patch(0,width,0,0);patch(7,1,1,1);
  assert(w.BeginDVPQSubtitle());
  w.RecordDVSubtitle(CRect(0,0,width,height),2);
  w.EndDVPQSubtitle();
  assert(w.BeginDVPQSubtitle(true));
  if(!w.m_dvMenuSubtitleRendering)return;
  const auto point=[](int x,int y) {
    glEnable(GL_SCISSOR_TEST);glScissor(x,height-1-y,1,1);
    glClearColor(1,1,1,1);glClear(GL_COLOR_BUFFER_BIT);glDisable(GL_SCISSOR_TEST);
  };
  point(0,1);w.RecordDVSubtitle(CRect(-.25f,1.1f,.8f,1.9f),3);
  point(4,3);w.RecordDVSubtitle(CRect(4.2f,3.1f,4.9f,3.8f),4);
  w.EndDVPQSubtitle();
  w.elements=4;
  const auto pixel=[dv](int x,int y){return 4*((dv?y:height-1-y)*width+x);};
  const auto bounds=w.m_dvMenuSubtitleBounds;
  w.m_dvMenuSubtitleBounds={};
  const auto full=w.result();
  assert(full[pixel(0,1)]>0 && full[pixel(4,3)]>0 && full[pixel(7,8)]>0);
  w.m_guiWillRender=false;
  const auto cached=[&]{w.m_dvNativeGui=false;return w.result();};
  w.m_dvMenuSubtitleBounds=bounds;
  glScissor(1,2,3,4);
  assert(cached()==full && !glIsEnabled(GL_SCISSOR_TEST));
  std::array<GLint,4> old{};
  glGetIntegerv(GL_SCISSOR_BOX,old.data());
  assert((old==std::array<GLint,4>{1,2,3,4}));

  glClearColor(0,0,0,1);glClear(GL_COLOR_BUFFER_BIT);
  glEnable(GL_SCISSOR_TEST);glScissor(2,0,width-2,height);
  const auto clipped=cached();
  glGetIntegerv(GL_SCISSOR_BOX,old.data());
  assert((old==std::array<GLint,4>{2,0,width-2,height}) && glIsEnabled(GL_SCISSOR_TEST));
  assert(clipped[pixel(0,1)]==0 && clipped[pixel(4,3)]>0 && clipped[pixel(7,8)]>0);
  glDisable(GL_SCISSOR_TEST);

  // An unreported marker distinguishes an actual restricted draw from the
  // full fallback needed without bounds, with scaling or in either stereo mode.
  w.m_dvMenuSubtitleFbo.BeginRender();point(6,9);
  assert(cached()==full);
  w.m_dvMenuSubtitleBounds={};
  const auto unbounded=cached();
  assert(unbounded[pixel(6,9)]>0);
  w.m_dvMenuSubtitleBounds=bounds;
  w.m_guiFboWidth=width/2;
  assert(cached()==unbounded);
  w.m_guiFboWidth=width;
  for(auto mode:{RenderStereoMode::SPLIT_HORIZONTAL,RenderStereoMode::SPLIT_VERTICAL})
  {
    w.context.mode=mode;
    assert(cached()==unbounded);
  }
}

struct CDVDOverlayContainer : std::recursive_mutex {
  VecOverlays m_overlays;
  double m_subtitleFileTimeOffset{};
  double GetSubtitleFileTimeOffset() const{return m_subtitleFileTimeOffset;}
  VecOverlays* GetOverlays(){return &m_overlays;}
  VecOverlays::iterator Remove(VecOverlays::iterator it){return m_overlays.erase(it);}
  void CleanUp(double pts) CLEAN_OVERLAYS
  void ProcessAndAddOverlayIfValid(const std::shared_ptr<CDVDOverlay>& pOverlay) ADD_OVERLAY
};
struct CRenderer {
  std::mutex m_section;
  struct SElement {std::shared_ptr<CDVDOverlay> overlay_dvd;double pts{};};
  struct COverlay {bool m_isHDROverlay;DVDOverlaySource m_source;};
  std::vector<SElement> m_buffers[1];
  std::vector<std::weak_ptr<CDVDOverlay>> m_lastOverlaySelection;
  bool m_subtitlesEnabled=true;
  double m_subtitleDelay{},DVD_NOPTS_VALUE=-1;
  void MarkDirty(){}
  void UpdateOverlays(CDVDOverlayContainer& container,double pts,int index) SELECT_OVERLAYS
  int m_stereomode=0,m_lastDrawnPlaneOffset=0,m_subtitlePlaneOffset=0;
  void PrepareBitmapBounds(int){}
  void ReleaseUnused(){}
  std::shared_ptr<COverlay> Convert(SElement& entry)
  {
    const auto& d=*entry.overlay_dvd;
    return std::make_shared<COverlay>(d.IsOverlayType(DVDOVERLAY_TYPE_IMAGE) &&
             static_cast<const CDVDOverlayImage&>(d).m_isHDROverlay,d.GetSource());
  }
  void Render(COverlay* o)
  {
    if(o->m_isHDROverlay)
    {
      patch(0,1,0,1);patch(2,1,0,1);patch(3,1,0,.5f);
      CServiceBroker::window->RecordDVSubtitle(CRect(0,0,width,height),2);
    }
    else
    {
      patch(0,4,1,1);
      CServiceBroker::window->RecordDVSubtitle(CRect(0,0,4,height),1);
    }
  }
  void Render(int idx,float depth) OVERLAY_RENDER
};

SAMPLE_SETUP
  std::ifstream bitmapFile(std::string(argv[1]).substr(0,std::string(argv[1]).rfind('/')+1)+
                           "gles_shader_texture_noblend.frag");
  std::stringstream bitmapShader;
  bitmapShader<<bitmapFile.rdbuf();
  const auto bitmapProgram=program(bitmapShader.str(),false,
      "#version 100\nattribute vec2 pos;varying vec4 m_cord0;void main(){"
      "gl_Position=vec4(pos,0.,1.);m_cord0=vec4(.5*pos+.5,0.,1.);}");
  guiTexture=texture(width,height,nullptr,GL_RGBA8);
  finalFramebuffer=framebuffer(texture(width,height,nullptr));
  pqFramebuffer=framebuffer(texture(width,height,nullptr));
  glViewport(0,0,width,height);
  int failures=0;
  for(unsigned bits:{10u,12u})for(bool dv:{true,false})
  {
    CDVDOverlayImage bitmap;
    bitmap.width=width;bitmap.height=height;bitmap.linesize=width+2;
    bitmap.pixels.resize(bitmap.linesize*height);
    const int coverage[width]={0,5,16,63,128,129,200,255};
    for(int x=0;x<width;++x)
    {
      bitmap.palette.push_back(build_rgba(coverage[x],148,148,148,false));
      for(int y=0;y<height;++y)bitmap.pixels[x+y*bitmap.linesize]=x;
    }
    Window window(dv,bits);
    assert(window.BeginDVPQSubtitle());
    glActiveTexture(GL_TEXTURE0);
    assert(!UploadPQPalette(bitmap,{0,0xffffffff}) && "binary masks should stay on the byte path");
    const GLuint bitmapTexture=uploadBitmap(bitmap,PQ_PALETTE_HIGH_PRECISION);
    glUseProgram(bitmapProgram);
    glUniform1i(glGetUniformLocation(bitmapProgram,"m_samp0"),0);
    const GLint pos=glGetAttribLocation(bitmapProgram,"pos");
    const GLfloat coords[]={-1,-1,1,-1,-1,1,1,1};
    glVertexAttribPointer(pos,2,GL_FLOAT,GL_FALSE,0,coords);glEnableVertexAttribArray(pos);
    glEnable(GL_BLEND);glBlendFunc(GL_ONE,GL_ONE_MINUS_SRC_ALPHA);
    glDrawArrays(GL_TRIANGLE_STRIP,0,4);
    glDisableVertexAttribArray(pos);glDisable(GL_BLEND);glUseProgram(0);
    glDeleteTextures(1,&bitmapTexture);
    window.EndDVPQSubtitle();
    window.m_dvPQSubtitleDraws=2;
    auto pixels=window.result();
    std::cout<<"palette dv="<<dv<<" bits="<<bits<<" a5="<<pixels[4]<<" a128="<<pixels[16]<<" a129="<<pixels[20]<<'\n';
    const double p=std::pow(148./255.,32./2523.);
    const double value=dv?10.*std::pow((p-3424./4096.)/(2413./128.-2392./128.*p),16384./2610.):148./255.;
    for(int x=0;x<width;x++)
    {
      const double expected=value*coverage[x]/255.;
      if(std::abs(pixels[x*4]-expected)>(dv?.005*expected:.00026) ||
         (x && pixels[x*4]<=pixels[(x-1)*4]))
      {
        std::cerr<<"palette dv="<<dv<<" bits="<<bits<<" alpha="<<coverage[x]<<" got="<<pixels[x*4]
                 <<" expected="<<expected<<'\n';
        ++failures;
      }
    }

    Window mixed(dv,bits);
    CServiceBroker::window=&mixed;
    CRenderer overlays;
    auto cue=std::make_shared<CDVDOverlay>(DVDOVERLAY_TYPE_TEXT);
    auto menu=std::make_shared<CDVDOverlayImage>();
    menu->SetDiscMenu(true);menu->m_isHDROverlay=true;
    cue->iPTSStartTime=100;cue->iPTSStopTime=200;
    auto page=std::make_shared<CDVDOverlayGroup>();
    page->SetDiscMenu(true);page->bForced=true;page->iPTSStartTime=120;
    page->m_overlays.push_back(menu);
    CDVDOverlayContainer container;
    container.ProcessAndAddOverlayIfValid(page);
    container.ProcessAndAddOverlayIfValid(cue);
    overlays.UpdateOverlays(container,150,0);
    assert(overlays.m_buffers[0].size()==2 && overlays.m_buffers[0][0].overlay_dvd==cue &&
           overlays.m_buffers[0][1].overlay_dvd==menu);
    mixed.m_guiFbo.BeginRender();patch(0,width,0,0);
    assert(mixed.BeginDVPQSubtitle());mixed.EndDVPQSubtitle();
    overlays.Render(0,0);
    mixed.elements=3;
    patch(2,1,1,1); // Kodi controls remain foremost.
    pixels=mixed.result();
    std::cout<<"menu dv="<<dv<<" bits="<<bits<<" opaque="<<pixels[0]<<" transparent="<<pixels[4]
             <<" controls="<<pixels[8]<<" half="<<pixels[12]<<'\n';
    const double linear=std::pow(.01015,2610./16384.);
    const double white=dv?.1015:std::pow((3424./4096.+2413./128.*linear)/
                                        (1.+2392./128.*linear),2523./32.);
    for(int x=0;x<5;++x)
    {
      const double expected=x==0 || x==4?0:x==3?.5*white:white;
      if(std::abs(pixels[x*4]-expected)>.0004)
      {
        std::cerr<<"menu dv="<<dv<<" bits="<<bits<<" x="<<x<<" got="<<pixels[x*4]<<" expected="<<expected<<'\n';
        ++failures;
      }
    }
    mixed.m_dvNativeGui=false;mixed.m_guiWillRender=false;
    assert(mixed.result()==pixels);
    mixed.m_dvNativeGui=false;mixed.m_guiWillRender=true;
    ++mixed.m_dvGUIContentGeneration;
    mixed.m_dvPQSubtitleCleared=false;mixed.m_dvPQSubtitleDraws=0;
    mixed.m_guiFbo.BeginRender();patch(0,width,0,0);
    overlays.Render(0,0);
    mixed.elements=2;
    pixels=mixed.result();
    if(pixels[8]!=0 || std::abs(pixels[4]-white)>.0004)
    {
      std::cerr<<"menu without controls dv="<<dv<<" bits="<<bits<<" opaque="<<pixels[8]<<" cue="<<pixels[4]<<'\n';
      ++failures;
    }
    mixed.m_dvNativeGui=false;
    ++mixed.m_dvGUIContentGeneration;
    mixed.m_dvPQSubtitleCleared=false;mixed.m_dvPQSubtitleDraws=0;
    mixed.m_guiFbo.BeginRender();patch(0,width,0,0);
    overlays.UpdateOverlays(container,205,0);
    assert(overlays.m_buffers[0].size()==1 && overlays.m_buffers[0][0].overlay_dvd==menu);
    overlays.Render(0,0);
    mixed.elements=1;
    assert(mixed.result()[4]==0 && "expired cue survived the next GUI refresh");

    Window ordinary(dv,bits);
    CServiceBroker::window=&ordinary;
    ordinary.m_guiFbo.BeginRender();patch(0,width,0,0);
    overlays.m_buffers[0]={{cue}};
    overlays.Render(0,0);
    assert(!ordinary.m_dvMenuSubtitleFbo.IsValid() && "ordinary SDR allocated a third layer");
    patch(0,width,0,0);
    assert(ordinary.BeginDVPQSubtitle());ordinary.EndDVPQSubtitle();
    ordinary.m_dvMenuSubtitleFbo.failAllocation=true;
    overlays.m_buffers[0]={{cue},{menu}};
    overlays.Render(0,0); // Failed allocation must retain the SDR cue in the GUI.
    assert(!ordinary.m_dvMenuSubtitleFbo.IsValid());
    assert(std::abs(ordinary.result()[4]-white)<.0004);
    checkSubtitleClip(dv,bits);
  }
  return failures!=0;
}
