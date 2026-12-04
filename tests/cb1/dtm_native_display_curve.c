/* SPDX-License-Identifier: GPL-2.0-or-later */
#define _GNU_SOURCE
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <EGL/egl.h>
#include <GLES3/gl3.h>
#include <GLES2/gl2ext.h>
#include <libplacebo/opengl.h>
#include <libplacebo/shaders/colorspace.h>
#include <libplacebo/tone_mapping.h>

static GLuint compile(GLenum kind, const char *source)
{
    GLuint shader=glCreateShader(kind);
    glShaderSource(shader,1,&source,NULL);
    glCompileShader(shader);
    GLint ok;glGetShaderiv(shader,GL_COMPILE_STATUS,&ok);
    if(!ok){char error[2048];glGetShaderInfoLog(shader,sizeof(error),NULL,error);fprintf(stderr,"%s\n%s\n",error,source);exit(2);}
    return shader;
}

static char *read_source(const char *path)
{
    FILE *f=fopen(path,"rb");assert(f);
    assert(fseek(f,0,SEEK_END)==0);long n=ftell(f);assert(n>0);rewind(f);
    char *s=malloc((size_t)n+1);assert(s && fread(s,1,n,f)==(size_t)n);s[n]=0;fclose(f);return s;
}

static const char *base_shader, *curve_shader;

// Compare the public CPU gain table to the actual R32F texture produced by
// the public shader API, before using it in the native Kodi fragment.
static GLuint make_lut(pl_gpu gpu, const struct pl_cb1_luminance_curve *curve,
                       const struct pl_tone_map_params *tone, enum pl_color_primaries prim,
                       bool neutral)
{
    float gain[PL_CB1_DISPLAY_LUT_ENTRIES];
    assert(pl_cb1_display_curve_lut(gain, 4095, curve, tone) == PL_CB1_DISPLAY_LUT_INVALID);
    const enum pl_cb1_display_lut_status status = pl_cb1_display_curve_lut(gain,4096,curve,tone);
    if (neutral) {
        assert(status == PL_CB1_DISPLAY_LUT_NEUTRAL);
        return 0;
    }
    assert(status == PL_CB1_DISPLAY_LUT_READY);
    pl_shader sh = pl_shader_alloc(NULL,pl_shader_params(.gpu=gpu));
    pl_shader_obj state = NULL;
    assert(sh && pl_shader_cb1_display_curve(sh,&state,curve,tone,pl_raw_primaries_get(prim)));
    const struct pl_shader_res *res = pl_shader_finalize(sh);
    assert(res && res->num_descriptors == 1);
    const struct pl_shader_desc *d = &res->descriptors[0];
    assert(d->desc.type == PL_DESC_SAMPLED_TEX && d->binding.sample_mode == PL_TEX_SAMPLE_LINEAR);
    pl_tex image = d->binding.object;
    assert(image && image->params.w == 4096 && image->params.h == 1);
    GLuint target=0, tex=pl_opengl_unwrap(gpu,image,&target,NULL,NULL);
    assert(target==GL_TEXTURE_2D && tex);
    GLuint fbo;
    GLint previous;
    glGetIntegerv(GL_READ_FRAMEBUFFER_BINDING,&previous);
    glGenFramebuffers(1,&fbo);glBindFramebuffer(GL_READ_FRAMEBUFFER,fbo);
    glFramebufferTexture2D(GL_READ_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_TEXTURE_2D,tex,0);
    assert(glCheckFramebufferStatus(GL_READ_FRAMEBUFFER)==GL_FRAMEBUFFER_COMPLETE);
    float rgba[4*4096];
    glReadPixels(0,0,4096,1,GL_RGBA,GL_FLOAT,rgba);assert(glGetError()==GL_NO_ERROR);
    for (unsigned i=0;i<4096;i++) assert(!memcmp(&rgba[4*i],&gain[i],sizeof(float)));
    glBindFramebuffer(GL_READ_FRAMEBUFFER,previous);glDeleteFramebuffers(1,&fbo);
    pl_shader_free(&sh);pl_shader_obj_destroy(&state);

    GLuint lut;
    glGenTextures(1,&lut);glActiveTexture(GL_TEXTURE5);glBindTexture(GL_TEXTURE_2D,lut);
    glTexStorage2D(GL_TEXTURE_2D,1,GL_R32F,4096,1);
    glTexSubImage2D(GL_TEXTURE_2D,0,0,0,4096,1,GL_RED,GL_FLOAT,gain);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
    glActiveTexture(GL_TEXTURE0);return lut;
}

