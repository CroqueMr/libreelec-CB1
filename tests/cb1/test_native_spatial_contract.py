"""CB1 consumes Kodi's filter choice without a second Auto policy."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
from test_native_video_source import TREE, body


class NativeSpatialContractTests(unittest.TestCase):
    def test_master_native_fit_retains_exact_storage(self):
        text = (TREE / "xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp").read_text()
        signatures = ("CDVBridgeGLES::FrameStatus CDVBridgeGLES::PrepareFrame(",
                      "CDVBridgeGLES::FrameStatus CDVBridgeGLES::PrepareHDR10AIFrame(")
        for signature in signatures:
            implementation = body(text, signature)
            start = implementation.index('m_context->SetSpatialMethod(')
            call = implementation[start:implementation.index(';',start)+1]
            player_led = 'PrepareFrame(' in signature
            self.run_program(r'''
#include <cassert>
#include <initializer_list>
#include <utility>
#include "dvbridge_policy.h"
struct Context {
 bool exact=false;
 void SetSpatialMethod(int preferred,int fallback,bool value,unsigned stream){
  assert(preferred==1 && fallback==2 && stream==42);exact=value;
 }
};
bool run(int mode){Context context;auto* m_context=&context;
 const std::pair<int,int> m_spatialMethod{1,2};
 struct {struct {unsigned stream;} binding;} base{{42}};
 struct{int mode;}policy{mode}; CALL return context.exact;}
int main(){for(int mode=0;mode<DVBRIDGE_MODE_COUNT;++mode)
 assert(run(mode)==(mode==DVBRIDGE_MODE_MASTER_REFERENCE || mode==DVBRIDGE_MODE_REFERENCE_COMPACT ||
                   (PLAYER_LED && (mode==DVBRIDGE_MODE_PLAYER_LED || mode==DVBRIDGE_MODE_HDR10_EXPERT))));}
'''.replace('CALL',call).replace('PLAYER_LED &&',('true' if player_led else 'false')+' &&'))

    def test_native_supported_hdr_types_include_advertised_hdr10plus(self):
        text = (TREE / "xbmc/windowing/gbm/WinSystemGbm.cpp").read_text()
        implementation = body(text, "CHDRCapabilities CWinSystemGbm::GetDisplayHDRCapabilities() const")
        self.run_program(r'''
#include <cassert>
#include <memory>
namespace UTILS {enum class Eotf{PQ,HLG};}
struct CHDRCapabilities {
 unsigned flags=0;
 void SetHDR10(){flags|=1;}void SetHLG(){flags|=2;}
 void SetDolbyVision(){flags|=4;}void SetHDR10Plus(){flags|=8;}
};
struct Display {
 int version=-1;bool pq=true,hlg=true,dv=true;
 bool SupportsEOTF(UTILS::Eotf e)const{return e==UTILS::Eotf::PQ?pq:hlg;}
 bool SupportsDolbyVision()const{return dv;}
 int HDR10PlusVersion()const{return version;}
};
struct CWinSystemGbm {
 std::shared_ptr<Display> m_info=std::make_shared<Display>();
 CHDRCapabilities GetDisplayHDRCapabilities()const IMPLEMENTATION
};
int main(){CWinSystemGbm w;assert(w.GetDisplayHDRCapabilities().flags==7);
 for(int version:{0,1}){w.m_info->version=version;assert(w.GetDisplayHDRCapabilities().flags==15);}
 w.m_info->pq=w.m_info->hlg=w.m_info->dv=false;
 assert(w.GetDisplayHDRCapabilities().flags==8);
 w.m_info.reset();assert(!w.GetDisplayHDRCapabilities().flags);
}
'''.replace("IMPLEMENTATION", implementation))

    def test_master_admission_keeps_native_odd_pixel_placement(self):
        text = (TREE / "xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp").read_text()
        function = body(text, "DVBRIDGE::OutputCapabilities CWinSystemGbmGLESContext::GetDVOutputCapabilities(\n"
                              "    const VideoPicture* picture, const DVBRIDGE::OutputPreferences& preferences")
        start = function.index("      if(cb1_master_reference_map(")
        predicate = function[start:function.index("      const auto masterChroma", start)]
        self.run_program(r'''
#include <cassert>
#include <cstddef>
#include <initializer_list>
#include "dvbridge_policy.h"
constexpr int CB1_MASTER_READY=0;
struct pl_cb1_dovi_reference{};
int mapping=0;bool transport=true;
int cb1_master_reference_map(pl_cb1_dovi_reference*,const void*,size_t,bool){return mapping;}
bool cb1_master_reference_transport(const void*,size_t){return transport;}
namespace DVBRIDGE {enum class OutputReason{None,SourceIneligible};}
bool admit(unsigned left,unsigned right,dvbridge_mode mode){
 struct {const void* Data(){return nullptr;}size_t Size(){return 0;}} metadata;
 struct {struct {bool usable=true;DVBRIDGE::OutputReason reason{};}processing[DVBRIDGE_MODE_COUNT];}caps;
 unsigned margins[4]={left,right,0,0};bool paired=false;pl_cb1_dovi_reference raw{};
 PREDICATE
 return caps.processing[mode].usable;
}
int main(){
 for(auto mode:{DVBRIDGE_MODE_MASTER_REFERENCE,DVBRIDGE_MODE_REFERENCE_COMPACT}){
  transport=true;assert(admit(0,0,mode) && admit(1,1,mode) && admit(17,24,mode));
  mapping=1;assert(!admit(1,1,mode));mapping=0;
  transport=false;assert(!admit(1,1,mode));
 }
 assert(admit(1,1,DVBRIDGE_MODE_PLAYER_LED)); // Player-led does not need TV-led transport.
}
'''.replace("PREDICATE", predicate))

    def test_native_zoom_and_fractional_placement_are_preserved(self):
        text = (TREE / "xbmc/cores/VideoPlayer/VideoRenderers/HwDecRender/RendererVAAPIGLES.cpp").read_text()
        base = (TREE / "xbmc/cores/VideoPlayer/VideoRenderers/LinuxRendererGLES.cpp").read_text()
        geometry = body(base, "dvbridge_geometry CLinuxRendererGLES::DVBridgeGeometry()")
        guard = body(text, "bool CRendererVAAPIGLES::DVBridgeOrientationSupported(")
        self.run_program(r'''
#include <algorithm>
#include <cassert>
#include <cmath>
struct CRect {float x1,y1,x2,y2;float Width()const{return x2-x1;}float Height()const{return y2-y1;}
 bool operator==(const CRect&) const = default;
 void SetRect(float a,float b,float c,float d){x1=a;y1=b;x2=c;y2=d;}
 void Intersect(const CRect& r){x1=std::max(x1,r.x1);y1=std::max(y1,r.y1);x2=std::min(x2,r.x2);y2=std::min(y2,r.y2);} };
struct Context {int GetWidth()const{return 1920;}int GetHeight()const{return 1080;}
 struct Resolution {float fPixelRatio=1;}; Resolution GetResInfo()const{return {};}};
struct Window {int w=3840,h=2160;Context c;int GetWidth()const{return w;}int GetHeight()const{return h;}const Context& GetGfxContext()const{return c;}} window;
namespace KODI::WINDOWING::GBM {
struct CWinSystemGbmGLESContext { static bool ToneCurvePreviewActive(){return false;} };
}
struct GUI {const GUI& GetWindowManager()const{return *this;}bool IsWindowActive(int)const{return false;}};
struct CServiceBroker {static Window* GetWinSystem(){return &window;}
 static GUI* GetGUI(){assert(false);return nullptr;}};
#include "dvbridge_core.h"
struct CDisplaySettings {
 static CDisplaySettings& GetInstance(){static CDisplaySettings display;return display;}
 float zoom=1.35f;
 float GetZoomAmount()const{return zoom;}
};
struct Test {int m_sourceWidth=1920,m_sourceHeight=800;struct {int m_Orientation=90;}m_videoSettings;
 float left=0;
 CRect dest{-336,0,2256,1080};
 void GetVideoRect(CRect& s,CRect& d,CRect& v){s={left,0,float(m_sourceWidth),float(m_sourceHeight)};d=dest;v={0,0,1920,1080};}
 dvbridge_geometry run() GEOMETRY
 bool rotation(unsigned int orientation)const GUARD
};
int main(){Test t;auto g=t.run();assert(g.x==0 && g.width==3840);
 assert(std::abs(g.crop[0]-248.88889f)<.001f && std::abs(g.crop[2]-1671.1111f)<.001f);
 assert(g.full_source_zoom && !g.linear_zoom);
 t.left=1;assert(!t.run().full_source_zoom);t.left=0;
 // Reset can be requested while the previous picture is still being imported.
 CDisplaySettings::GetInstance().zoom=1;assert(t.run().full_source_zoom);
 t.dest={0,0,1920,1080};assert(!t.run().full_source_zoom);
 t.dest={0,-15,1920,1065};assert(!t.run().full_source_zoom);
 CDisplaySettings::GetInstance().zoom=1.35f;
 t.dest={0,140,1920,940};window.w=2560;window.h=1440;g=t.run();assert(!g.full_source_zoom);
 assert(std::abs(g.placement[1]-186.66667f)<.001f && std::abs(g.placement[3]-1253.3333f)<.001f);
 assert(t.rotation(0));assert(!t.rotation(90) && !t.rotation(180) && !t.rotation(270));}
'''.replace("GEOMETRY", geometry).replace("GUARD", guard))

    def test_screenshot_readback_uses_current_surface_size(self):
        text = (TREE / "xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp").read_text()
        capture = body(text, "bool CDVBridgeGLES::ReadScreenshot(")
        standard = body((TREE / "xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.h").read_text(),
                        "bool StandardDVScreenshot()")
        prefix = capture[1:capture.index("  if (!read)")]
        self.run_program(r'''
#include <cassert>
#include <cstring>
#include <initializer_list>
#include <memory>
constexpr int LOGWARNING=1;
namespace DVBRIDGE {
 bool DiagnosticsEnabled(){return false;}unsigned DiagnosticNowMs(){return 0;}
 struct DiagnosticFailures{bool Record(unsigned,const char*){return false;}};
 template<class... T>void DiagnosticLog(T...){}
}
#include "dvbridge_core.h"
#include "dvbridge_policy.h"
constexpr int GL_READ_FRAMEBUFFER_BINDING=1,GL_READ_FRAMEBUFFER=2;
using GLint=int;void glGetIntegerv(int,int* p){*p=0;}void glBindFramebuffer(int,unsigned){}
namespace KODI::RENDERING::CAPTURE {
 struct StudioReferenceCarrier;
 struct ReadbackBuffer{int width=0,height=0;void* transfer{};};
 bool ReadScaledFramebufferRegion(int,int,int,int,unsigned,unsigned,int,bool,ReadbackBuffer&,bool){return false;}
 bool ReadFramebufferRegion(int,int,int w,int h,int,bool,ReadbackBuffer& p){p.width=w;p.height=h;return true;}
}
struct Identity {unsigned stream=1,picture=1,revision=1;bool operator==(const Identity&)const=default;};
struct dvbridge_candidate {};
struct Receipt {
 struct {Identity identity;bool resolved=true;} value;
 const dvbridge_candidate* candidate{};
};
const Receipt* dvbridge_render_dv_policy_output(const Receipt* receipt){return receipt;}
const dvbridge_candidate* dvbridge_render_candidate(const Receipt* renderer){return renderer->candidate;}
bool dvbridge_candidate_color(const dvbridge_candidate* candidate,dvbridge_carrier_color* out){
 if(!candidate)return false;
 for(unsigned row=0;row<3;++row)out->nonlinear[row][row]=out->linear[row][row]=1.0f;
 return true;
}
void pl_matrix3x3_mul(pl_matrix3x3*,const pl_matrix3x3* right){
 for(unsigned row=0;row<3;++row)assert(right->m[row][row]==1.0f);
}
struct StudioGpuPreview {
 explicit StudioGpuPreview(int){assert(false);}
 bool Read(unsigned,int,int,unsigned,unsigned,const float*,const float*,
           KODI::RENDERING::CAPTURE::ReadbackBuffer&){assert(false);return false;}
};
bool dvbridge_identity_equal(const Identity* a,const Identity* b){return *a==*b;}
struct Test{
 DVBRIDGE::DiagnosticFailures m_captureFailures;
 Identity m_pendingIdentity;
 dvbridge_candidate candidate;
 Receipt receipt{{},&candidate};Receipt* m_renderer=&receipt;
 struct {int gpu;}*m_gl=nullptr;
 std::unique_ptr<StudioGpuPreview> m_studioGpuPreview;
 int m_effectiveMode=DVBRIDGE_MODE_STANDARD;bool m_prepared=true,m_direct=true;unsigned m_scanoutFramebuffer=0,m_outputBits=8;
 struct Texture{struct{int w=1920,h=1080;}params;} texture;Texture* m_scanout=&texture;
 bool videoOnly=false,m_nativeOverlayEnabled=false,m_guiComposed=false,m_playerLed=false,m_hdr10=false,regraded=false;
 bool m_advanced=false,m_pendingExpansion=false,m_dvPolicyActive=false,m_packed=false;
 bool StandardDVScreenshot()const @@STANDARD@@
 bool ResolvedPolicyDVScreenshot()const{
  assert(m_effectiveMode!=DVBRIDGE_MODE_ENHANCED_DV);return false;
 }
 bool RegradedNativeDV()const{return regraded;}
 bool Pack(unsigned f,int w,int h,bool flip){return f==m_scanoutFramebuffer && w==texture.params.w && h==texture.params.h && flip;}
 struct {float rect[4]{};} m_nativeOverlay;
 struct CLog { static void Log(int,const char*){} };
 unsigned GetPQFramebuffer(bool){return 2;}
 bool ReadPlayerLedScreenshot(KODI::RENDERING::CAPTURE::ReadbackBuffer&){assert(false);return false;}
 bool run(){unsigned maxWidth=0,maxHeight=0;
  KODI::RENDERING::CAPTURE::StudioReferenceCarrier* deferred=nullptr;
  KODI::RENDERING::CAPTURE::ReadbackBuffer out;
  PREFIX return read && pixels.width==texture.params.w && pixels.height==texture.params.h;}
};
int main(){Test t;assert(t.run());
 for(auto mode:{DVBRIDGE_MODE_MASTER_REFERENCE,DVBRIDGE_MODE_REFERENCE_COMPACT}){
  t.m_effectiveMode=mode;t.texture.params={1920,1080};assert(t.run());
  t.texture.params={2560,1440};assert(t.run());}
 t.receipt.candidate=nullptr;assert(!t.run());t.receipt.candidate=&t.candidate;
 t.m_effectiveMode=DVBRIDGE_MODE_SDR;assert(t.run());
 t.m_effectiveMode=DVBRIDGE_MODE_STANDARD;t.m_hdr10=true;t.m_outputBits=10;assert(t.run());
 t.m_hdr10=false;t.m_advanced=t.m_pendingExpansion=t.m_dvPolicyActive=true;assert(t.run());
 ++t.receipt.value.identity.picture;assert(!t.run());--t.receipt.value.identity.picture;
 t.m_advanced=t.m_pendingExpansion=t.m_dvPolicyActive=false;
 t.regraded=true;t.m_direct=false;
 for(auto mode:{DVBRIDGE_MODE_MASTER_REFERENCE,DVBRIDGE_MODE_REFERENCE_COMPACT}){
  t.m_effectiveMode=mode;assert(t.run());}
 t.receipt.value.resolved=false;assert(!t.run());t.receipt.value.resolved=true;
 t.videoOnly=true;assert(!t.run());t.videoOnly=false;
 t.m_scanout=nullptr;assert(!t.run());}
'''.replace("PREFIX",prefix).replace("@@STANDARD@@",standard))

    def test_direct_hdr_admission_uses_actual_target(self):
        text = (TREE / "xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp").read_text()
        prepare = body(text, "bool CDVBridgeGLES::Prepare(")
        start = prepare.index("  if (m_hdr10 && !hdr10plus && allowPacked")
        condition = prepare[start:prepare.index("  {", start)]
        self.run_program(r'''
#include <cassert>
bool admit(int width,int height,bool whole=true){
 bool m_hdr10=true,hdr10plus=false,allowPacked=true,m_directUsable=true,m_scanout=true;
 struct {int x,y,width,height,target_width,target_height;} geometry{0,0,whole?width:width-2,height,width,height};
 CONDITION return true;return false;
}
int main(){assert(admit(1920,1080) && admit(2560,1440) && admit(3840,2160));
 assert(!admit(1920,1080,false));}
'''.replace("CONDITION",condition))

    def test_dv_mode_admission_accepts_native_targets_not_stale_uhd_only(self):
        text = (TREE / "xbmc/windowing/gbm/WinSystemGbm.cpp").read_text()
        predicate = body(text, "double DVOutputTimingRate(")
        self.run_program(r'''
#include <cassert>
#include <cstdint>
#include <initializer_list>
constexpr int DRM_MODE_FLAG_INTERLACE=1,DRM_MODE_FLAG_DBLSCAN=2,DRM_MODE_FLAG_3D_MASK=0xf<<14;
struct drmModeModeInfo {
 int hdisplay,vdisplay,clock=148500,htotal=2200,vtotal=1125,flags=0,vscan=0;
};
struct CResolutionUtils {static bool IsCB1RefreshRate(double value){return value>=10 && value<=60;}};
double usable(const drmModeModeInfo* mode) PREDICATE
int main(){
 assert(!usable(nullptr));
 for(int width: {1280,1920,2560,3840}){drmModeModeInfo mode{width,width*9/16};assert(usable(&mode));}
 drmModeModeInfo invalid{4096,2160};assert(!usable(&invalid));
 invalid={1921,1080};assert(!usable(&invalid));invalid={1920,0};assert(!usable(&invalid));
 invalid={1920,1080};invalid.flags=DRM_MODE_FLAG_INTERLACE;assert(!usable(&invalid));
 invalid.flags=0;invalid.clock*=2;assert(!usable(&invalid));
}
'''.replace("PREDICATE", predicate))

    def test_overlay_wrap_and_bounds_follow_current_scanout(self):
        text = (TREE / "xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp").read_text()
        overlay = body(text, "bool CDVBridgeGLES::SetNativeOverlay(")
        self.run_program(r'''
#include <algorithm>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <iterator>
constexpr int GL_R16F=1,GL_RGBA16F=2,GL_RGBA8=3;
struct Texture {struct {int w,h;}params;};using pl_tex=Texture*;
struct pl_opengl_wrap_params {unsigned texture=0;int width=0,height=0,iformat=0;};
void pl_tex_destroy(int,pl_tex* t){delete *t;*t=nullptr;}
unsigned wraps=0;
pl_tex pl_opengl_wrap(int,const pl_opengl_wrap_params* p){++wraps;return new Texture{{p->width,p->height}};}
struct CRect {float x1,y1,x2,y2;bool IsEmpty()const{return x1==x2||y1==y2;}};
struct Test {
 struct {int gpu=1;} gl;decltype(&gl) m_gl=&gl;
 Texture scanout{{1920,1080}};pl_tex m_scanout=&scanout;
 struct {float rect[4]{};bool input_pq=false,optimized=false;pl_tex texture=nullptr,degamma=nullptr,pq=nullptr;} m_nativeOverlay;
 bool m_nativeOverlayEnabled=false;uint64_t m_nativeOverlayRevision=0,m_nativeOverlayContent=0;
 unsigned m_nativeOverlayTextures[3]{};
 bool SetNativeOverlay(unsigned texture,unsigned degamma,unsigned pq,const CRect& bounds,uint64_t content,bool inputPQ,bool optimized=false) OVERLAY
 ~Test(){pl_tex_destroy(1,&m_nativeOverlay.texture);pl_tex_destroy(1,&m_nativeOverlay.degamma);pl_tex_destroy(1,&m_nativeOverlay.pq);}
};
int main(){Test t;
 assert(t.SetNativeOverlay(1,2,3,{0,0,3840,2160},1,false));
 assert(t.m_nativeOverlay.texture->params.w==1920 && t.m_nativeOverlay.texture->params.h==1080);
 assert(t.m_nativeOverlay.rect[2]==1920 && t.m_nativeOverlay.rect[3]==1080);
 auto beforeToggle=t.m_nativeOverlayRevision;auto beforeWraps=wraps;
 assert(t.SetNativeOverlay(1,2,3,{0,0,3840,2160},1,false,true));
 assert(t.m_nativeOverlay.optimized && t.m_nativeOverlayRevision>beforeToggle && wraps==beforeWraps);
 beforeToggle=t.m_nativeOverlayRevision;
 assert(t.SetNativeOverlay(1,2,3,{0,0,3840,2160},1,false,false));
 assert(!t.m_nativeOverlay.optimized && t.m_nativeOverlayRevision>beforeToggle && wraps==beforeWraps);
 auto revision=t.m_nativeOverlayRevision;t.scanout.params={1280,720};
 assert(t.SetNativeOverlay(1,2,3,{0,0,3840,2160},1,false));
 assert(t.m_nativeOverlayRevision>revision);
 assert(t.m_nativeOverlay.texture->params.w==1280 && t.m_nativeOverlay.texture->params.h==720);
 assert(t.m_nativeOverlay.degamma->params.w==256 && t.m_nativeOverlay.degamma->params.h==1);
 t.m_scanout=nullptr;assert(!t.SetNativeOverlay(1,2,3,{0,0,1280,720},1,false));
}
'''.replace("OVERLAY", overlay))

    def test_scanout_size_comes_from_current_egl_surface(self):
        text = (TREE / "xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp").read_text()
        rebind = body(text, "bool CDVBridgeGLES::RebindOutputSurface(")
        prefix = rebind[1:rebind.index("  GLint draw,")]
        reset = body(text, "void CDVBridgeGLES::ResetPlayerLedCpu()")
        self.run_program(r'''
#include <algorithm>
#include <cassert>
#include <vector>
inline void ClearInheritedGLErrors() {}
using EGLint=int;
constexpr int EGL_DRAW=1,EGL_WIDTH=2,EGL_HEIGHT=3,EGL_NO_DISPLAY=0,EGL_NO_SURFACE=0;
int display=1,surface=1,w=1920,h=1080;bool valid=true;
int eglGetCurrentDisplay(){return display;}int eglGetCurrentSurface(int){return surface;}
bool eglQuerySurface(int,int,int attr,int* out){*out=attr==EGL_WIDTH?w:h;return valid;}
struct pl_opengl_wrap_params{int width=0,height=0;};
struct Test {bool m_gl=true,m_pending=false,m_prepared=false;
 struct {void reset(){}} m_playerLedCpu;
 struct Receipt {bool playerLed, pagePending;};
 std::vector<Receipt> m_analyzerReceipts;
 void ResetPlayerLedCpu() RESET
 bool run(){ PREFIX
 return output.width==w && output.height==h;
 }};
int main(){Test t;assert(t.run());w=2560;h=1440;assert(t.run());w=3840;h=2160;assert(t.run());
 w=0;assert(!t.run());w=1921;assert(!t.run());w=1920;h=0;assert(!t.run());
 h=1080;valid=false;assert(!t.run());valid=true;surface=0;assert(!t.run());
 surface=1;display=0;assert(!t.run());}
'''.replace("PREFIX", prefix).replace("RESET", reset))

    def test_native_carrier_pack_accepts_current_target_and_rejects_stale_target(self):
        text = (TREE / "xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp").read_text()
        pack = body(text, "bool CDVBridgeGLES::Pack(")
        program = r'''
#include <cassert>
#include <cstdint>
#include "dvbridge_policy.h"
struct Texture {struct {int w,h;} params{1920,1080};};
struct Identity{uint64_t picture=1;};
bool dvbridge_identity_equal(const Identity* a,const Identity* b){return a->picture==b->picture;}
struct Submission {Identity identity;Texture* target;uint64_t resolveSerial,sequence;bool eligible;};
struct Output {uint64_t resolve_serial=3;struct {bool resolved=false;Texture* final_target=nullptr;unsigned final_framebuffer=0;Identity identity;} value;};
static Output result;
static int resolves=0;
bool dvbridge_render_dv_policy_resolve(void*,Texture* target,unsigned framebuffer,bool){++resolves;result.value.resolved=true;result.value.final_target=target;result.value.final_framebuffer=framebuffer;++result.resolve_serial;return true;}
Output* dvbridge_render_dv_policy_output(void*){return &result;}
void* dvbridge_render_candidate(void*){return nullptr;}
const uint32_t* dvbridge_packets(void*,unsigned* count){*count=0;return nullptr;}
bool dvbridge_gl_pack(void*,unsigned,unsigned,int,int,const uint32_t*,unsigned,bool){return true;}
struct CDVBridgeGLES {
 bool m_packed=false,m_prepared=true,m_advanced=false,m_dvPolicyActive=false,regraded=false;
 bool RegradedNativeDV()const{return regraded;}
 bool m_direct=true,m_live=true,m_asyncEligible=true,m_directUsable=true;
 unsigned m_scanoutFramebuffer=0;Texture texture;Texture* m_scanout=&texture;
 void* m_renderer=nullptr;void* m_packer=nullptr;int m_effectiveMode=DVBRIDGE_MODE_MASTER_REFERENCE;
 Identity m_pendingIdentity;uint64_t m_submissionSequence=0;Submission m_submission{};
 bool Failure(const char*){return false;}unsigned GetPQTexture(){return 0;}
 bool Pack(unsigned framebuffer,int width,int height,bool flipY) PACK
};
int main(){
 for(auto mode:{DVBRIDGE_MODE_MASTER_REFERENCE,DVBRIDGE_MODE_REFERENCE_COMPACT})
 for(auto size: {1280,1920,2560,3840}) {
  CDVBridgeGLES r;r.m_effectiveMode=mode;r.texture.params={size,size*9/16};
  assert(r.Pack(0,size,size*9/16,true));
  assert(!r.Pack(0,size+2,size*9/16,true));
  assert(!r.Pack(0,size,size*9/16,false));
  r.m_advanced=r.m_dvPolicyActive=true;
  assert(r.Pack(0,size,size*9/16,true));
  assert(!r.Pack(0,size+2,size*9/16,true));
  r.regraded=true;result.value.resolved=false;
  assert(r.Pack(0,size,size*9/16,true));
  const int prior=resolves;assert(r.Pack(0,size,size*9/16,true));assert(resolves==prior);
  ++r.m_pendingIdentity.picture;assert(r.Pack(0,size,size*9/16,true));assert(resolves==prior+1);
 }
}
'''.replace("PACK", pack).replace("#include <cstdint>", "#include <cstdint>\n#include <initializer_list>")
        self.run_program(program)

    def run_program(self, program):
        engine = Path(os.environ.get('CB1_TEST_ENGINE', str(Path(__file__).resolve().parents[2]/'CB1')))
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "test.cpp").write_text(program)
            built = subprocess.run(["c++", "-std=c++20", '-I'+str(engine/'src'), str(root / "test.cpp"),
                                    "-o", str(root / "test")], capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            ran = subprocess.run([str(root / "test")], capture_output=True, text=True)
            self.assertEqual(ran.returncode, 0, ran.stderr)

    def test_original_filter_choice_survives_shared_resolution(self):
        text = (TREE / "xbmc/cores/VideoPlayer/VideoRenderers/LinuxRendererGLES.cpp").read_text()
        signature = "ESCALINGMETHOD CLinuxRendererGLES::SelectScalingMethod() const"
        if signature in text:
            policy = body(text, signature)
            if "ResolveScalingMethod(" in policy:
                policy = body(text, "ESCALINGMETHOD CLinuxRendererGLES::ResolveScalingMethod(")
                policy = "{ auto method=m_videoSettings.m_ScalingMethod;\n" + policy[1:]
        else:
            original = body(text, "void CLinuxRendererGLES::UpdateVideoFilter()")
            supported = original[original.index("  if(!Supports(m_scalingMethod))"):
                                 original.index("  if (m_pVideoFilterShader)")]
            auto = original[original.index("  if (m_scalingMethod == VS_SCALINGMETHOD_AUTO)"):
                            original.index("  if (m_scalingMethod != previousMethod)")]
            policy = "{ auto method=m_videoSettings.m_ScalingMethod;\n" + (
                supported + auto).replace("m_scalingMethod", "method") + "return method; }"
        program = r'''
#include <cassert>
#include "cores/VideoSettings.h"
constexpr int LOGWARNING=1;
struct CLog { template<class... T>static void Log(T&&...){} };
struct Advanced { float m_videoAutoScaleMaxFps=30; };
struct Component { Advanced a; Advanced* GetAdvancedSettings(){ return &a; } };
struct CServiceBroker { static Component* GetSettingsComponent(){static Component c; return &c;} };
struct CLinuxRendererGLES {
 struct { ESCALINGMETHOD m_ScalingMethod=VS_SCALINGMETHOD_AUTO; } m_videoSettings;
 float m_sourceWidth=640,m_sourceHeight=360,m_fps=24;
 struct { float Width()const{return 3840;} float Height()const{return 2160;} } m_viewRect;
 bool supported=true;
 bool Supports(ESCALINGMETHOD)const{return supported;}
 ESCALINGMETHOD SelectScalingMethod() const POLICY
};
int main() {
 CLinuxRendererGLES r;
 assert(r.SelectScalingMethod()==VS_SCALINGMETHOD_LANCZOS3_FAST);
 r.m_fps=60;assert(r.SelectScalingMethod()==VS_SCALINGMETHOD_LINEAR);
 r.m_fps=24;r.m_sourceWidth=1920;r.m_sourceHeight=1080;
 assert(r.SelectScalingMethod()==VS_SCALINGMETHOD_LINEAR);
 r.m_videoSettings.m_ScalingMethod=VS_SCALINGMETHOD_LANCZOS3;
 assert(r.SelectScalingMethod()==VS_SCALINGMETHOD_LANCZOS3);
 r.supported=false;assert(r.SelectScalingMethod()==VS_SCALINGMETHOD_LINEAR);
 r.m_videoSettings.m_ScalingMethod=VS_SCALINGMETHOD_AUTO;
 assert(r.SelectScalingMethod()==VS_SCALINGMETHOD_LINEAR);
 r.supported=true;r.m_videoSettings.m_ScalingMethod=VS_SCALINGMETHOD_NEAREST;
 assert(r.SelectScalingMethod()==VS_SCALINGMETHOD_NEAREST);
}
'''.replace("POLICY", policy)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "test.cpp").write_text(program)
            built = subprocess.run(["c++", "-std=c++20", "-I" + str(TREE / "xbmc"),
                                    str(root / "test.cpp"), "-o", str(root / "test")],
                                   capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            ran = subprocess.run([str(root / "test")], capture_output=True, text=True)
            self.assertEqual(ran.returncode, 0, ran.stderr)


if __name__ == "__main__":
    unittest.main()
