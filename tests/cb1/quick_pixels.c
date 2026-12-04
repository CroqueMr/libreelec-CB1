/* SPDX-License-Identifier: MIT */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <EGL/egl.h>
#include <GLES3/gl31.h>
#include <libplacebo/opengl.h>
#include <libplacebo/dispatch.h>
#include <libplacebo/shaders/colorspace.h>
#include <libplacebo/shaders/sampling.h>
#include <libplacebo/cb1_processing.h>

enum {N=27};
static unsigned passes;
static void count(void *data,const struct pl_dispatch_info *info)
{ (void)data;(void)info; ++passes; }
static void log_line(void *priv,enum pl_log_level level,const char *line)
{ (void)priv;(void)level;fprintf(stderr,"%s\n",line); }
static pl_tex tex(pl_gpu gpu,const float *data)
{
    pl_fmt fmt=pl_find_fmt(gpu,PL_FMT_FLOAT,4,32,32,PL_FMT_CAP_SAMPLEABLE|PL_FMT_CAP_RENDERABLE);
    assert(fmt);
    pl_tex t=pl_tex_create(gpu,pl_tex_params(.w=N,.h=1,.format=fmt,.sampleable=true,.renderable=true,.initial_data=data));
    assert(t);return t;
}
static void read_tex(pl_gpu gpu,pl_tex t,float *data)
{
    GLuint fbo,id=pl_opengl_unwrap(gpu,t,NULL,NULL,NULL);
    assert(id);glGenFramebuffers(1,&fbo);glBindFramebuffer(GL_FRAMEBUFFER,fbo);
    glFramebufferTexture2D(GL_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_TEXTURE_2D,id,0);
    assert(glCheckFramebufferStatus(GL_FRAMEBUFFER)==GL_FRAMEBUFFER_COMPLETE);
    glReadPixels(0,0,N,1,GL_RGBA,GL_FLOAT,data);assert(glGetError()==GL_NO_ERROR);
    glBindFramebuffer(GL_FRAMEBUFFER,0);glDeleteFramebuffers(1,&fbo);
}
static const float levels[N]={-.1f,0.f,0.000001f,.00005f,.0002f,.001f,.005f,.01f,.02f,.05f,.1f,.12499f,.125f,.12501f,.25f,.5f,.75f,1.f,1.25f,.0999f,.10002f,.10018f,.3998f,.4f,.40002f,.40018f,.8f};
static void render_case(pl_gpu gpu,pl_dispatch dp,pl_shader_obj *state,pl_tex out,
                        struct pl_cb1_processing *p,float peak,const char *label,float tolerance)
{
    const float norm=peak/PL_COLOR_SDR_WHITE;
    float data[4*N],actual[4*N],maxerr=0,maxpq=0;
    for (unsigned i=0;i<N;i++) {
        for(unsigned c=0;c<3;c++)data[i*4+c]=levels[i]*norm;
        data[i*4+3]=1;
    }
    pl_tex in=tex(gpu,data);
    passes=0;
    pl_dispatch_reset_frame(dp);
    pl_shader sh=pl_dispatch_begin(dp);
    assert(pl_shader_sample_nearest(sh,pl_sample_src(.tex=in)));
    assert(pl_shader_cb1_apply_processing(sh,state,p,pl_raw_primaries_get(PL_COLOR_PRIM_BT_709),peak));
    assert(pl_dispatch_finish(dp,pl_dispatch_params(.shader=&sh,.target=out)));
    read_tex(gpu,out,actual);
    const pl_matrix3x3 xyz=pl_get_rgb2xyz_matrix(pl_raw_primaries_get(PL_COLOR_PRIM_BT_709));
    for(unsigned i=0;i<N;i++) {
        const float y=pl_cb1_processing_luma_active(p)?pl_cb1_processing_luma(p,pl_cb1_unit(levels[i])):levels[i];
        float rgb[3]={y,y,y};
        pl_cb1_processing_color(p,rgb,xyz.m[1]);
        for(unsigned c=0;c<3;c++) {
            const float expected=pl_cb1_processing_calibration(p,c,rgb[c]);
            const float err=fabsf(actual[i*4+c]/norm-expected);
            if(err>tolerance)fprintf(stderr,"%s peak %.0f x=%.8f c%u expected %.8f actual %.8f error %.8f\n",label,peak,levels[i],c,expected,actual[i*4+c]/norm,err);
            assert(err<=tolerance);
            maxerr=fmaxf(maxerr,err);
            if (p->quick.domain_nits==10000 && levels[i]>=0 && levels[i]<=1) {
                const float pq=pl_hdr_rescale(PL_HDR_NITS,PL_HDR_PQ,expected*peak);
                const float aq=pl_hdr_rescale(PL_HDR_NITS,PL_HDR_PQ,actual[i*4+c]/norm*peak);
                maxpq=fmaxf(maxpq,fabsf(pq-aq)*1023);
                assert(fabsf(pq-aq)*1023<1);
            }
        }
        assert(actual[i*4+3]==1);
    }
    assert(passes==1);
    printf("%-28s peak=%4.0f max error %.8f PQ10 %.4f codes passes=%u\n",label,peak,maxerr,maxpq,passes);
    pl_tex_destroy(gpu,&in);
}
int main(void)
{
    EGLDisplay d=eglGetDisplay(EGL_DEFAULT_DISPLAY);assert(eglInitialize(d,NULL,NULL)&&eglBindAPI(EGL_OPENGL_ES_API));
    EGLConfig config;EGLint n;
    const EGLint attr[]={EGL_SURFACE_TYPE,EGL_PBUFFER_BIT,EGL_RENDERABLE_TYPE,0x40,EGL_NONE};
    const EGLint sa[]={EGL_WIDTH,1,EGL_HEIGHT,1,EGL_NONE},ca[]={EGL_CONTEXT_CLIENT_VERSION,3,EGL_NONE};
    assert(eglChooseConfig(d,attr,&config,1,&n)&&n);
    EGLSurface surf=eglCreatePbufferSurface(d,config,sa);EGLContext ctx=eglCreateContext(d,config,EGL_NO_CONTEXT,ca);
    assert(eglMakeCurrent(d,surf,surf,ctx));
    pl_log log=pl_log_create(PL_API_VER,pl_log_params(.log_cb=log_line,.log_level=PL_LOG_ERR));
    pl_opengl gl=pl_opengl_create(log,pl_opengl_params(.get_proc_addr=(pl_voidfunc_t (*)(const char*))eglGetProcAddress,
        .egl_display=d,.egl_context=ctx,.allow_software=true));assert(gl);
    printf("GPU: %s\n",glGetString(GL_RENDERER));
    pl_gpu gpu=gl->gpu;pl_dispatch dp=pl_dispatch_create(log,gpu);pl_dispatch_callback(dp,NULL,count);
    pl_shader_obj state=NULL;pl_tex out=tex(gpu,NULL);
    struct pl_cb1_processing p={0};
    render_case(gpu,dp,&state,out,&p,203,"raw",.000003f);
    p.profile_id=1;p.profile_revision=1;
    p.mask=PL_CB1_TWEAK_BIT(PL_CB1_TWEAK_RED_GAIN)|PL_CB1_TWEAK_BIT(PL_CB1_TWEAK_GREEN_GAIN)|PL_CB1_TWEAK_BIT(PL_CB1_TWEAK_RED_OFFSET)|
           PL_CB1_TWEAK_BIT(PL_CB1_TWEAK_GREEN_OFFSET)|PL_CB1_TWEAK_BIT(PL_CB1_TWEAK_BLUE_OFFSET)|
           PL_CB1_TWEAK_BIT(PL_CB1_TWEAK_GAMMA);
    p.values[PL_CB1_TWEAK_RED_GAIN]=2;p.values[PL_CB1_TWEAK_GREEN_GAIN]=.5f;p.values[PL_CB1_TWEAK_RED_OFFSET]=-.25f;
    p.values[PL_CB1_TWEAK_GREEN_OFFSET]=-.125f;p.values[PL_CB1_TWEAK_BLUE_OFFSET]=.01f;p.values[PL_CB1_TWEAK_GAMMA]=2;
    render_case(gpu,dp,&state,out,&p,203,"calibration cutoff SDR",.00001f);
    render_case(gpu,dp,&state,out,&p,1000,"calibration cutoff HDR",.00006f);
    // A calibration-only frame must not allocate a correction LUT/cache object.
    assert(!state);
    p.mask=0;p.quick=(struct pl_cb1_quick_tone){.black_nits=.01f,.white_nits=203,.peak_nits=1000,
        .shadow_end_nits=80,.shadow_strength=.75f,.highlight_start_nits=500,.highlight_strength=1.f,.domain_nits=1000};
    render_case(gpu,dp,&state,out,&p,1000,"quick HDR",.00003f);
    p.quick.domain_nits=10000;
    render_case(gpu,dp,&state,out,&p,10000,"authored 1000 PQ domain",.0002f);
    p.quick.peak_nits=4000;p.quick.highlight_start_nits=2000;
    render_case(gpu,dp,&state,out,&p,10000,"authored 4000 PQ domain",.0002f);
    p.quick.peak_nits=1000;p.quick.highlight_start_nits=500;p.quick.domain_nits=1000;
    // A peak mismatch must decline before attaching any processing to a frame.
    float black_pixels[4*N]={0};
    pl_tex reject_source=tex(gpu,black_pixels);
    pl_shader reject=pl_dispatch_begin(dp);
    assert(pl_shader_sample_nearest(reject,pl_sample_src(.tex=reject_source)));
    assert(!pl_shader_cb1_apply_processing(reject,&state,&p,pl_raw_primaries_get(PL_COLOR_PRIM_BT_709),4000));
    pl_dispatch_abort(dp,&reject);pl_tex_destroy(gpu,&reject_source);
    p.quick.shadow_strength=-.75f;
    render_case(gpu,dp,&state,out,&p,1000,"quick update same identity",.00003f);
    p.mask=PL_CB1_TWEAK_BIT(PL_CB1_TWEAK_EXPOSURE);p.values[PL_CB1_TWEAK_EXPOSURE]=.5f;
    render_case(gpu,dp,&state,out,&p,1000,"quick + fine HDR",.00010f);
    p.mask=0;p.quick=(struct pl_cb1_quick_tone){.black_nits=.01f,.white_nits=203,.peak_nits=203,
        .shadow_end_nits=60,.shadow_strength=.75f,.highlight_start_nits=203,.domain_nits=203};
    render_case(gpu,dp,&state,out,&p,203,"quick SDR",.00003f);
    p.quick.shadow_strength=0;
    render_case(gpu,dp,&state,out,&p,203,"neutral anchors",.000003f);
    // Small imported grid with a narrow range and exactly preserved RGB samples.
    const float lut[]={0.f,1.f,0.f, .4f,.2f,.8f, 1.f,0.f,1.f};
    p.quick=(struct pl_cb1_quick_tone){0};p.lut=lut;p.lut_count=3;
    for(unsigned c=0;c<3;c++){p.lut_min[c]=.12499f;p.lut_max[c]=.12501f;}
    ++p.profile_revision;
    render_case(gpu,dp,&state,out,&p,203,"import exact narrow grid",.00005f);
    ++p.profile_revision;p.mask=PL_CB1_TWEAK_BIT(PL_CB1_TWEAK_RED_GAIN);
    p.values[PL_CB1_TWEAK_RED_GAIN]=2;
    render_case(gpu,dp,&state,out,&p,203,"import + calibration",.00005f);
    p.quick=(struct pl_cb1_quick_tone){.white_nits=203,.peak_nits=1000,.domain_nits=1000,
        .range_count=2,.ranges={{2,5,8,.35f},{3,6,9,-.2f}}};
    p.mask|=PL_CB1_TWEAK_BIT(PL_CB1_TWEAK_EXPOSURE)|PL_CB1_TWEAK_BIT(PL_CB1_TWEAK_TEMPERATURE);
    p.values[PL_CB1_TWEAK_EXPOSURE]=.15f;p.values[PL_CB1_TWEAK_TEMPERATURE]=.4f;
    for(unsigned c=0;c<3;c++){p.lut_min[c]=0;p.lut_max[c]=1;}
    render_case(gpu,dp,&state,out,&p,1000,"two bands + color/cal/LUT",.0001f);
    p.quick.range_count=0;
    render_case(gpu,dp,&state,out,&p,1000,"color/cal/LUT after bypass",.0001f);
    p=(struct pl_cb1_processing){.quick={.white_nits=100,.peak_nits=100,.domain_nits=100,
        .range_count=1,.ranges={{5,0,0,1,.02f,PL_CB1_TONAL_SHADOW_LIFT}}}};
    render_case(gpu,dp,&state,out,&p,100,"shadow lift including black",.0001f);
    p.quick.peak_rolloff_start_nits=85;
    p.quick.range_count=2;
    p.quick.ranges[1]=(struct pl_cb1_tonal_range){0,0,0,20,0,PL_CB1_TONAL_OFFSET};
    render_case(gpu,dp,&state,out,&p,100,"limiter after offset",.0001f);
    p.mask=PL_CB1_TWEAK_BIT(PL_CB1_TWEAK_EXPOSURE);
    p.values[PL_CB1_TWEAK_EXPOSURE]=1;
    render_case(gpu,dp,&state,out,&p,100,"limiter after exposure",.0001f);
    p=(struct pl_cb1_processing){0};
    render_case(gpu,dp,&state,out,&p,203,"raw after profile",.000003f);
    pl_shader_obj_destroy(&state);pl_tex_destroy(gpu,&out);pl_dispatch_destroy(&dp);pl_opengl_destroy(&gl);pl_log_destroy(&log);
    eglMakeCurrent(d,EGL_NO_SURFACE,EGL_NO_SURFACE,EGL_NO_CONTEXT);eglDestroyContext(d,ctx);eglDestroySurface(d,surf);eglTerminate(d);
    puts("PASS Advanced GLES dispatch + exact analytic calibration + scalar LUT + raw bypass");
}