enum native_domain { SDR, PQ, HLG };

static void encode_rgb(enum native_domain domain,float peak,float nits,const float shape[3],float out[3])
{
    const double scene_factor = nits>0 ? pow(nits/1000., -1./6.) : 0.;
    for (int k=0;k<3;k++){
        const double v = nits*shape[k];
        const double scene = (v/1000.)*scene_factor;
        out[k]=domain == HLG ? (scene<=1./12 ? sqrt(3.*scene) : .17883277*log(12.*scene-.28466892)+.55991073) :
               domain == PQ ? pl_hdr_rescale(PL_HDR_NITS,PL_HDR_PQ,v) : pow(v/peak,1./2.4);
    }
}
enum { OUT_W=8, OUT_H=4 };
typedef float grid[OUT_H][OUT_W][4];
struct pixels {float sample[8][4]; grid scaled[2][2][2];};

// Draw VAAPI's normalized R/RG import layout into an offset video rectangle.
// A second chromatic fixture makes swapped components or incorrect chroma filtering observable.
static void draw_scaled(bool hdr, int w, int h, grid out[2][2])
{
    const unsigned char y8[] = {32,64,176,208,48,80,192,224};
    unsigned short y16[8];
    for (int i=0;i<8;i++) y16[i]=(unsigned short)y8[i]<<8;
    const float bars[] = {.125f,.25f,.375f,1.f};
    GLuint textures[3], fbo;
    glGenTextures(3,textures);
    glActiveTexture(GL_TEXTURE6);glBindTexture(GL_TEXTURE_2D,textures[2]);
    glTexStorage2D(GL_TEXTURE_2D,1,GL_RGBA32F,OUT_W+2,OUT_H+2);
    glGenFramebuffers(1,&fbo);glBindFramebuffer(GL_FRAMEBUFFER,fbo);
    glFramebufferTexture2D(GL_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_TEXTURE_2D,textures[2],0);
    assert(glCheckFramebufferStatus(GL_FRAMEBUFFER)==GL_FRAMEBUFFER_COMPLETE);
    for(int plane=0;plane<2;plane++) {
        glActiveTexture(GL_TEXTURE0+plane);glBindTexture(GL_TEXTURE_2D,textures[plane]);
        const GLenum format=hdr?(plane?GL_RG16_EXT:GL_R16_EXT):(plane?GL_RG8:GL_R8);
        glTexStorage2D(GL_TEXTURE_2D,1,format,plane?2:4,plane?1:2);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
    }
    glActiveTexture(GL_TEXTURE0);
    glTexSubImage2D(GL_TEXTURE_2D,0,0,0,4,2,GL_RED,hdr?GL_UNSIGNED_SHORT:GL_UNSIGNED_BYTE,
                    hdr?(const void*)y16:(const void*)y8);
    glActiveTexture(GL_TEXTURE2);glBindTexture(GL_TEXTURE_2D,textures[1]);
    glViewport(1,1,w,h);
    for(int color=0;color<2;color++) {
        const unsigned char uv8[4] = {color?112:128,color?144:128,color?144:128,color?112:128};
        unsigned short uv16[4];for(int i=0;i<4;i++) uv16[i]=(unsigned short)uv8[i]<<8;
        glActiveTexture(GL_TEXTURE1);
        glTexSubImage2D(GL_TEXTURE_2D,0,0,0,2,1,GL_RG,hdr?GL_UNSIGNED_SHORT:GL_UNSIGNED_BYTE,
                        hdr?(const void*)uv16:(const void*)uv8);
        for(int linear=0;linear<2;linear++) {
            for(int plane=0;plane<2;plane++) {
                glActiveTexture(GL_TEXTURE0+plane);
                glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,linear?GL_LINEAR:GL_NEAREST);
                glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,linear?GL_LINEAR:GL_NEAREST);
            }
            glClearColor(bars[0],bars[1],bars[2],bars[3]);glClear(GL_COLOR_BUFFER_BIT);
            glDrawArrays(GL_TRIANGLES,0,3);
            float readback[OUT_H+2][OUT_W+2][4];glReadPixels(0,0,OUT_W+2,OUT_H+2,GL_RGBA,GL_FLOAT,readback);
            assert(glGetError()==GL_NO_ERROR);
            for(int y=0;y<OUT_H+2;y++)for(int x=0;x<OUT_W+2;x++) {
                if(x>0 && y>0 && x<=w && y<=h)
                    memcpy(out[color][linear][y-1][x-1],readback[y][x],sizeof(bars));
                else assert(!memcmp(readback[y][x],bars,sizeof(bars)));
            }
        }
    }
    glDeleteFramebuffers(1,&fbo);glDeleteTextures(3,textures);glActiveTexture(GL_TEXTURE0);
}

