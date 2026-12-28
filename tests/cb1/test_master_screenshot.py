"""Decode actual Master carrier bytes only in screenshot readback."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from shipped_kodi import ROOT, shipped_code
from engine_fixture import native_reference_declaration


class MasterScreenshot(unittest.TestCase):
    def test_native_readback_preserves_framebuffer_and_other_modes(self):
        from test_native_video_source import body
        renderer=shipped_code('xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp')
        implementation=body(renderer,'bool CDVBridgeGLES::ReadScreenshot(')
        policy_carrier=body(renderer,'bool CDVBridgeGLES::ResolvedPolicyDVScreenshot() const')
        standard=body(shipped_code('xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.h'), 'bool StandardDVScreenshot()')
        player_led=body(renderer,'bool CDVBridgeGLES::ReadPlayerLedScreenshot(')
        diagnostics=body(shipped_code('xbmc/utils/DVBridgeDiagnosticState.h'),'class DiagnosticFailures')
        matrix_declarations = (ROOT/'CB1/src/dvbridge_metadata.h').read_text().splitlines()
        carrier_matrices = '\n'.join(line for line in matrix_declarations if line.startswith(
            ('static const int16_t dvbridge_output_ycc[', 'static const uint16_t dvbridge_output_lms[')))
        program=shipped_code('xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeScreenshot.h')+r'''
#include <array>
#include <cassert>
#include <memory>
#include <utility>
#include <cstring>
#include <string>
constexpr int LOGWARNING=1;
struct CLog { static void Log(int,const char*){} };
namespace DVBRIDGE {
class DiagnosticFailures DIAGNOSTICS;
inline bool enabled=false;inline uint64_t now=0;inline unsigned logs=0;inline std::string lastStage;
bool DiagnosticsEnabled(){return enabled;}uint64_t DiagnosticNowMs(){return now;}
template<class... T>void DiagnosticLog(int,const char*,const char* stage,T...){++logs;lastStage=stage;}
}
constexpr int DVBRIDGE_MODE_STANDARD=1,DVBRIDGE_MODE_HDR10_BASIC=2,DVBRIDGE_MODE_ENHANCED_DV=4,DVBRIDGE_MODE_MASTER_REFERENCE=5,DVBRIDGE_MODE_SDR=7,AV_PIX_FMT_RGBA=1,AV_PIX_FMT_RGBA64LE=2,AV_PIX_FMT_BGRA=3,AV_PIX_FMT_X2BGR10LE=4;
@@NATIVE_REFERENCE@@
constexpr int GL_READ_FRAMEBUFFER_BINDING=1,GL_READ_FRAMEBUFFER=2;
constexpr int GL_DRAW_FRAMEBUFFER_BINDING=3,GL_DRAW_FRAMEBUFFER=4;
using GLint=int;
using GLuint=unsigned;
int bound=99,draw=98,readTarget=-1,depth=0,readFormat=AV_PIX_FMT_RGBA;
bool flip=false,readOK=true,mapOK=true,previewOK=false;
unsigned previewCalls{};
uint8_t carrierPixels[8]{};
void glGetIntegerv(int target,int* out){*out=target==GL_READ_FRAMEBUFFER_BINDING?bound:draw;}
void glBindFramebuffer(int target,unsigned value){(target==GL_READ_FRAMEBUFFER?bound:draw)=value;}
inline void ClearInheritedGLErrors() {}
struct pl_tex_params {int w=3840,h=2160,format=11;bool renderable=false;};
struct Texture {pl_tex_params params;};
using pl_tex=Texture*;
struct dvbridge_policy {int peak=1500;};
bool allocOK=true,resolveOK=true;
unsigned allocated=0,destroyed=0,resolved=0;
pl_tex pl_tex_create(int, const pl_tex_params* params){
 assert(params->w==3840 && params->h==2160 && params->format==11 && params->renderable);
 bound=6;draw=7;
 if(!allocOK)return nullptr;
 ++allocated;return new Texture{*params};
}
void pl_tex_destroy(int,pl_tex* target){if(*target){++destroyed;delete *target;*target=nullptr;}}
bool dvbridge_resolve_player_led_rgb10(int,const dvbridge_policy* policy,pl_tex picture,
                                      pl_tex target,bool flipY){
 assert(policy->peak==1500 && picture!=target && !flipY);++resolved;
 return resolveOK;
}
void pl_opengl_unwrap(int,pl_tex,void*,void*,GLuint* fbo){*fbo=78;}
namespace KODI::RENDERING::CAPTURE {
struct StudioReferenceCarrier @@CARRIER@@;
struct ReadbackBuffer {std::unique_ptr<uint8_t[]> pixels; unsigned width=0,height=0;int stride=0,format=0;
 bool colorEncodingVerified=true,studioSrgb=false;void* transfer{};};
bool ReadFramebufferRegion(int,int,int w,int h,int bits,bool upsideDown,ReadbackBuffer& out){
 assert(w==3840 && h==2160);depth=bits;flip=upsideDown;readTarget=bound;
 if(allocated!=destroyed)assert(bound==78);
 if(!readOK)return false;
 out.width=2;out.height=1;out.stride=upsideDown ? -8 : 8;out.format=readFormat;
 out.pixels=std::make_unique<uint8_t[]>(8);
 std::copy_n(carrierPixels,8,out.pixels.get());
 return true;
}
bool ReadScaledFramebufferRegion(int x,int y,int w,int h,unsigned mw,unsigned mh,int bits,bool flip,
                                 ReadbackBuffer& out,bool pairs){
 assert(mw==640 && mh==360 && (pairs ? bits==8 && flip : (bits==16 && !flip) || (bits==10 && flip)));
 return ReadFramebufferRegion(x,y,w,h,bits,flip,out);
}}
struct StudioGpuPreview {
 explicit StudioGpuPreview(int gpu){assert(gpu==1);}
 bool Read(unsigned source,int width,int height,unsigned maxWidth,unsigned maxHeight,
           const float* decode,const float* linear,KODI::RENDERING::CAPTURE::ReadbackBuffer& out){
  assert(source==42 && width==3840 && height==2160 && maxWidth==640 && maxHeight==360);
  assert(decode[0]==1.0f && decode[1]==0.0f && decode[3]==0.0f && linear[0]>3.0f);
  ++previewCalls;
  if(!previewOK)return false;
  out.pixels=std::make_unique<uint8_t[]>(8);
  out.width=2;out.height=1;out.stride=8;out.format=AV_PIX_FMT_RGBA;out.studioSrgb=true;
  return true;
 }
};
struct pl_matrix3x3 {float m[3][3];};
constexpr int PL_COLOR_PRIM_BT_2020=3,PL_COLOR_PRIM_BT_709=1,PL_INTENT_RELATIVE_COLORIMETRIC=0;
constexpr pl_matrix3x3 pl_matrix3x3_identity={{{1,0,0},{0,1,0},{0,0,1}}};
int pl_raw_primaries_get(int p){return p;}
pl_matrix3x3 pl_get_color_mapping_matrix(int,int,int){return pl_matrix3x3_identity;}
constexpr int16_t cb1_ipt_output_ycc[9]={8194,799,1681,8194,-933,1091,8194,267,-5545};
constexpr int16_t cb1_ipt_output_lms[9]={17080,-348,-348,-348,17080,-348,-348,-348,17080};
CARRIER_MATRICES
struct dvbridge_carrier_color {float nonlinear[3][3], offset[3], linear[3][3];};
enum class Carrier { Source, IPT, YCC };
static Carrier domain=Carrier::Source;
const Carrier* dvbridge_render_candidate(int){return &domain;}
bool dvbridge_candidate_color(const Carrier* candidate,dvbridge_carrier_color* out){
 if(!candidate || !mapOK)return false;
 for(int i=0;i<9;i++){
   out->nonlinear[i/3][i%3]=*candidate==Carrier::IPT?cb1_ipt_output_ycc[i]/8192.f:
       *candidate==Carrier::YCC?dvbridge_output_ycc[i]/8192.f:float(i%4==0);
   out->linear[i/3][i%3]=*candidate==Carrier::IPT?cb1_ipt_output_lms[i]/16384.f:
       *candidate==Carrier::YCC?dvbridge_output_lms[i]/16384.f:float(i%4==0);
 }
 out->offset[0]=*candidate==Carrier::YCC?1.f/16:0.f;
 out->offset[1]=out->offset[2]=*candidate==Carrier::Source?0.f:.5f;
 return true;
}
void pl_matrix3x3_mul(pl_matrix3x3* left,const pl_matrix3x3* right){
 pl_matrix3x3 product{};
 for(unsigned i=0;i<3;++i)for(unsigned j=0;j<3;++j)for(unsigned k=0;k<3;++k)
   product.m[i][j]+=left->m[i][k]*right->m[k][j];
 *left=product;
}
struct FixtureIdentity {uint64_t stream=3,picture=4,revision=5;bool operator==(const FixtureIdentity&) const=default;};
struct {const Carrier* candidate=&domain;uint64_t resolve_serial{};struct {bool resolved=true;FixtureIdentity identity;
  Texture* final_target{};unsigned final_framebuffer{};
  struct {int mode=DVBRIDGE_MODE_MASTER_REFERENCE;bool master_ipt=true;} policy;}value;} receipt;
const auto* dvbridge_render_dv_policy_output(int){return &receipt;}
bool dvbridge_identity_equal(const FixtureIdentity* a,const FixtureIdentity* b){return *a==*b;}
struct CDVPlaybackInfo {enum {FEL=2};};
namespace DVBRIDGE {enum class OutputMode{MasterReference};}
struct CDVBridgeGLES {
 struct {DVBRIDGE::OutputMode output=DVBRIDGE::OutputMode::MasterReference;int sdrPreset=0;double sdrGamma=2.4;}m_requested;
 DVBRIDGE::DiagnosticFailures m_captureFailures;
 FixtureIdentity m_pendingIdentity;
 bool regraded=false,m_advanced=false,m_dvPolicyActive=false,m_packed=false;
 bool StandardDVScreenshot() const @@STANDARD@@
 bool RegradedNativeDV() const{return regraded;}
 bool ResolvedPolicyDVScreenshot() const @@POLICY_CARRIER@@
 bool Pack(unsigned f,int w,int h,bool flip){assert(regraded && f==m_scanoutFramebuffer && w==m_scanout->params.w && h==m_scanout->params.h && flip);return true;}
 int m_effectiveMode=5;bool m_prepared=true,m_direct=true,m_hdr10Limited=false;unsigned m_outputBits=10;
 bool m_hdr10=true,m_playerLed=false,sourceCarrier=true,m_pendingExpansion=false;
 bool UsesMasterSourceCarrier() const {return sourceCarrier;}
 Texture texture, picture;
 Texture* m_scanout=&texture;
 struct {FixtureIdentity identity;Texture* target{};uint64_t resolveSerial{};}m_submission;
 pl_tex m_playerLedPicture=&picture;
 dvbridge_policy m_playerLedPolicy;
 struct {int gpu=1;} context,*m_gl=&context;
 std::unique_ptr<StudioGpuPreview> m_studioGpuPreview;
 int m_renderer=1;
 unsigned m_scanoutFramebuffer=42,m_pendingInfo=2,pqFramebuffer=77;int pqCalls=0;
 struct {const void* Data(){return this;}size_t Size(){return 10;}}m_pendingMetadata;
 bool m_pendingOverlayVisible=false, m_overlayVisible=false, m_guiComposed=false, m_nativeOverlayEnabled=false;
 struct {float rect[4]{};} m_nativeOverlay;
 unsigned GetPQFramebuffer(bool forGUI){++pqCalls;if(forGUI)m_guiComposed=true;return pqFramebuffer;}
 bool ReadPlayerLedScreenshot(KODI::RENDERING::CAPTURE::ReadbackBuffer& out) @@PLAYER_LED@@
 struct {struct {int primaries=PL_COLOR_PRIM_BT_709;} container;} sdrOutput;
 auto HDR10Output() const {return &sdrOutput;}
 bool ReadScreenshot(KODI::RENDERING::CAPTURE::ReadbackBuffer& out, bool videoOnly=false, unsigned maxWidth=0, unsigned maxHeight=0, KODI::RENDERING::CAPTURE::StudioReferenceCarrier* deferred=nullptr) @@BODY@@
};
int main(){
 CDVBridgeGLES bridge;KODI::RENDERING::CAPTURE::ReadbackBuffer out;
 KODI::RENDERING::CAPTURE::StudioReferenceCarrier deferred;
 previewOK=true;readOK=false;
 assert(bridge.ReadScreenshot(out,false,640,360,&deferred) && previewCalls==1);
 assert(out.studioSrgb && !deferred.pending && bound==99 && draw==98);
 previewOK=false;readOK=true;
 assert(bridge.ReadScreenshot(out,false,640,360,&deferred) && previewCalls==2);
 assert(deferred.pending && !out.studioSrgb && !out.colorEncodingVerified && out.format==AV_PIX_FMT_RGBA);
 assert(std::memcmp(out.pixels.get(),carrierPixels,8)==0);
 deferred={};
 assert(bridge.ReadScreenshot(out,false,0,0,&deferred) && previewCalls==2);
 assert(deferred.pending && !out.colorEncodingVerified && out.format==AV_PIX_FMT_RGBA);
 assert(std::memcmp(out.pixels.get(),carrierPixels,8)==0);

 assert(bridge.ReadScreenshot(out, false, 640, 360));
 assert(bridge.ReadScreenshot(out));assert(bound==99 && depth==8 && flip);
 assert(out.format==AV_PIX_FMT_RGBA64LE && out.stride==-16 && bridge.pqCalls==0);
 assert(out.colorEncodingVerified);
 auto* accepted=out.pixels.get();
 bridge.m_pendingOverlayVisible=bridge.m_overlayVisible=true; // Scheduled for later, clean current frame.
 assert(bridge.ReadScreenshot(out,true));
 bridge.m_nativeOverlayEnabled=true; // An empty rect only primes the Master compositor.
 assert(bridge.ReadScreenshot(out,true));
 bridge.m_nativeOverlay.rect[2]=bridge.m_nativeOverlay.rect[3]=1;
 accepted=out.pixels.get();
 assert(!bridge.ReadScreenshot(out,true) && out.pixels.get()==accepted);
 assert(bridge.ReadScreenshot(out,false));
 domain=Carrier::IPT;
 // Packed converted IPT from the rendered Y=2223, Cb=1530, Cr=1522 test patch.
 const uint8_t iptPair[]={95,138,175,255,95,138,47,255};
 std::copy_n(iptPair,8,carrierPixels);
 assert(bridge.ReadScreenshot(out,false) && out.colorEncodingVerified);
 const auto* ipt=reinterpret_cast<const uint16_t*>(out.pixels.get());
 assert(ipt[0]==23221 && ipt[1]==35492 && ipt[2]==41290 && ipt[3]==65535);
 bridge.regraded=bridge.m_advanced=bridge.m_dvPolicyActive=true;
 assert(bridge.ReadScreenshot(out) && out.colorEncodingVerified);
 accepted=out.pixels.get();++receipt.value.identity.picture;
 assert(!bridge.ReadScreenshot(out) && out.pixels.get()==accepted);
 bridge.regraded=bridge.m_advanced=bridge.m_dvPolicyActive=false;
 --receipt.value.identity.picture;domain=Carrier::Source;
 bridge.m_pendingOverlayVisible=bridge.m_overlayVisible=bridge.m_nativeOverlayEnabled=false;
 bridge.m_guiComposed=true;
 assert(!bridge.ReadScreenshot(out,true));
 bridge.m_guiComposed=false;
 assert(bridge.ReadScreenshot(out,true)); accepted=out.pixels.get(); bridge.m_direct=false;
 assert(!bridge.ReadScreenshot(out) && out.pixels.get()==accepted && bound==99);
 bridge.m_direct=true;readOK=false;
 assert(!bridge.ReadScreenshot(out) && bound==99 && out.pixels.get()==accepted);
 readOK=true;mapOK=false;
 assert(!bridge.ReadScreenshot(out) && bound==99 && out.pixels.get()==accepted);
 bridge.m_effectiveMode=DVBRIDGE_MODE_HDR10_BASIC;bridge.m_direct=false;
 assert(bridge.ReadScreenshot(out));assert(bound==99 && depth==16 && !flip && bridge.pqCalls==1);
 assert(out.format==AV_PIX_FMT_RGBA && out.stride==8);
 assert(out.colorEncodingVerified);
 bridge.m_playerLed=true;
 const int priorPlayerLedPQ=bridge.pqCalls;
 assert(bridge.ReadScreenshot(out) && out.colorEncodingVerified);
 assert(allocated==1 && resolved==1 && destroyed==1 && bridge.pqCalls==priorPlayerLedPQ);
 assert(bound==99 && draw==98 && depth==16 && !flip);
 accepted=out.pixels.get();
 allocOK=false;
 assert(!bridge.ReadScreenshot(out) && bound==99 && draw==98 && out.pixels.get()==accepted);
 allocOK=true;resolveOK=false;
 assert(!bridge.ReadScreenshot(out) && allocated==2 && destroyed==2 && out.pixels.get()==accepted);
 resolveOK=true;readOK=false;
 assert(!bridge.ReadScreenshot(out) && allocated==3 && destroyed==3 && out.pixels.get()==accepted);
 readOK=true;bridge.m_playerLedPicture=nullptr;
 assert(!bridge.ReadScreenshot(out) && allocated==3 && bridge.pqCalls==priorPlayerLedPQ);
 bridge.m_playerLedPicture=&bridge.picture;
 bridge.m_guiComposed=false;
 assert(!bridge.ReadScreenshot(out,true) && allocated==3);
 bridge.m_playerLed=false;
 bridge.m_guiComposed=false;
 assert(bridge.ReadScreenshot(out,true) && !bridge.m_guiComposed);
 // The expanded SDR source produces a real BT.2020 PQ texture before DV packing.
 // A standard capture must be eligible for sRGB conversion even in TV-led output.
 bridge.m_effectiveMode=DVBRIDGE_MODE_STANDARD;bridge.m_hdr10=false;
 bridge.m_pendingExpansion=bridge.m_advanced=bridge.m_dvPolicyActive=true;bridge.m_guiComposed=false;
 readFormat=AV_PIX_FMT_RGBA64LE;
 assert(bridge.ReadScreenshot(out,false) && out.colorEncodingVerified);
 assert(depth==16 && !flip && bound==99 && out.format==AV_PIX_FMT_RGBA64LE);
 // Failed readback must not publish a different or incorrectly tagged frame.
 accepted=out.pixels.get();readOK=false;
 assert(!bridge.ReadScreenshot(out,false) && out.pixels.get()==accepted && bound==99);
 readOK=true;bridge.pqFramebuffer=0;
 assert(!bridge.ReadScreenshot(out,false) && out.pixels.get()==accepted && bound==99);
 bridge.pqFramebuffer=77;
 // Native expansion may have already rendered the only output onto the default carrier.
 bridge.m_direct=true;bridge.m_scanoutFramebuffer=0;domain=Carrier::YCC;readFormat=AV_PIX_FMT_RGBA;mapOK=true;
 assert(bridge.ReadScreenshot(out,false,640,360) && out.colorEncodingVerified && depth==8 && flip && readTarget==0);
 const auto* ycc=reinterpret_cast<const uint16_t*>(out.pixels.get());
 const uint16_t expanded[]={ycc[0],ycc[1],ycc[2]};
 ++receipt.value.identity.picture;
 assert(!bridge.ReadScreenshot(out,false,640,360));
 --receipt.value.identity.picture;
 // A Standard reference picture can carry an authored IPT matrix with the same input bytes.
 bridge.m_pendingExpansion=bridge.m_advanced=bridge.m_dvPolicyActive=false;domain=Carrier::IPT;
 assert(bridge.ReadScreenshot(out,false,640,360) && out.colorEncodingVerified && depth==8);
 const auto* standard=reinterpret_cast<const uint16_t*>(out.pixels.get());
 assert(standard[0]==23221 && standard[1]==35492 && standard[2]==41290);
 assert(!std::equal(expanded,expanded+3,standard));
 bridge.m_direct=false;readFormat=AV_PIX_FMT_RGBA64LE;
 assert(bridge.ReadScreenshot(out,false,640,360) && out.colorEncodingVerified && depth==16 && !flip && !bridge.m_guiComposed);
 // An old expansion flag is not sufficient for another output policy.
 bridge.m_pendingExpansion=true;bridge.m_effectiveMode=DVBRIDGE_MODE_ENHANCED_DV;
 assert(bridge.ReadScreenshot(out,false) && !out.colorEncodingVerified);
 // A genuine packed generated/adaptive receipt carries the candidate's actual
 // YCbCr matrices. Stale or foreign resolve/page/identity never qualifies.
 bridge.m_pendingExpansion=false;bridge.m_advanced=bridge.m_dvPolicyActive=bridge.m_packed=true;
 receipt.resolve_serial=bridge.m_submission.resolveSerial=7;
 receipt.value.final_target=bridge.m_submission.target=bridge.m_scanout;
 receipt.value.final_framebuffer=bridge.m_scanoutFramebuffer;
 receipt.value.identity=bridge.m_submission.identity=bridge.m_pendingIdentity;
 domain=Carrier::YCC;readFormat=AV_PIX_FMT_RGBA;
 for(int mode:{DVBRIDGE_MODE_STANDARD,DVBRIDGE_MODE_ENHANCED_DV}){
  bridge.m_effectiveMode=mode;assert(bridge.ResolvedPolicyDVScreenshot());
  assert(bridge.ReadScreenshot(out,false,640,360)&&out.colorEncodingVerified&&depth==8&&flip);
  const auto* packed=reinterpret_cast<const uint16_t*>(out.pixels.get());
  assert(std::equal(expanded,expanded+3,packed));
 }
 ++receipt.resolve_serial;assert(!bridge.ResolvedPolicyDVScreenshot());
 assert(!bridge.ReadScreenshot(out,false,0,0,&deferred));--receipt.resolve_serial;
 ++receipt.value.final_framebuffer;assert(!bridge.ResolvedPolicyDVScreenshot());--receipt.value.final_framebuffer;
 receipt.value.final_target=&bridge.picture;assert(!bridge.ResolvedPolicyDVScreenshot());receipt.value.final_target=bridge.m_scanout;
 ++receipt.value.identity.picture;assert(!bridge.ResolvedPolicyDVScreenshot());--receipt.value.identity.picture;
 ++bridge.m_submission.identity.revision;assert(!bridge.ResolvedPolicyDVScreenshot());--bridge.m_submission.identity.revision;
 bridge.m_packed=false;assert(!bridge.ResolvedPolicyDVScreenshot());
 bridge.m_advanced=bridge.m_dvPolicyActive=false;
 bridge.m_pendingExpansion=false;readFormat=AV_PIX_FMT_RGBA;
 bridge.m_effectiveMode=DVBRIDGE_MODE_SDR;bridge.m_direct=true;mapOK=false;
 const int priorPQ=bridge.pqCalls;
 assert(bridge.ReadScreenshot(out));assert(bound==99 && depth==10 && flip);
 assert(bridge.pqCalls==priorPQ && out.format==AV_PIX_FMT_RGBA64LE && out.stride==-16);
 bridge.m_scanoutFramebuffer=0; // Native EGL output may be the default framebuffer.
 assert(bridge.ReadScreenshot(out) && bridge.pqCalls==priorPQ && bound==99);
 assert(depth==10 && flip && out.format==AV_PIX_FMT_RGBA64LE && out.stride==-16);
 deferred={};
 assert(bridge.ReadScreenshot(out,false,0,0,&deferred));
 assert(deferred.pending && deferred.sdr && deferred.sdr->bits==10 && !out.colorEncodingVerified);
 assert(out.format==AV_PIX_FMT_RGBA && out.stride==-8 && !deferred.sdr->wide);
 deferred={};
 assert(bridge.ReadScreenshot(out,false,640,360,&deferred));
 assert(deferred.pending && deferred.sdr && !out.colorEncodingVerified);
 assert(bridge.ReadScreenshot(out,false,640,360) && out.colorEncodingVerified);
 bridge.m_direct=false;accepted=out.pixels.get();
 assert(!bridge.ReadScreenshot(out) && out.pixels.get()==accepted && bound==99);
 DVBRIDGE::enabled=true;bridge.m_prepared=false;
 for(int i=0;i<1000;++i)assert(!bridge.ReadScreenshot(out));
 assert(DVBRIDGE::logs==1 && DVBRIDGE::lastStage=="unprepared");
 DVBRIDGE::now=30000;assert(!bridge.ReadScreenshot(out));assert(DVBRIDGE::logs==2);
 bridge.m_prepared=true;bridge.m_scanout=nullptr;assert(!bridge.ReadScreenshot(out));
 assert(DVBRIDGE::lastStage=="no-scanout");
 bridge.m_scanout=&bridge.texture;bridge.m_direct=false;assert(!bridge.ReadScreenshot(out));
 assert(DVBRIDGE::lastStage=="direct-target");
 bridge.m_direct=true;readOK=false;assert(!bridge.ReadScreenshot(out));
 assert(DVBRIDGE::lastStage=="readback");
 const auto bounded=DVBRIDGE::logs;readOK=true;readFormat=99;assert(!bridge.ReadScreenshot(out));
 assert(DVBRIDGE::logs==bounded); // At most four failure reports per 30-second window.
 DVBRIDGE::now=60000;assert(!bridge.ReadScreenshot(out));
 assert(DVBRIDGE::lastStage=="unsupported-format");
 readFormat=AV_PIX_FMT_RGBA;bridge.m_requested.sdrPreset=2;bridge.m_requested.sdrGamma=NAN;
 assert(!bridge.ReadScreenshot(out));assert(DVBRIDGE::lastStage=="decode");
 assert(out.pixels.get()==accepted && bound==99);
}
'''.replace('@@BODY@@',implementation).replace('@@POLICY_CARRIER@@',policy_carrier).replace('@@STANDARD@@',standard).replace('@@PLAYER_LED@@',player_led).replace('DIAGNOSTICS',diagnostics).replace('CARRIER_MATRICES',carrier_matrices)
        with tempfile.TemporaryDirectory() as directory:
            source,binary=Path(directory)/'read.cpp',Path(directory)/'read'
            carrier=body(shipped_code('xbmc/rendering/capture/CaptureTypes.h'), 'struct StudioReferenceCarrier')
            source.write_text(program.replace("@@NATIVE_REFERENCE@@", native_reference_declaration())
                              .replace("@@CARRIER@@", carrier))
            result=subprocess.run(['c++','-std=c++20','-O2',str(source),'-o',str(binary)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run([str(binary)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_final_sdr_readback_expands_range_and_normalizes_gamma(self):
        header=shipped_code('xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeScreenshot.h').replace('#pragma once','')
        program=header+r'''
#include <array>
#include <cassert>
#include <array>
int main(){
 using namespace DVBRIDGE;
 std::array<uint16_t,12> out{};
 for(unsigned bits:{8u,10u,12u})for(bool limited:{false,true}){
  const unsigned maximum=(1u<<bits)-1;
  const unsigned lo=limited ? 16u<<(bits-8) : 0;
  const unsigned hi=limited ? 235u<<(bits-8) : maximum;
  uint16_t samples[8]{};
  for(unsigned c=0;c<3;++c){samples[c]=std::lround(double(lo)*65535/maximum);
   samples[4+c]=std::lround(double(hi)*65535/maximum);}
  samples[3]=32768;samples[7]=65535;
  for(double gamma:{2.2,2.4,2.6}){
   assert(DecodeSDRScreenshot(reinterpret_cast<uint8_t*>(samples),1,2,
       SDRScreenshotFormat::RGBA16,bits,limited,gamma,out.data()));
   for(unsigned c=0;c<3;++c){assert(out[c]<=2);assert(out[4+c]>=65533);}
   assert(out[3]==32768 && out[7]==65535); // Alpha and GL row order stay intact.
  }
 }
 const uint8_t rgba[8]={255,0,0,128,0,0,255,255};
 assert(DecodeSDRScreenshot(rgba,2,1,SDRScreenshotFormat::BGRA8,8,false,2.4,out.data()));
 assert(out[0]==0 && out[2]==65535 && out[3]==32896 && out[4]==65535 && out[6]==0);
 uint32_t packed[2]={64u|(64u<<10)|(64u<<20)|(3u<<30),940u|(940u<<10)|(940u<<20)|(1u<<30)};
 assert(DecodeSDRScreenshot(reinterpret_cast<uint8_t*>(packed),2,1,
     SDRScreenshotFormat::RGB10,10,true,2.4,out.data()));
 assert(out[0]==0 && out[4]==65535 && out[3]==65535 && out[7]==65535);
 const uint16_t middle[4]={32768,32768,32768,65535};
 const double expected[3]={0.5038667822745281,0.4725,0.44289369993959327};
 int i=0;for(double gamma:{2.2,2.4,2.6}){
  assert(DecodeSDRScreenshot(reinterpret_cast<const uint8_t*>(middle),1,1,
      SDRScreenshotFormat::RGBA16,12,false,gamma,out.data()));
  assert(std::abs(double(out[0])/65535-expected[i++])<2./65535);
 }
 const auto accepted=out;
 assert(!DecodeSDRScreenshot(rgba,1,1,SDRScreenshotFormat::RGBA8,7,false,2.4,out.data()));
 assert(!DecodeSDRScreenshot(rgba,1,1,SDRScreenshotFormat::RGBA8,8,false,NAN,out.data()));
 assert(out==accepted);
}
'''
        with tempfile.TemporaryDirectory() as directory:
            source,binary=Path(directory)/'sdr.cpp',Path(directory)/'sdr'
            source.write_text(program)
            result=subprocess.run(['c++','-std=c++20','-O2','-Wall','-Wextra','-Werror',str(source),'-o',str(binary)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run([str(binary)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_quantized_sdr_transfer_matches_scalar_for_every_code(self):
        header=shipped_code('xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeScreenshot.h').replace('#pragma once','')
        program=header+r'''
#include <array>
#include <cassert>
#include <vector>
uint16_t scalar(unsigned code,unsigned maximum,unsigned bits,bool limited,double gamma){
 const double offset=limited ? double(16u<<(bits-8))/((1u<<bits)-1) : 0;
 const double scale=limited ? double(219u<<(bits-8))/((1u<<bits)-1) : 1;
 const double value=double(code)/maximum;
 const double linear=std::pow(std::clamp((value-offset)/scale,0.0,1.0),gamma);
 const double srgb=linear<=0.0031308 ? 12.92*linear : 1.055*std::pow(linear,1.0/2.4)-0.055;
 return static_cast<uint16_t>(std::lround(std::clamp(srgb,0.0,1.0)*65535));
}
int main(){using F=DVBRIDGE::SDRScreenshotFormat;
 for(F format:{F::RGBA8,F::BGRA8,F::RGBA16,F::RGB10}){
  const unsigned maximum=format==F::RGBA16 ? 65535 : format==F::RGB10 ? 1023 : 255;
  const unsigned count=maximum+1,step=format==F::RGBA16 ? 8 : 4;
  std::vector<uint8_t> input(size_t(count)*step);std::vector<uint16_t> output(size_t(count)*4);
  for(unsigned i=0;i<count;++i){
   const unsigned codes[4]={i,maximum-i,(i*37)%count,format==F::RGBA16 ? (i*7)&65535 : i&255};
   auto* p=input.data()+size_t(i)*step;
   if(format==F::RGB10){uint32_t packed=codes[0]|codes[1]<<10|codes[2]<<20|(i&3)<<30;
    for(unsigned c=0;c<4;++c)p[c]=(packed>>(8*c))&255;
   }else for(unsigned c=0;c<4;++c){
    if(format==F::RGBA16){p[2*c]=codes[c]&255;p[2*c+1]=codes[c]>>8;}
    else p[format==F::BGRA8 && c<3 ? 2-c : c]=codes[c];
   }
  }
  for(unsigned bits=8;bits<=16;++bits)for(bool limited:{false,true})for(double gamma:{1.8,2.2,2.35,2.4,2.6,2.8}){
   assert(DVBRIDGE::DecodeSDRScreenshot(input.data(),count,1,format,bits,limited,gamma,output.data()));
   for(unsigned i=0;i<count;++i){
    assert(output[4*i]==scalar(i,maximum,bits,limited,gamma));
    assert(output[4*i+1]==scalar(maximum-i,maximum,bits,limited,gamma));
    assert(output[4*i+2]==scalar((i*37)%count,maximum,bits,limited,gamma));
    const unsigned alpha=format==F::RGBA16 ? (i*7)&65535 : format==F::RGB10 ? 65535 : (i&255)*257;
    assert(output[4*i+3]==alpha);
   }
  }
 }
}
'''
        with tempfile.TemporaryDirectory() as directory:
            source,binary=Path(directory)/'exact.cpp',Path(directory)/'exact'
            source.write_text(program)
            built=subprocess.run(['c++','-std=c++20','-O2','-Wall','-Wextra','-Werror',str(source),'-o',str(binary)],capture_output=True,text=True)
            self.assertEqual(built.returncode,0,built.stderr)
            run=subprocess.run([str(binary)],capture_output=True,text=True)
            self.assertEqual(run.returncode,0,run.stderr)

    def test_4k_capture_transfer_cost_is_bounded_by_input_codes(self):
        header=shipped_code('xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeScreenshot.h').replace('#pragma once','')
        counted=r'''
#include <cmath>
#include <cstddef>
size_t powers=0,rounds=0;
double CountedPow(double x,double y){++powers;return std::pow(x,y);}
long CountedRound(double x){++rounds;return std::lround(x);}
'''
        program=counted+header.replace('std::pow','CountedPow').replace('std::lround','CountedRound')+r'''
#include <array>
#include <cassert>
#include <vector>
int main(){
 const unsigned width=3840,height=2160;
 std::vector<uint8_t> input(size_t(width)*height*4,128);
 std::vector<uint16_t> output(size_t(width)*height*4);
 assert(DVBRIDGE::DecodeSDRScreenshot(input.data(),width,height,
     DVBRIDGE::SDRScreenshotFormat::RGBA8,8,false,2.4,output.data()));
 assert(powers<=2*256 && rounds<=256); // Shared transfer: no per-pixel transcendental work.
 assert(output[3]==32896);
}
'''
        with tempfile.TemporaryDirectory() as directory:
            source,binary=Path(directory)/'bounded.cpp',Path(directory)/'bounded'
            source.write_text(program)
            built=subprocess.run(['c++','-std=c++20','-O2',str(source),'-o',str(binary)],capture_output=True,text=True)
            self.assertEqual(built.returncode,0,built.stderr)
            run=subprocess.run([str(binary)],capture_output=True,text=True)
            self.assertEqual(run.returncode,0,run.stderr)

    def test_carrier_pairs_colours_orientation_and_input_unchanged(self):
        header = shipped_code('xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeScreenshot.h')
        self.assertTrue(header, 'Master screenshot decoder is missing')
        program = header + r'''
#include <array>
#include <cassert>
#include <cstring>
int main() {
  // Canonical limited-range YCC to PQ RGB, identity linear colour transform.
  const float decode[12]={1.16895f,0,1.68361f,-.91569f,
    1.16895f,-.18788f,-.65234f,.34746f,
    1.16895f,2.14807f,0,-1.147f};
  const float linear[9]={1,0,0,0,1,0,0,0,1};
  const auto pack=[](unsigned y,unsigned c,uint8_t* p) {
    p[0]=c>>4; p[1]=y>>4; p[2]=(y&15)|((c&15)<<4); p[3]=255;
  };
  uint8_t input[32]{};
  pack(256,2048,input); pack(256,2048,input+4);
  pack(3760,2048,input+8); pack(3760,2048,input+12);
  pack(1500,1000,input+16); pack(2000,3000,input+20);
  pack(2000,1000,input+24); pack(1500,3000,input+28);
  uint8_t original[32]; std::memcpy(original,input,sizeof input);
  uint16_t output[32]{};
  assert(DVBRIDGE::DecodeReferenceScreenshot(input,4,2,decode,linear,output));
  assert(!std::memcmp(input,original,sizeof input));
  for (int i=0;i<3;i++) {assert(output[i]<100); assert(output[8+i]>65000);}
  assert(output[3]==65535 && output[31]==65535);
  // Every pixel retains its own luma; chroma comes from the same horizontal pair.
  assert(output[16]>output[18]); assert(output[20]>output[16]);
  assert(output[24]>output[28]);
  assert(!DVBRIDGE::DecodeReferenceScreenshot(input,3,2,decode,linear,output));
  assert(!DVBRIDGE::DecodeReferenceScreenshot(nullptr,4,2,decode,linear,output));
  float identity[12]={1,0,0,0,0,1,0,0,0,0,1,0};
  pack(1000,1500,input); pack(2000,2500,input+4);
  assert(DVBRIDGE::DecodeReferenceScreenshot(input,2,1,identity,linear,output));
  assert(std::abs(int(output[0])-int(std::lround(1000.0/4096*65535)))<=1);
  assert(std::abs(int(output[1])-int(std::lround(1500.0/4096*65535)))<=1);
  assert(std::abs(int(output[2])-int(std::lround(2500.0/4096*65535)))<=1);
  assert(output[4]>output[0]);
}
'''
        with tempfile.TemporaryDirectory() as directory:
            source, binary = Path(directory)/'test.cpp', Path(directory)/'test'
            source.write_text(program)
            built=subprocess.run(['c++','-std=c++20','-O2',str(source),'-o',str(binary)],capture_output=True,text=True)
            self.assertEqual(built.returncode,0,built.stderr)
            result = subprocess.run([str(binary)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)


if __name__ == '__main__':
    unittest.main()
