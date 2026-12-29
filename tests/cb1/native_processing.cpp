/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "cores/VideoPlayer/VideoRenderers/NativeToneCurve.h"
#include <EGL/egl.h>
#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <fstream>
#include <filesystem>
#include <iostream>
#include <iterator>
#include <string>

using Domain = Shaders::GLES::NativeCurveDomain;
using RGB = std::array<float,3>;

static GLuint Compile(GLenum type, const std::string& source)
{
  GLuint shader=glCreateShader(type);
  const char* src=source.c_str();
  glShaderSource(shader,1,&src,nullptr);
  glCompileShader(shader);
  GLint ok;
  glGetShaderiv(shader,GL_COMPILE_STATUS,&ok);
  if (!ok)
  {
    char log[4096];
    glGetShaderInfoLog(shader,sizeof(log),nullptr,log);
    std::cerr << log << '\n' << source << '\n';
    std::abort();
  }
  return shader;
}

static GLuint Program(const std::string& body,Domain domain)
{
  // The numeric probe reads RGBA32F. GLES 100 gl_FragColor may round to
  // mediump before the readback. LinkFullVideoShader tests the production source.
  std::string source="#version 300 es\nprecision highp float;\nout highp vec4 resultColor;\n#define CB1_NATIVE_PROCESSING\n";
  if (domain==Domain::Pq2020) source+="#define CB1_NATIVE_PQ\n";
  if (domain==Domain::Hlg2020) source+="#define CB1_NATIVE_HLG\n";
  source+=PL_CB1_COLOR_GLSL PL_CB1_CALIBRATION_GLSL;
  source+=body;
  source+="\nuniform highp vec3 inputRgb; uniform float directInput;\nvoid main(){ resultColor=directInput>0.5?vec4(cb1NativeProfile(inputRgb*cb1Peaks.x)/cb1Peaks.x,1.):cb1NativeCorrect(vec4(inputRgb,1.),cb1Range); }\n";
  const GLuint vs=Compile(GL_VERTEX_SHADER,"#version 300 es\nin vec2 position; void main(){gl_Position=vec4(position,0.,1.);}");
  const GLuint fs=Compile(GL_FRAGMENT_SHADER,source);
  GLuint program=glCreateProgram();
  glAttachShader(program,vs);glAttachShader(program,fs);
  glBindAttribLocation(program,0,"position");glLinkProgram(program);
  GLint ok;glGetProgramiv(program,GL_LINK_STATUS,&ok);
  assert(ok);
  glDeleteShader(vs);glDeleteShader(fs);
  return program;
}

static void LinkFullVideoShader(const std::string& nativeBody,const std::string& yuvSource,
                                Domain domain,const pl_cb1_luminance_curve& curve)
{
  auto fragment=yuvSource;
  const auto version=fragment.find("#version 100");
  assert(version!=std::string::npos);
  const auto line=fragment.find('\n',version);
  std::string prefix="#define XBMC_NV12_RRG\n#define CB1_NATIVE_CURVE\n#define CB1_NATIVE_PROCESSING\nprecision highp float;\n";
  if (domain==Domain::Pq2020) prefix+="#define CB1_NATIVE_PQ\n";
  if (domain==Domain::Hlg2020) prefix+="#define CB1_NATIVE_HLG\n";
  fragment.insert(line+1,prefix+PL_CB1_COLOR_GLSL PL_CB1_CALIBRATION_GLSL);
  const auto main=fragment.find("void main()");
  assert(main!=std::string::npos);
  fragment.insert(main,nativeBody);
  const auto vs=Compile(GL_VERTEX_SHADER,"#version 100\nattribute vec2 pos; varying vec2 m_cordY,m_cordU,m_cordV;"
      "void main(){m_cordY=m_cordU=m_cordV=pos*.5+.5;gl_Position=vec4(pos,0.,1.);}");
  const auto fs=Compile(GL_FRAGMENT_SHADER,fragment);
  GLuint program=glCreateProgram();
  glAttachShader(program,vs);glAttachShader(program,fs);glLinkProgram(program);
  GLint ok;glGetProgramiv(program,GL_LINK_STATUS,&ok);assert(ok);
  NativeToneCurve native;
  assert(native.Prepare(domain,curve)&&native.Link(program));
  glDeleteProgram(program);glDeleteShader(vs);glDeleteShader(fs);
}
static RGB Weights(Domain domain)
{
  const auto matrix=pl_get_rgb2xyz_matrix(pl_raw_primaries_get(
    domain==Domain::Sdr709?PL_COLOR_PRIM_BT_709:PL_COLOR_PRIM_BT_2020));
  return {matrix.m[1][0],matrix.m[1][1],matrix.m[1][2]};
}