// CPU reference starts from Kodi's actual uncorrected scaled RGB, including its chroma sampling.
static void verify_scaled(enum native_domain domain, bool limited, int ratio, const struct pl_tone_map_params* tone,
                          const struct pl_cb1_luminance_curve* curve, const struct pixels* native,
                          const struct pixels* corrected)
{
    const bool hdr = domain != SDR;
    float gain[4096];assert(pl_cb1_display_curve_lut(gain,4096,curve,tone)==PL_CB1_DISPLAY_LUT_READY);
    const float peak=domain == HLG ? 1000.f : hdr ? 10000.f : 100.f, span=limited?876.f/1023.f:1.f, low=limited?64.f/1023.f:0.f;
    int codes=hdr?1023:255;
    const pl_matrix3x3 xyz=pl_get_rgb2xyz_matrix(pl_raw_primaries_get(hdr?PL_COLOR_PRIM_BT_2020:PL_COLOR_PRIM_BT_709));
    const int w = ratio ? 6 : 8, h = ratio ? 3 : 4;
    float max_error=0, wrong_order_delta=0, spatial_delta=0, sampling_error=0;
    for(int color=0;color<2;color++)for(int linear=0;linear<2;linear++)
    for(int y=0;y<h;y++)for(int x=0;x<w;x++) {
        const float *a=native->scaled[ratio][color][linear][y][x],*b=corrected->scaled[ratio][color][linear][y][x];
        if (!color) {
            const float xuv=(x+.5f)*4/w, yuv=(y+.5f)*2/h;
            const float sx=fminf(3,fmaxf(0,xuv-.5f)), sy=fminf(1,fmaxf(0,yuv-.5f));
            const int i=(int)sx;
            const float row[4]={32,64,176,208};
            float lumaCode;
            if (linear) lumaCode=row[i]+(row[i<3?i+1:i]-row[i])*(sx-i)+16*sy;
            else lumaCode=row[(int)xuv]+16*(int)yuv;
            const float storage=hdr?256.f*1023.f/65535.f:1.f, depth=hdr?4.f:1.f;
            const float yNorm=(lumaCode*storage-16*depth)/(219*depth);
            const float cr=(128*storage-128*depth)/(224*depth);
            // A nearest-sample exactly on a texel boundary may round either way.
            if (linear || (xuv!=floorf(xuv) && yuv!=floorf(yuv)))
                sampling_error=fmaxf(sampling_error,codes*fabsf(a[0]-(low+span*(yNorm+(2-2*xyz.m[1][0])*cr))));
        }
        float rgb[3],luma=0;
        for(int c=0;c<3;c++) {
            const float v=fmaxf(0,(a[c]-low)/span);
            rgb[c]=domain == HLG ? (v<=.5f ? 4*v*v : expf((v-.55991073f)/.17883277f)+.28466892f)/12.f : hdr?pl_hdr_rescale(PL_HDR_PQ,PL_HDR_NITS,fminf(1,v)):100*powf(v,2.4f);
            luma+=xyz.m[1][c]*rgb[c];
        }
        if (domain == HLG) {
            const float ootf = 1000.f * powf(luma, .2f);
            for (int c=0;c<3;c++) rgb[c] *= ootf;
            luma *= ootf;
        }
        float u=fminf(4095,fmaxf(0,4095*pl_hdr_rescale(PL_HDR_NITS,PL_HDR_PQ,luma)/tone->output_max));
        const int i=(int)u;float g=gain[i]+(gain[i<4095?i+1:i]-gain[i])*(u-i);
        g=fminf(g,peak/fmaxf(1e-8f,fmaxf(rgb[0],fmaxf(rgb[1],rgb[2]))));
        float shape[3]={0,0,0}, encoded[3];
        for (int c=0;c<3;c++) if (luma>0) shape[c]=rgb[c]/luma;
        encode_rgb(domain,peak,g*luma,shape,encoded);
        for(int c=0;c<3;c++) {
            const float expected=low+span*encoded[c];
            max_error=fmaxf(max_error,codes*fabsf(b[c]-expected));
            if(!color && linear) {
                // Bilinear interpolation of the four corrected source pixels is the *wrong* order.
                float sx=fminf(3,fmaxf(0,(x+.5f)*4/w-.5f)), sy=fminf(1,fmaxf(0,(y+.5f)*2/h-.5f));
                int i0=(int)sx,j0=(int)sy,i1=i0<3?i0+1:3,j1=j0<1?j0+1:1;
                const grid* point=&corrected->scaled[ratio][0][0];
                int x0=(int)((i0+.5f)*w/4), x1=(int)((i1+.5f)*w/4);
                int y0=(int)((j0+.5f)*h/2), y1=(int)((j1+.5f)*h/2);
                float top=(*point)[y0][x0][c]*(1-(sx-i0))+(*point)[y0][x1][c]*(sx-i0);
                float bot=(*point)[y1][x0][c]*(1-(sx-i0))+(*point)[y1][x1][c]*(sx-i0);
                wrong_order_delta=fmaxf(wrong_order_delta,codes*fabsf(b[c]-(top*(1-(sy-j0))+bot*(sy-j0))));
                spatial_delta=fmaxf(spatial_delta,codes*fabsf(a[c]-native->scaled[ratio][0][0][y][x][c]));
            }
        }
        assert(a[3]==b[3]);
    }
    printf("%gx %s %s: C(Kodi filtered RGB) max %.3f codes, wrong-order witness %.3f, filter witness %.3f, native sampling max %.3f\n",
           w/4.,domain == HLG ? "HLG-P010" : hdr?"PQ-P010":"SDR-NV12",limited?"limited":"full",max_error,wrong_order_delta,spatial_delta,sampling_error);
    assert(max_error<1.0f && wrong_order_delta>2.f && spatial_delta>4.f && sampling_error<2.5f);
}
enum input_layout { FLOAT_PLANAR, CODED_PLANAR, CODED_SEMIPLANAR };

static void put_codes(GLuint planes[3], bool p010, bool semiplanar, const float yuv[3])
{
    // R/RG normalized imports. A P010 component occupies the high ten bits.
    // Studio range Y=16..235 and chroma=16..240, multiplied by four for P010.
    unsigned short codes[3];
    for (int i = 0; i < 3; ++i) {
        float value = 16 + fminf(1, fmaxf(0, yuv[i])) * (i ? 224 : 219);
        codes[i] = p010 ? (unsigned short)(lroundf(value * 4) << 6) : lroundf(value);
    }
    unsigned short y16[] = {codes[0], codes[0], codes[0], codes[0]};
    unsigned char y8[] = {codes[0], codes[0], codes[0], codes[0]};
    unsigned char uv8[] = {codes[1], codes[2]};
    GLenum type = p010 ? GL_UNSIGNED_SHORT : GL_UNSIGNED_BYTE;
    glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
    glActiveTexture(GL_TEXTURE0);
    glBindTexture(GL_TEXTURE_2D, planes[0]);
    glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, 2, 2, GL_RED, type,
                    p010 ? (const void *)y16 : (const void *)y8);
    glActiveTexture(GL_TEXTURE1);
    glBindTexture(GL_TEXTURE_2D, planes[1]);
    glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, 1, 1, semiplanar ? GL_RG : GL_RED,
                    type, p010 ? (const void *)&codes[1] : (const void *)uv8);
    glActiveTexture(GL_TEXTURE2);
    glBindTexture(GL_TEXTURE_2D, planes[semiplanar ? 1 : 2]);
    if (!semiplanar)
        glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, 1, 1, GL_RED, type,
                        p010 ? (const void *)&codes[2] : (const void *)&uv8[1]);
}