static RGB Encode(RGB rgb,Domain domain)
{
  const auto w=Weights(domain);
  const float y=pl_cb1_dot(rgb.data(),w.data());
  for (float& v:rgb)
  {
    if (domain==Domain::Sdr709) v=std::pow(v,1.f/2.4f);
    else if (domain==Domain::Pq2020) v=pl_hdr_rescale(PL_HDR_NITS,PL_HDR_PQ,v*10000);
    else
    {
      const float scene=y>0?12*v*std::pow(y,-1.f/6.f):0;
      v=scene<=1?0.5f*std::sqrt(scene):0.17883277f*std::log(scene-0.28466892f)+0.55991073f;
    }
  }
  return rgb;
}

static RGB ExpectedLinear(RGB rgb,Domain domain,const pl_cb1_processing& p)
{
  const auto weights=Weights(domain);
  const bool luma=pl_cb1_processing_luma_active(&p);
  const bool colour=pl_cb1_processing_scalar_stage_active(&p,PL_CB1_COLOR_MASK);
  if (luma || colour)
  {
    const float y=pl_cb1_unit(pl_cb1_dot(rgb.data(),weights.data()));
    float chroma[3], bound=1;
    for (unsigned i=0;i<3;i++)
    {
      chroma[i]=rgb[i]-y;
      bound=std::max(bound,std::max(chroma[i]/std::max(1-y,1e-10f),-chroma[i]/std::max(y,1e-10f)));
    }
    for (unsigned i=0;i<3;i++) rgb[i]=y+chroma[i]/bound;
    if (luma)
    {
      const float mapped=pl_cb1_processing_luma(&p,y);
      bound=1;
      for (unsigned i=0;i<3;i++)
      {
        chroma[i]=y>0?(rgb[i]-y)*mapped/y:0;
        bound=std::max(bound,std::max(chroma[i]/std::max(1-mapped,1e-10f),-chroma[i]/std::max(mapped,1e-10f)));
      }
      for (unsigned i=0;i<3;i++) rgb[i]=mapped+chroma[i]/bound;
    }
  }
  pl_cb1_processing_color(&p,rgb.data(),weights.data());
  pl_cb1_processing_calibrate(&p,rgb.data());
  return rgb;
}

static void Set(pl_cb1_processing& p,pl_cb1_tweak id,float value)
{
  p.mask|=PL_CB1_TWEAK_BIT(id);
  p.values[id]=value;
}

static void VerifyPrepared(const std::string& source,Domain domain,const pl_cb1_processing& p,
                           NativeToneCurve& native,RGB linear,bool limited,float tolerance,bool direct)
{
  assert(!native.Neutral());
  GLuint program=Program(source,domain);
  assert(native.Link(program,limited));
  const float span=limited?876.f/1023.f:1, offset=limited?64.f/1023.f:0;
  RGB rgb=direct?linear:Encode(linear,domain);
  RGB expected=ExpectedLinear(linear,domain,p);
  if (!direct) expected=Encode(expected,domain);
  else assert(!limited);
  for (float& v:rgb) v=offset+span*v;
  for (float& v:expected) v=offset+span*v;
  glUseProgram(program);native.Bind(); assert(glGetError()==GL_NO_ERROR);
  glUniform3fv(glGetUniformLocation(program,"inputRgb"),1,rgb.data());
  glUniform1f(glGetUniformLocation(program,"directInput"),direct?1.f:0.f);
  glDrawArrays(GL_TRIANGLES,0,3); auto err=glGetError(); if(err) std::cerr<<"draw GL error "<<std::hex<<err<<std::endl; assert(!err);
  float rgba[4];
  glReadPixels(0,0,1,1,GL_RGBA,GL_FLOAT,rgba);
  assert(glGetError()==GL_NO_ERROR);
  for (unsigned i=0;i<3;i++)
  {
    if (std::abs(rgba[i]-expected[i])>=tolerance)
      std::cerr<<"native mismatch: "<<rgba[i]<<" vs "<<expected[i]<<'\n';
    assert(std::abs(rgba[i]-expected[i])<tolerance);
  }
  assert(rgba[3]==1);
  native.Unbind();
  glUseProgram(0); glDeleteProgram(program);
}