static void test_profile(enum native_domain domain, bool neutral,
                         struct pl_cb1_luminance_curve *curve, struct pl_tone_map_params *tone,
                         float base[16])
{
    const bool hdr = domain != SDR;
    const float source_peak = hdr ? 10000 : 100;
    const float peak = domain == HLG ? 1000 : source_peak;
    const float knot = hdr ? 100 : 18;
    const float wanted = hdr ? 55 : 11;
    *curve=(struct pl_cb1_luminance_curve){.revision=3,.count=4,.source={0,.05f,knot,source_peak},.output={0,.03f,wanted,peak}};
    if(domain == HLG){
        curve->count=6;curve->source[3]=1200;curve->source[4]=4000;curve->source[5]=10000;
        curve->output[3]=350;curve->output[4]=510;curve->output[5]=600;
    }
    *tone=(struct pl_tone_map_params){.function=&pl_tone_map_st2094_10,
        .constants={PL_TONE_MAP_CONSTANTS},.input_scaling=PL_HDR_PQ,.output_scaling=PL_HDR_PQ,
        .input_max=pl_hdr_rescale(PL_HDR_NITS,PL_HDR_PQ,source_peak),.output_max=pl_hdr_rescale(PL_HDR_NITS,PL_HDR_PQ,peak),
        .lut_size=4096};
    pl_tone_map_params_infer(tone);
    for(unsigned i=0;i<curve->count;i++){
        base[i]=pl_hdr_rescale(PL_HDR_PQ,PL_HDR_NITS,pl_tone_map_sample(pl_hdr_rescale(PL_HDR_NITS,PL_HDR_PQ,curve->source[i]),tone));
        if(neutral)curve->output[i]=fminf(base[i],peak);
    }
}

static bool test_curve(pl_gpu gpu, enum native_domain domain, bool limited, bool enabled, bool expect_curve,
                       enum input_layout layout, struct pixels *captured)
{
    const bool hdr = domain != SDR;
    const float peak = domain == HLG ? 1000 : hdr ? 10000 : 100;
    struct pl_cb1_luminance_curve curve;
    struct pl_tone_map_params tone;
    float base[16];
    test_profile(domain, enabled && !expect_curve, &curve, &tone, base);
    struct pl_color_space space={.primaries=hdr?PL_COLOR_PRIM_BT_2020:PL_COLOR_PRIM_BT_709,
        .transfer=domain == HLG?PL_COLOR_TRC_HLG:hdr?PL_COLOR_TRC_PQ:PL_COLOR_TRC_GAMMA24,
        .hdr={.min_luma=PL_COLOR_HDR_BLACK,.max_luma=peak}};
    GLuint lut=enabled?make_lut(gpu,&curve,&tone,space.primaries,!expect_curve):0;
    const char *vertex="#version 100\nattribute vec2 pos; varying vec2 m_cordY,m_cordU,m_cordV;"
        "void main(){m_cordY=m_cordU=m_cordV=pos*.5+.5;gl_Position=vec4(pos,0.,1.);}";
    char *frag=NULL;size_t size=0;FILE *o=open_memstream(&frag,&size);assert(o);
    char *kodi=read_source(base_shader);
    char *version=strstr(kodi,"#version 100"),*mainfn=strstr(kodi,"void main()"),*output=strstr(kodi,"gl_FragColor = rgb;");
    assert(version && mainfn && output && version<mainfn && mainfn<output);
    char *correction=strstr(mainfn,"rgb = cb1NativeCorrect(rgb, cb1Range);");
    assert(correction && correction < output);
    const char *after_version=strchr(version,'\n')+1;
    fwrite(kodi,1,(size_t)(after_version-kodi),o);
    fputs(layout == CODED_SEMIPLANAR ? "#define XBMC_NV12_RRG\n" : "#define XBMC_YV12_HI\n", o);
    if(lut)fputs("#define CB1_NATIVE_CURVE\n",o);
    if (lut && domain == PQ) fputs("#define CB1_NATIVE_PQ\n", o);
    if (lut && domain == HLG) fputs("#define CB1_NATIVE_HLG\n", o);
    fwrite(after_version,1,(size_t)(mainfn-after_version),o);
    if(lut){
        char *body=read_source(curve_shader);fputs(body,o);free(body);
    }
    fputs(mainfn,o);fclose(o);free(kodi);
    GLuint vs=compile(GL_VERTEX_SHADER,vertex),fs=compile(GL_FRAGMENT_SHADER,frag);free(frag);
    GLuint program=glCreateProgram();glAttachShader(program,vs);glAttachShader(program,fs);glLinkProgram(program);
    GLint linked;glGetProgramiv(program,GL_LINK_STATUS,&linked);assert(linked);glUseProgram(program);
    GLuint tex,fbo;glGenTextures(1,&tex);glBindTexture(GL_TEXTURE_2D,tex);glTexStorage2D(GL_TEXTURE_2D,1,GL_RGBA32F,1,1);
    glGenFramebuffers(1,&fbo);glBindFramebuffer(GL_FRAMEBUFFER,fbo);glFramebufferTexture2D(GL_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_TEXTURE_2D,tex,0);
    assert(glCheckFramebufferStatus(GL_FRAMEBUFFER)==GL_FRAMEBUFFER_COMPLETE);glViewport(0,0,1,1);
    GLuint vbo;glGenBuffers(1,&vbo);glBindBuffer(GL_ARRAY_BUFFER,vbo);
    const float triangle[]={-1,-1,3,-1,-1,3};glBufferData(GL_ARRAY_BUFFER,sizeof(triangle),triangle,GL_STATIC_DRAW);
    GLint pos=glGetAttribLocation(program,"pos");glEnableVertexAttribArray(pos);glVertexAttribPointer(pos,2,GL_FLOAT,0,0,NULL);
    const char *samplers[]={"m_sampY","m_sampU","m_sampV"};
    GLuint planes[3];glGenTextures(3,planes);
    bool coded = layout != FLOAT_PLANAR;
    bool semi = layout == CODED_SEMIPLANAR;
    for(int k=0;k<3;k++){
        glActiveTexture(GL_TEXTURE0+k);
        glBindTexture(GL_TEXTURE_2D,planes[semi && k == 2 ? 1 : k]);
        if (!semi || k != 2) {
            GLenum format = !coded ? GL_R32F : hdr ? GL_R16_EXT : GL_R8;
            if (semi && k == 1)
                format = hdr ? GL_RG16_EXT : GL_RG8;
            GLint size = coded && k == 0 ? 2 : 1;
            glTexStorage2D(GL_TEXTURE_2D, 1, format, size, size);
            glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER, coded ? GL_LINEAR : GL_NEAREST);
            glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER, coded ? GL_LINEAR : GL_NEAREST);
        }
        glUniform1i(glGetUniformLocation(program,samplers[k]),k);
    }
    const float alpha = 128.0f / 255.0f;
    GLint alpha_location = glGetUniformLocation(program,"m_alpha");
    assert(alpha_location >= 0);
    glUniform1f(alpha_location,alpha);
    if(lut){
        const pl_matrix3x3 xyz=pl_get_rgb2xyz_matrix(pl_raw_primaries_get(space.primaries));
        glUniform1i(glGetUniformLocation(program,"cb1Gain"),5);
        glUniform3fv(glGetUniformLocation(program,"cb1Luma"),1,xyz.m[1]);
        glUniform2f(glGetUniformLocation(program,"cb1Peaks"),pl_hdr_rescale(PL_HDR_PQ,PL_HDR_NORM,tone.output_max),1/tone.output_max);
    }
    const int steps=hdr?1023:255;
    // Native CConvertMatrix::GetYuvMat uses 10-bit normalized endpoints for both depths.
    const float span=limited?876.f/1023:1,low=limited?64.f/1023:0;
    glUniform2f(glGetUniformLocation(program,"cb1Range"),span,low);
    const pl_matrix3x3 xyz=pl_get_rgb2xyz_matrix(pl_raw_primaries_get(space.primaries));
    const float kr=xyz.m[1][0],kg=xyz.m[1][1],kb=xyz.m[1][2];
    // Column-major Y'CbCr to R'G'B', followed by Kodi's limited-range mapping.
    float yuv[16]={span,span,span,0, 0,-span*kb*(2-2*kb)/kg,span*(2-2*kb),0,
        span*(2-2*kr),-span*kr*(2-2*kr)/kg,0,0,
        low-span*(1-kr),low+span*(kb*(1-kb)+kr*(1-kr))/kg,low-span*(1-kb),1};
    if (coded) {
        const float scale = hdr ? 4.0f : 1.0f;
        for (int col = 0; col < 3; ++col) {
            float length = (col ? 224 : 219) * scale;
            for (int row = 0; row < 3; ++row) {
                yuv[12 + row] -= yuv[4 * col + row] * (16 * scale / length);
                yuv[4 * col + row] *= (hdr ? 1023.0f : 255.0f) / length;
            }
        }
    }
    glUniformMatrix4fv(glGetUniformLocation(program,"m_yuvmat"),1,GL_FALSE,yuv);
    bool ok=true;double worst=0;
    for(int color=0;color<(domain == HLG?8:6);color++){
        float sample=base[2], desired=curve.output[2];
        if(color==3){sample=desired=0;}
        if(color==4){sample=peak;desired=curve.output[curve.count-1];}
        if(color==5){sample=base[1];desired=curve.output[1];}
        if(color==6||color==7){unsigned idx=color-3;sample=base[idx];desired=curve.output[idx];}
        float shape[3]={1,1,1};
        if(color==1){shape[0]=1.7f;shape[1]=.7f;shape[2]=(1-kr*shape[0]-kg*shape[1])/kb;}
        if(color==2){shape[0]=.6f;shape[1]=1.1f;shape[2]=(1-kr*shape[0]-kg*shape[1])/kb;}
        float rgb[3],expected[3]; encode_rgb(domain,peak,sample,shape,rgb); encode_rgb(domain,peak,expect_curve?desired:sample,shape,expected);
        const float r=rgb[0],g=rgb[1],b=rgb[2];
        const float y=kr*r+kg*g+kb*b,components[]={y,.5f+(b-y)/(2-2*kb),.5f+(r-y)/(2-2*kr)};
        if (coded)
            put_codes(planes, hdr, semi, components);
        else for(int k=0;k<3;k++){glActiveTexture(GL_TEXTURE0+k);glBindTexture(GL_TEXTURE_2D,planes[k]);
            glTexSubImage2D(GL_TEXTURE_2D,0,0,0,1,1,GL_RED,GL_FLOAT,&components[k]);}
        glDrawArrays(GL_TRIANGLES,0,3);
        float pix[4];glReadPixels(0,0,1,1,GL_RGBA,GL_FLOAT,pix);assert(glGetError()==GL_NO_ERROR);
        memcpy(captured->sample[color],pix,sizeof(pix));
        for(int k=0;k<3;k++){double error=steps*fabs(pix[k]-(expected[k]*span+low));
            if(error >= (domain == HLG ? 1.25 : .75) && enabled && !coded)fprintf(stderr,"outlier fixture=%d channel=%d input %.6f expected %.6f measured %.6f\n",
                color,k,sample,expected[k]*span+low,pix[k]);
            worst=fmax(worst,error);
            if (!coded) ok &= error < (domain == HLG ? 1.25 : .75);
        }
        // GLES100 mediump m_alpha can round 128/255, including on llvmpipe.
        ok &= fabsf(pix[3] - alpha) < 0.0003f;
        const float background[] = {.125f,.375f,.75f,1.0f};
        glClearColor(background[0],background[1],background[2],background[3]);
        glClear(GL_COLOR_BUFFER_BIT);
        glEnable(GL_BLEND);
        glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);
        glDrawArrays(GL_TRIANGLES,0,3);
        float blended[4];
        glReadPixels(0,0,1,1,GL_RGBA,GL_FLOAT,blended);
        glDisable(GL_BLEND);
        assert(glGetError()==GL_NO_ERROR);
        for(int k=0;k<4;++k)
            ok &= fabsf(blended[k] - (pix[3]*pix[k] + (1-pix[3])*background[k])) < 0.00001f;
    }
    printf("Kodi ES100 %s %s %s %s: black, near-black, white, gray, two chromatic knots; ideal-knot difference %.4f code; alpha=128\n",
        enabled?(expect_curve?"curve":"neutral"):"None",domain == HLG ? "HLG" : domain == PQ ? "PQ" : "SDR",limited?"limited":"full",
        !coded ? "float planar" : semi ? "two-plane R/RG" : "integer planar",worst);
    memset(captured->scaled,0,sizeof(captured->scaled));
    if (layout==CODED_SEMIPLANAR) {
        draw_scaled(hdr,8,4,captured->scaled[0]);
        draw_scaled(hdr,6,3,captured->scaled[1]);
    }
    glDeleteTextures(3,planes);glDeleteBuffers(1,&vbo);
    glUseProgram(0);glDeleteProgram(program);glDeleteShader(vs);glDeleteShader(fs);glDeleteTextures(1,&tex);glDeleteFramebuffers(1,&fbo);
    if(lut)glDeleteTextures(1,&lut);
    return ok;
}