static void Verify(const std::string& source,Domain domain,const pl_cb1_luminance_curve& curve,
                   RGB linear,bool limited,float tolerance,bool direct=false)
{
  NativeToneCurve native;
  assert(native.Prepare(domain,curve));
  VerifyPrepared(source,domain,*curve.processing,native,linear,limited,tolerance,direct);
}
int main(int argc,char** argv)
{
  assert(argc==2);
  std::ifstream file(argv[1]);
  assert(file);
  const std::string source{std::istreambuf_iterator<char>(file),{}};
  std::ifstream yuv(std::filesystem::path(argv[1]).parent_path()/"gles_yuv2rgb_basic.frag");
  assert(yuv);
  const std::string yuvSource{std::istreambuf_iterator<char>(yuv),{}};
  EGLDisplay display=eglGetDisplay(EGL_DEFAULT_DISPLAY);
  EGLint major,minor;
  assert(eglInitialize(display,&major,&minor));
  assert(eglBindAPI(EGL_OPENGL_ES_API));
  const EGLint attrs[]={EGL_SURFACE_TYPE,EGL_PBUFFER_BIT,EGL_RENDERABLE_TYPE,EGL_OPENGL_ES3_BIT,
                         EGL_RED_SIZE,8,EGL_GREEN_SIZE,8,EGL_BLUE_SIZE,8,EGL_NONE};
  EGLConfig config;EGLint count;
  assert(eglChooseConfig(display,attrs,&config,1,&count)&&count);
  const EGLint ca[]={EGL_CONTEXT_CLIENT_VERSION,3,EGL_NONE};
  EGLContext context=eglCreateContext(display,config,EGL_NO_CONTEXT,ca);
  const EGLint pa[]={EGL_WIDTH,1,EGL_HEIGHT,1,EGL_NONE};
  EGLSurface surface=eglCreatePbufferSurface(display,config,pa);
  assert(context!=EGL_NO_CONTEXT&&surface!=EGL_NO_SURFACE&&eglMakeCurrent(display,surface,surface,context));
  GLuint fbo,target,vbo;
  glGenTextures(1,&target);glBindTexture(GL_TEXTURE_2D,target);
  glTexStorage2D(GL_TEXTURE_2D,1,GL_RGBA32F,1,1);
  glGenFramebuffers(1,&fbo);glBindFramebuffer(GL_FRAMEBUFFER,fbo);
  glFramebufferTexture2D(GL_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_TEXTURE_2D,target,0);
  assert(glCheckFramebufferStatus(GL_FRAMEBUFFER)==GL_FRAMEBUFFER_COMPLETE);
  const float vertices[]={-1,-1,3,-1,-1,3};
  glGenBuffers(1,&vbo);glBindBuffer(GL_ARRAY_BUFFER,vbo);
  glBufferData(GL_ARRAY_BUFFER,sizeof(vertices),vertices,GL_STATIC_DRAW);
  glVertexAttribPointer(0,2,GL_FLOAT,GL_FALSE,0,nullptr);glEnableVertexAttribArray(0);
  glViewport(0,0,1,1);
  pl_cb1_processing p{};
  // Sample the real native GPU LUT while two pictures share the same reading.
  // The analytical reference stays fixed, but the applied expansion must move.
  {
    pl_cb1_adaptive_curve transition{};
    pl_cb1_luminance_curve profile{};
    profile.processing=&p;
    pl_cb1_hdr_mapping base{};
    base.mode=PL_CB1_BASE_DYNAMIC_ADAPTIVE_HDR;
    base.target_peak=2000;
    base.dynamic.fallback_peak=1000;
    base.dynamic.strength=1;
    pl_cb1_adaptive_advance(&transition,base,0);
    base.source_peak=1000;
    const GLuint program=Program(source,Domain::Pq2020);
    float previous=300;
    for(unsigned frame=1;frame<=3;frame++){
      assert(pl_cb1_adaptive_advance(&transition,base,frame/24.));
      profile.adaptive=&transition;
      NativeToneCurve native;
      assert(native.Prepare(Domain::Pq2020,profile,base));
      assert(native.Link(program,false));
      glUseProgram(program);
      native.Bind();
      glUniform3f(glGetUniformLocation(program,"inputRgb"),.03f,.03f,.03f);
      glUniform1f(glGetUniformLocation(program,"directInput"),1.f);
      glDrawArrays(GL_TRIANGLES,0,3);
      float rgba[4];
      glReadPixels(0,0,1,1,GL_RGBA,GL_FLOAT,rgba);
      assert(glGetError()==GL_NO_ERROR);
      for(int c=0;c<3;c++){
        const float actual=rgba[c]*10000;
        assert(actual>previous);
        assert(std::abs(actual-pl_cb1_adaptive_sample(&transition,300))<.01f);
      }
      previous=rgba[0]*10000;
      native.Unbind();
    }
    glUseProgram(0);
    glDeleteProgram(program);
  }
  Set(p,PL_CB1_TWEAK_EXPOSURE,-0.7f);
  Set(p,PL_CB1_TWEAK_SATURATION,0.5f);
  Set(p,PL_CB1_TWEAK_TEMPERATURE,0.3f);
  Set(p,PL_CB1_TWEAK_RED_GAIN,0.8f);
  Set(p,PL_CB1_TWEAK_BLACK_LEVEL,0.01f);
  pl_cb1_luminance_curve curve{};curve.processing=&p;
  for (auto domain:{Domain::Sdr709,Domain::Pq2020,Domain::Hlg2020}) {
    LinkFullVideoShader(source,yuvSource,domain,curve);
    for (bool limited:{false,true}) Verify(source,domain,curve,{.1f,.25f,.6f},limited,.002f);
  }
  // Identity authored curve must not hide a non-neutral post-stage.
  curve.count=2;curve.source[1]=curve.output[1]=100;
  Verify(source,Domain::Sdr709,curve,{.1f,.25f,.6f},false,.002f);
  curve.count=0;
  p={};
  // High frequency LUT sampled in its exact narrow domain (not baked into scalar LUT).
  const float lut[]={0,0,0, 1,0.2f,1, 0,1,0};
  p.lut_count=3;p.lut=lut;
  for (unsigned i=0;i<3;i++) {p.lut_min[i]=.4901f;p.lut_max[i]=.4902f;}
  Verify(source,Domain::Sdr709,curve,{.49015f,.49015f,.49015f},false,.03f);
  Verify(source,Domain::Sdr709,curve,{.49015f,.49015f,.49015f},false,.002f,true);
  p={};
  // Principal Mapping is defined by libplacebo's IPT mapper, not native luma gain.
  // Refuse either mode at this boundary even if a caller bypasses circuit admission.
  NativeToneCurve invalid;
  for (auto domain:{Domain::Sdr709,Domain::Pq2020,Domain::Hlg2020}) {
    for (float mode:{1.f,2.f}) {
      Set(p,PL_CB1_TWEAK_MAPPING,mode);
      assert(!invalid.Prepare(domain,curve));
    }
  }
  p={};
  Set(p,PL_CB1_TWEAK_PIVOT,0.4f);
  NativeToneCurve neutral;
  assert(neutral.Prepare(Domain::Sdr709,curve)&&neutral.Neutral());
  // Pure color is active, but does not allocate any correction texture.
  p={}; Set(p,PL_CB1_TWEAK_SATURATION,0.5f);
  NativeToneCurve colorOnly;
  assert(colorOnly.Prepare(Domain::Sdr709,curve)&&!colorOnly.Neutral());
  colorOnly.Bind();
  for (unsigned unit=5;unit<=7;unit++) {
    glActiveTexture(GL_TEXTURE0+unit); GLint texture;
    glGetIntegerv(GL_TEXTURE_BINDING_2D,&texture); assert(!texture);
  }
  glActiveTexture(GL_TEXTURE0);
  // Calibration only is analytical: it must not allocate a correction texture.
  p={};
  Set(p,PL_CB1_TWEAK_RED_GAIN,1.1f);
  Set(p,PL_CB1_TWEAK_RED_OFFSET,-.02f);
  Set(p,PL_CB1_TWEAK_GAMMA,2.f);
  NativeToneCurve calOnly;
  assert(calOnly.Prepare(Domain::Sdr709,curve)&&!calOnly.Neutral());
  calOnly.Bind();
  for (unsigned unit=5;unit<=7;unit++) {
    glActiveTexture(GL_TEXTURE0+unit); GLint texture;
    glGetIntegerv(GL_TEXTURE_BINDING_2D,&texture); assert(!texture);
  }
  glActiveTexture(GL_TEXTURE0);
  calOnly.Unbind();
  // Exact zero just below the clamp boundary; the old interpolated table
  // could lift the channel through a positive adjacent LUT sample.
  // Independently verify the canonical clamp/power order on all domains,
  // including a negative offset and a narrow imported LUT *after* calibration.
  for (auto domain:{Domain::Sdr709,Domain::Pq2020,Domain::Hlg2020}) {
    Verify(source,domain,curve,{.02f/1.1f-.000001f,.1f,.5f},false,1e-6f,true);
    for (bool limited:{false,true})
      Verify(source,domain,curve,{.023f,.1f,.5f},limited,.001f);
  }
  p={};
  Set(p,PL_CB1_TWEAK_RED_GAIN,4.f); Set(p,PL_CB1_TWEAK_RED_OFFSET,-.25f);
  Set(p,PL_CB1_TWEAK_GREEN_GAIN,.25f); Set(p,PL_CB1_TWEAK_GREEN_OFFSET,.25f);
  Set(p,PL_CB1_TWEAK_BLUE_GAIN,2.f); Set(p,PL_CB1_TWEAK_BLUE_OFFSET,-.1f);
  Set(p,PL_CB1_TWEAK_WHITE_LEVEL,1.5f); Set(p,PL_CB1_TWEAK_BLACK_LEVEL,-.1f);
  for (float gamma:{.5f,1.f,2.f}) {
    Set(p,PL_CB1_TWEAK_GAMMA,gamma);
    for (RGB pixel: {RGB{0,0,0},RGB{.07f,.2f,1},RGB{.6f,.03f,.98f}})
      Verify(source,Domain::Pq2020,curve,pixel,false,2e-6f,true);
  }
  p={};
  for (unsigned i=0;i<3;i++) Set(p,static_cast<pl_cb1_tweak>(PL_CB1_TWEAK_RED_OFFSET+i),.0001f);
  p.lut_count=3; p.lut=lut;
  for (unsigned i=0;i<3;i++) {p.lut_min[i]=.4901f;p.lut_max[i]=.4902f;}
  Verify(source,Domain::Sdr709,curve,{.49005f,.49005f,.49005f},false,.002f,true);
  // Quick-only profiles must allocate a luminance LUT, not require authored
  // points or scalar calibration. Inactive controls leave the raw path intact.
  for (auto domain:{Domain::Sdr709,Domain::Pq2020,Domain::Hlg2020}) {
    const float peak=domain==Domain::Sdr709?100.f:domain==Domain::Pq2020?10000.f:1000.f;
    const float white=std::min(203.f,peak);
    p={};
    p.quick={0,white,peak,.25f*white,.65f,.5f*(white+peak),peak>white?.5f:0.f,peak,0,{},0};
    NativeToneCurve quickOnly(42);
    assert(quickOnly.Prepare(domain,curve)&&!quickOnly.Neutral());
    quickOnly.Bind();
    for (unsigned unit=5;unit<=7;unit++) {
      glActiveTexture(GL_TEXTURE0+unit); GLint texture;
      glGetIntegerv(GL_TEXTURE_BINDING_2D,&texture); assert(bool(texture)==(unit==6));
    }
    glActiveTexture(GL_TEXTURE0);quickOnly.Unbind();
    const RGB shadow{.125f*white/peak,.125f*white/peak,.125f*white/peak};
    assert(pl_cb1_processing_luma(&p,shadow[0])>shadow[0]);
    VerifyPrepared(source,domain,p,quickOnly,shadow,false,5e-5f,true);
    Verify(source,domain,curve,shadow,false,.001f);
    const RGB mid{white/peak,white/peak,white/peak};
    VerifyPrepared(source,domain,p,quickOnly,mid,false,5e-5f,true);
    const RGB highlights{.9f,.8f,.85f};
    VerifyPrepared(source,domain,p,quickOnly,highlights,false,5e-5f,true);
    // Failed rebuild cannot mutate or replace the current resources.
    auto accepted=p;p.quick.domain_nits=peak+1;
    assert(!quickOnly.Prepare(domain,curve));
    assert(quickOnly.ResourceRevision()==42&&!quickOnly.Neutral());
    VerifyPrepared(source,domain,accepted,quickOnly,shadow,false,5e-5f,true);
    // Quick and ordinary fine/color/calibration controls use one shader. A
    // negative toe setting must stay effective without any authored curve.
    p=accepted;p.quick.shadow_strength=-.45f;
    assert(pl_cb1_processing_luma(&p,shadow[0])<shadow[0]);
    Verify(source,domain,curve,shadow,false,5e-5f,true);
    Set(p,PL_CB1_TWEAK_EXPOSURE,.25f);
    Set(p,PL_CB1_TWEAK_SATURATION,.95f);
    Set(p,PL_CB1_TWEAK_GAMMA,1.05f);
    Verify(source,domain,curve,highlights,false,.001f);
    Verify(source,domain,curve,shadow,false,.001f);
    p=accepted;
    p.quick.shadow_strength=0;p.quick.highlight_strength=0;
    assert(quickOnly.Prepare(domain,curve)&&quickOnly.Neutral());
    // Apply the original profile stages around the two-band luma correction.
    p.quick.range_count=2;
    const float center=std::log2(.2f*peak);
    p.quick.ranges[0]={center-3,center,center+2,.35f,0,PL_CB1_TONAL_BAND};
    p.quick.ranges[1]={center-2,center+.5f,center+2.25f,-.2f,0,PL_CB1_TONAL_BAND};
    Set(p,PL_CB1_TWEAK_EXPOSURE,.15f);
    Set(p,PL_CB1_TWEAK_SATURATION,.8f);
    Set(p,PL_CB1_TWEAK_RED_GAIN,1.12f);
    p.lut_count=3;p.lut=lut;
    for (unsigned c=0;c<3;c++) p.lut_max[c]=1;
    const RGB saturated{.05f,.24f,.56f};
    const auto corrected=ExpectedLinear(saturated,domain,p);
    Verify(source,domain,curve,saturated,false,.0002f,true);
    p.quick.range_count=0;
    const auto baseline=ExpectedLinear(saturated,domain,p);
    assert(std::abs(corrected[0]-baseline[0])>.001f);
    Verify(source,domain,curve,saturated,false,.0002f,true);
  }
  // Domain changes can delete the previous shader while it is still bound.
  // Linking the new resources must not try to restore a deleted GL program.
  const GLuint stale=Program(source,Domain::Sdr709);
  glUseProgram(stale);glDeleteProgram(stale);
  const GLuint replacement=Program(source,Domain::Pq2020);
  assert(colorOnly.Link(replacement));
  assert(glGetError()==GL_NO_ERROR);
  glUseProgram(0);glDeleteProgram(replacement);
  glDeleteBuffers(1,&vbo);glDeleteFramebuffers(1,&fbo);glDeleteTextures(1,&target);
  eglMakeCurrent(display,EGL_NO_SURFACE,EGL_NO_SURFACE,EGL_NO_CONTEXT);
  eglDestroySurface(display,surface);eglDestroyContext(display,context);eglTerminate(display);
  std::cout<<"Native one-pass processing: SDR/PQ/HLG, full/limited, point-free, identity+active, analytic calibration/cutoff, Quick luminance, exact LUT, principal refusal, neutral: OK\n";
}