int main(int argc,char **argv)
{
    if(argc!=3 && argc!=4){fprintf(stderr,"usage: %s gles_yuv2rgb_basic.frag gles_native_display_curve.frag [--bypass]\n",argv[0]);return 2;}
    base_shader=argv[1];curve_shader=argv[2];
    bool bypass=argc==4 && !strcmp(argv[3],"--bypass");
    EGLDisplay d=eglGetDisplay(EGL_DEFAULT_DISPLAY);assert(eglInitialize(d,NULL,NULL));
    EGLConfig config;EGLint count;
    EGLint attrs[]={EGL_SURFACE_TYPE,EGL_PBUFFER_BIT,EGL_RENDERABLE_TYPE,EGL_OPENGL_ES3_BIT,EGL_NONE};
    assert(eglChooseConfig(d,attrs,&config,1,&count)&&count);assert(eglBindAPI(EGL_OPENGL_ES_API));
    EGLContext c=eglCreateContext(d,config,EGL_NO_CONTEXT,(EGLint[]){EGL_CONTEXT_CLIENT_VERSION,3,EGL_NONE});
    EGLSurface surface=eglCreatePbufferSurface(d,config,(EGLint[]){EGL_WIDTH,1,EGL_HEIGHT,1,EGL_NONE});
    assert(eglMakeCurrent(d,surface,surface,c));
    pl_opengl gl=pl_opengl_create(NULL,pl_opengl_params(.egl_display=d,.egl_context=c,
        .get_proc_addr=(pl_voidfunc_t (*)(const char *))eglGetProcAddress,.allow_software=true));assert(gl);
    printf("renderer=%s; GLES=%s\n",glGetString(GL_RENDERER),glGetString(GL_VERSION));
    bool ok=true;
    for(enum native_domain domain=SDR;domain<=HLG;domain++)for(int limited=0;limited<2;limited++){
        struct pixels a[3]={0},b[3]={0},a2={0},neutral={0};
        for (enum input_layout layout = FLOAT_PLANAR; layout <= CODED_SEMIPLANAR; ++layout) {
            if(!bypass)ok&=test_curve(gl->gpu,domain,limited,false,false,layout,&a[layout]);
            ok&=test_curve(gl->gpu,domain,limited,!bypass,true,layout,&b[layout]);
            if(!bypass){
                ok&=test_curve(gl->gpu,domain,limited,true,false,layout,&neutral);
                ok&=test_curve(gl->gpu,domain,limited,false,false,layout,&a2);
                assert(!memcmp(&a[layout],&a2,sizeof(a2)) && !memcmp(&a[layout],&neutral,sizeof(neutral)));
                assert(memcmp(&a[layout], &b[layout], sizeof(b[layout])));
            }
        }
        // The same quantized Y/U/V codes must produce precisely the same film
        // RGB through Kodi's independent planar branch and VAAPI R/RG branch.
        if (!bypass) {
            assert(!memcmp(a[CODED_PLANAR].sample,a[CODED_SEMIPLANAR].sample,sizeof(a[0].sample)));
            assert(!memcmp(b[CODED_PLANAR].sample,b[CODED_SEMIPLANAR].sample,sizeof(b[0].sample)));
            struct pl_cb1_luminance_curve profile;
            struct pl_tone_map_params tone;
            float base[16];
            test_profile(domain,false,&profile,&tone,base);
            for(int ratio=0;ratio<2;ratio++)
                verify_scaled(domain,limited,ratio,&tone,&profile,&a[CODED_SEMIPLANAR],&b[CODED_SEMIPLANAR]);
        }
    }
    pl_opengl_destroy(&gl);eglMakeCurrent(d,EGL_NO_SURFACE,EGL_NO_SURFACE,EGL_NO_CONTEXT);
    eglDestroySurface(d,surface);eglDestroyContext(d,c);eglTerminate(d);return !ok;
}
