/* SPDX-License-Identifier: GPL-2.0-only */
#include <assert.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <EGL/egl.h>
#include <GLES3/gl31.h>
#include <libplacebo/opengl.h>
#include <libplacebo/dispatch.h>
#include <libplacebo/shaders/colorspace.h>
#include <libplacebo/shaders/sampling.h>
#include <libplacebo/cb1_processing.h>

static void run(pl_gpu gpu, pl_dispatch dp, float red, float green, float blue, float expected, const float rect[4])
{
    const uint32_t zero[256]={0};
    pl_buf buf=pl_buf_create(gpu,pl_buf_params(.size=sizeof(zero),.host_readable=true,.storable=true,.initial_data=zero));
    assert(buf);
    pl_fmt fmt=pl_find_fmt(gpu,PL_FMT_FLOAT,4,32,32,PL_FMT_CAP_SAMPLEABLE|PL_FMT_CAP_RENDERABLE);
    assert(fmt);
    float data[16*16*4];
    for (unsigned i=0;i<16*16;i++) {
        const bool margin=rect && i%16<8;
        data[i*4]=(margin?4000:red)/203;data[i*4+1]=(margin?4000:green)/203;data[i*4+2]=(margin?4000:blue)/203;data[i*4+3]=1;
    }
    pl_tex in=pl_tex_create(gpu,pl_tex_params(.w=16,.h=16,.format=fmt,.sampleable=true,.initial_data=data));
    pl_tex out=pl_tex_create(gpu,pl_tex_params(.w=16,.h=16,.format=fmt,.renderable=true,.host_readable=true));
    assert(in && out);
    pl_dispatch_reset_frame(dp);
    pl_shader sh=pl_dispatch_begin(dp);
    assert(pl_shader_sample_nearest(sh,pl_sample_src(.tex=in)));
    pl_shader_cb1_sample_peak(sh,buf,pl_raw_primaries_get(PL_COLOR_PRIM_BT_2020),rect);
    assert(pl_dispatch_finish(dp,pl_dispatch_params(.shader=&sh,.target=out)));
    float result[16*16*4];
    assert(pl_tex_download(gpu,pl_tex_transfer_params(.tex=out,.ptr=result)));
    for (unsigned i=0;i<16*16*4;i++)assert(fabsf(result[i]-data[i])<0.00001f);
    uint32_t bins[256],max=0;
    assert(pl_buf_read(gpu,buf,0,bins,sizeof(bins)));
    for(unsigned i=0;i<256;i++)if(bins[i]>max)max=bins[i];
    assert(max);max--;
    float peak;memcpy(&peak,&max,sizeof(peak));
    printf("Expected %.3f, measured %.3f nits\n",expected,peak);
    assert(fabsf(peak-expected)<.1f);
    pl_buf_destroy(gpu,&buf);pl_tex_destroy(gpu,&in);pl_tex_destroy(gpu,&out);
}
static void profile_case(pl_gpu gpu, pl_dispatch dp, bool quick)
{
    const uint32_t zero[768]={0};
    pl_buf buf=pl_buf_create(gpu,pl_buf_params(.size=sizeof(zero),.host_readable=true,.storable=true,.initial_data=zero));
    assert(buf);
    pl_fmt fmt=pl_find_fmt(gpu,PL_FMT_FLOAT,4,32,32,PL_FMT_CAP_SAMPLEABLE|PL_FMT_CAP_RENDERABLE);
    float data[16*16*4];
    for (unsigned i=0;i<16*16;i++) {
        data[i*4]=data[i*4+1]=data[i*4+2]=3200.f/203.f;data[i*4+3]=1;
    }
    pl_tex in=pl_tex_create(gpu,pl_tex_params(.w=16,.h=16,.format=fmt,.sampleable=true,.initial_data=data));
    pl_tex out=pl_tex_create(gpu,pl_tex_params(.w=16,.h=16,.format=fmt,.renderable=true,.host_readable=true));
    assert(in && out);
    struct pl_cb1_processing proc={.profile_id=1,.profile_revision=1,
        .quick={.black_nits=.01f,.white_nits=203,.peak_nits=4000,.shadow_end_nits=80,
                .shadow_strength=.75f,.highlight_start_nits=500,.highlight_strength=1.f,.domain_nits=10000}};
    if (!quick) {
        memset(&proc.quick,0,sizeof(proc.quick));
        proc.mask=PL_CB1_TWEAK_BIT(PL_CB1_TWEAK_EXPOSURE);
        proc.values[PL_CB1_TWEAK_EXPOSURE]=-1.f;
    }
    struct pl_cb1_luminance_curve curve={.processing=&proc};
    struct pl_color_space c={.primaries=PL_COLOR_PRIM_BT_2020,.transfer=PL_COLOR_TRC_LINEAR,
        .hdr={.max_luma=10000,.min_luma=0.01}};
    pl_shader_obj state=NULL;
    float before[16*16*4],after[16*16*4];
    for (unsigned sampled=0;sampled<2;sampled++) {
        pl_dispatch_reset_frame(dp);
        pl_shader sh=pl_dispatch_begin(dp);
        assert(pl_shader_sample_nearest(sh,pl_sample_src(.tex=in)));
        pl_shader_color_map_cb1_curve_peak(sh,&pl_color_map_default_params,
            pl_color_map_args(.src=c,.dst=c,.prelinearized=true,.state=&state),&curve,sampled?buf:NULL,NULL);
        assert(pl_dispatch_finish(dp,pl_dispatch_params(.shader=&sh,.target=out)));
        assert(pl_tex_download(gpu,pl_tex_transfer_params(.tex=out,.ptr=sampled?after:before)));
    }
    assert(fabsf(before[0]-data[0])>0.1f); // profile really changes this frame
    for (unsigned i=0;i<16*16*4;i++)assert(fabsf(before[i]-after[i])<0.00001f);
    uint32_t bins[256],max=0;
    assert(pl_buf_read(gpu,buf,0,bins,sizeof(bins)));
    for(unsigned i=0;i<256;i++)if(bins[i]>max)max=bins[i];
    assert(max);max--;
    float peak;memcpy(&peak,&max,sizeof(peak));
    assert(fabsf(peak-3200)<.1f);
    for (unsigned bank=1;bank<=2;bank++) {
        max=0;
        assert(pl_buf_read(gpu,buf,bank*sizeof(bins),bins,sizeof(bins)));
        for (unsigned i=0;i<256;i++)if(bins[i]>max)max=bins[i];
        assert(max);max--;
        memcpy(&peak,&max,sizeof(peak));
        if (bank==1) assert(peak>0 && fabsf(peak-3200)>.1f);
        else assert(fabsf(peak-3200)<.1f);
    }
    printf("Managed profile unchanged, three banks read, measured source %.3f nits\n",peak);
    pl_shader_obj_destroy(&state);pl_buf_destroy(gpu,&buf);pl_tex_destroy(gpu,&in);pl_tex_destroy(gpu,&out);
}
static void fixed_sdr_gamut(pl_gpu gpu, pl_dispatch dp)
{
    enum { W = 24, H = 8 };
    // Full-PQ white, green and red each occupy one Studio sampling column.
    float pixels[H][W][4];
    for (unsigned y = 0; y < H; y++)
        for (unsigned x = 0; x < W; x++) {
            pixels[y][x][0] = x < 8 || x >= 16;
            pixels[y][x][1] = x < 16;
            pixels[y][x][2] = x < 8;
            pixels[y][x][3] = 1;
        }
    pl_fmt fmt = pl_find_fmt(gpu, PL_FMT_FLOAT, 4, 32, 32, PL_FMT_CAP_SAMPLEABLE | PL_FMT_CAP_RENDERABLE);
    pl_tex in = pl_tex_create(gpu, pl_tex_params(.w=W, .h=H, .format=fmt, .sampleable=true, .initial_data=pixels));
    pl_tex out = pl_tex_create(gpu, pl_tex_params(.w=W, .h=H, .format=fmt, .renderable=true, .host_readable=true));
    assert(in && out);
    const struct pl_color_space src = {.primaries=PL_COLOR_PRIM_BT_2020, .transfer=PL_COLOR_TRC_PQ,
        .hdr={.max_luma=1000}};
    const struct pl_color_space dst = {.primaries=PL_COLOR_PRIM_BT_2020, .transfer=PL_COLOR_TRC_GAMMA24,
        .hdr={.max_luma=100}};
    const struct pl_cb1_hdr_mapping bases[] = {
        {.mode=PL_CB1_BASE_SDR_REFERENCE, .source_peak=1000, .target_peak=100},
        {.mode=PL_CB1_BASE_BT2446A, .source_peak=1000, .target_peak=100},
        {.mode=PL_CB1_BASE_ST2094_10, .source_peak=1000, .target_peak=100},
        {.mode=PL_CB1_BASE_HDR, .source_peak=1000, .target_peak=100,
         .compressor={.threshold_nits=50, .ratio=4, .knee_stops=.5f}},
    };
    pl_shader_obj state = NULL;
    for (unsigned i = 0; i < sizeof(bases)/sizeof(bases[0]); i++) {
        const struct pl_cb1_luminance_curve curve = {.hdr_mapping=bases[i]};
        uint32_t bins[512] = {0};
        pl_buf buf = pl_buf_create(gpu, pl_buf_params(.size=sizeof(bins), .storable=true,
                                   .host_readable=true, .initial_data=bins));
        assert(buf);
        pl_dispatch_reset_frame(dp);
        pl_shader sh = pl_dispatch_begin(dp);
        assert(pl_shader_sample_nearest(sh, pl_sample_src(.tex=in)));
        pl_shader_color_map_cb1_curve_peak(sh, &pl_color_map_default_params,
            pl_color_map_args(.src=src, .dst=dst, .state=&state), &curve, buf, NULL);
        assert(pl_dispatch_finish(dp, pl_dispatch_params(.shader=&sh, .target=out)));
        assert(pl_tex_download(gpu, pl_tex_transfer_params(.tex=out, .ptr=pixels)));
        for (unsigned x = 0; x < W; x += 8)
            for (unsigned c = 0; c < 3; c++)
                assert(pixels[0][x][c] >= 0 && pixels[0][x][c] < 1.002f);
        assert(pixels[0][0][0] > .998f && pixels[0][0][1] > .998f && pixels[0][0][2] > .998f);
        assert(pixels[0][8][1] > pixels[0][8][0] && pixels[0][16][0] > pixels[0][16][1]);
        assert(pl_buf_read(gpu, buf, 0, bins, sizeof(bins)));
        uint32_t word = 0;
        for (unsigned b = 256; b < 512; b++)
            if (bins[b] > word) word = bins[b];
        assert(word);
        word--;
        float peak;
        memcpy(&peak, &word, sizeof(peak));
        assert(fabsf(peak - 100) < .1f);
        pl_buf_destroy(gpu, &buf);
    }
    pl_shader_obj_destroy(&state);
    pl_tex_destroy(gpu, &out);
    pl_tex_destroy(gpu, &in);
}

static void dynamic_case(pl_gpu gpu, pl_dispatch dp, bool hdr_in, bool hdr_out)
{
    enum { W = 128, H = 128 };
    const uint32_t zero[PL_CB1_DYNAMIC_WORDS] = {0};
    pl_buf buf = pl_buf_create(gpu, pl_buf_params(.size=sizeof(zero),
        .storable=true,.host_writable=true,.host_mapped=true,.initial_data=zero));
    assert(buf && buf->data);
    pl_fmt fmt = pl_find_fmt(gpu, PL_FMT_FLOAT,4,32,32,PL_FMT_CAP_SAMPLEABLE|PL_FMT_CAP_RENDERABLE);
    pl_tex out = pl_tex_create(gpu,pl_tex_params(.w=W,.h=H,.format=fmt,.renderable=true,.host_readable=true));
    assert(out);
    const float cap = hdr_out ? 600 : hdr_in ? 100 : 80;
    struct pl_cb1_luminance_curve curve = {
        .hdr_mapping={.mode=PL_CB1_BASE_DYNAMIC_COMPRESSION,.target_peak=cap,
            .dynamic={.threshold_nits=cap/6,.strength=1,.fallback_peak=hdr_in ? 1000 : 100}},
        .dynamic_peak=buf,
    };
    struct pl_color_space c = {.primaries=PL_COLOR_PRIM_BT_2020,.transfer=PL_COLOR_TRC_LINEAR,
        .hdr={.max_luma=hdr_in ? 10000 : 100}};
    struct pl_color_space target = c;
    if (!hdr_out) {
        target.transfer = PL_COLOR_TRC_GAMMA24;
        target.hdr.max_luma = cap;
    }
    const float scenes[] = {hdr_in ? 1000 : 20, hdr_in ? 4000 : 100, hdr_in ? 1000 : 20};
    float probes[3];
    struct pl_cb1_scene_peak estimate = {0};
    pl_shader_obj state = NULL;
    for (unsigned j=0; j<3; j++) {
        float data[W*H*4];
        for (unsigned i=0; i<W*H; i++) {
            // Held probe at the same nits across three changes in the surroundings.
            const float nits = i % W < 4 ? (hdr_in ? 500 : 50) : scenes[j];
            data[i*4] = data[i*4+1] = data[i*4+2] = nits / 203;
            data[i*4+3] = 1;
            if (i % W == 4) {
                data[i*4] = (hdr_in ? 4000.f : 100.f) / 203.f;
                data[i*4+1] = data[i*4+2] = 0;
            }
        }
        pl_buf_write(gpu,buf,0,zero,sizeof(zero));
        pl_tex in = pl_tex_create(gpu,pl_tex_params(.w=W,.h=H,.format=fmt,.sampleable=true,.initial_data=data));
        assert(in);
        pl_dispatch_reset_frame(dp);
        pl_shader sh = pl_dispatch_begin(dp);
        assert(pl_shader_sample_nearest(sh,pl_sample_src(.tex=in)));
        // A full-frame analysis must see the brighter fixed strip in the
        // dark SDR scene. The former aligned grid missed it completely.
        if (!hdr_in && j==0) {
            pl_shader_cb1_sample_dynamic_peak(sh,buf,&c,true,NULL);
            assert(pl_dispatch_finish(dp,pl_dispatch_params(.shader=&sh,.target=out)));
            while(pl_buf_poll(gpu,buf,1000000000)) {}
            uint32_t full_bins[PL_CB1_DYNAMIC_BINS];
            memcpy(full_bins,buf->data,sizeof(full_bins));
            struct pl_cb1_scene_peak full={0};
            const float full_peak=pl_cb1_update_scene_peak(&full,full_bins);
            assert(fabsf(log2f(full_peak/50.f)) <= .13f);
            pl_buf_write(gpu,buf,0,zero,sizeof(zero));
            sh=pl_dispatch_begin(dp);
            assert(pl_shader_sample_nearest(sh,pl_sample_src(.tex=in)));
        }
        // Measure the changing surroundings. The fixed probe and saturated
        // patch occupy the left five columns and deliberately stay outside
        // this scene-analysis window.
        const float analysis_area[4] = {5,0,W,H};
        pl_shader_cb1_sample_dynamic_peak(sh,buf,&c,true,analysis_area);
        assert(pl_dispatch_finish(dp,pl_dispatch_params(.shader=&sh,.target=out)));
        assert(!pl_buf_poll(gpu,buf,1000000000));
        uint32_t stats[PL_CB1_DYNAMIC_WORDS];
        memcpy(stats,buf->data,sizeof(stats));
        float peak = pl_cb1_update_scene_stats(&estimate,stats,1.0f);
        assert(fabsf(peak-scenes[j]) < .01f);
        const float expected = pl_hdr_rescale(PL_HDR_NITS,PL_HDR_PQ,scenes[j]);
        assert(fabsf(estimate.average_pq-expected) < .00005f);
        curve.hdr_mapping.source_peak = peak;
        // The histogram attachment is a sampling side effect, not another tone pass.
        pl_buf_write(gpu,buf,0,zero,sizeof(zero));
        sh = pl_dispatch_begin(dp);
        assert(pl_shader_sample_nearest(sh,pl_sample_src(.tex=in)));
        pl_shader_color_map_cb1_curve(sh,&pl_color_map_default_params,
            pl_color_map_args(.src=c,.dst=target,.prelinearized=true,.state=&state),&curve);
        assert(pl_dispatch_finish(dp,pl_dispatch_params(.shader=&sh,.target=out)));
        assert(pl_tex_download(gpu,pl_tex_transfer_params(.tex=out,.ptr=data)));
        probes[j] = hdr_out ? data[0] * 203 : powf(data[0],2.4f) * cap;
        assert((hdr_out ? data[W*2] * 203 : powf(data[W*2],2.4f) * cap) <= cap + .02f);
        // Saturated red remains below the display cap.
        assert((hdr_out ? data[16] * 203 : powf(data[16],2.4f) * cap) <= cap + .02f);
        pl_tex_destroy(gpu,&in);
    }
    assert(probes[0] > probes[1] && fabsf(probes[2] - probes[0]) < .02f);
    printf("Dynamic %s->%s probe through two cuts: %.3f, %.3f, %.3f nits\n",
        hdr_in ? "HDR" : "SDR",hdr_out ? "HDR" : "SDR",probes[0],probes[1],probes[2]);
    pl_shader_obj_destroy(&state);
    pl_buf_destroy(gpu,&buf);
    pl_tex_destroy(gpu,&out);
}


static void scope_case(pl_gpu gpu, pl_dispatch dp, int width, int height, const float rect[4], bool clipped)
{
    static const uint32_t zero[PL_CB1_SCOPE_WORDS]={0};
    pl_buf buf=pl_buf_create(gpu,pl_buf_params(.size=sizeof(zero),.host_readable=true,
        .host_mapped=true,.storable=true,.initial_data=zero));
    assert(buf && buf->data);
    pl_fmt fmt=pl_find_fmt(gpu,PL_FMT_FLOAT,4,32,32,PL_FMT_CAP_SAMPLEABLE|PL_FMT_CAP_RENDERABLE);
    assert(fmt);
    size_t count=(size_t)width*height*4;
    float *data=calloc(count,sizeof(*data));
    assert(data);
    for (size_t i=0;i<count/4;i++) {
        const float nits=i%(size_t)width<(size_t)width/2 ? 200 : 400;
        data[i*4]=data[i*4+1]=data[i*4+2]=nits/203;
        data[i*4+3]=1;
    }
    pl_tex in=pl_tex_create(gpu,pl_tex_params(.w=width,.h=height,.format=fmt,.sampleable=true,.initial_data=data));
    pl_tex out=pl_tex_create(gpu,pl_tex_params(.w=width,.h=height,.format=fmt,.renderable=true));
    assert(in && out);
    pl_dispatch_reset_frame(dp);
    pl_shader sh=pl_dispatch_begin(dp);
    assert(pl_shader_sample_nearest(sh,pl_sample_src(.tex=in)));
    const struct pl_color_space c={.primaries=PL_COLOR_PRIM_BT_2020,.transfer=PL_COLOR_TRC_LINEAR};
    const float full[4]={0,0,width,height};
    const float *bounds=rect?rect:full;
    pl_shader_cb1_sample_source_peak(sh,buf,&c,true,bounds);
    const struct pl_raw_primaries *output_primaries = pl_raw_primaries_get(PL_COLOR_PRIM_BT_709);
    pl_shader_cb1_sample_output_peak(sh,buf,output_primaries,bounds);
    const pl_rect2d draw = clipped ? (pl_rect2d){0, 32, width, height} : (pl_rect2d){0};
    assert(pl_dispatch_finish(dp,pl_dispatch_params(.shader=&sh,.target=out,.rect=draw)));
    assert(!pl_buf_poll(gpu,buf,1000000000));
    uint32_t words[PL_CB1_SCOPE_WORDS];
    memcpy(words,buf->data,sizeof(words));
    const pl_matrix3x3 source_matrix = pl_get_rgb2xyz_matrix(pl_raw_primaries_get(c.primaries));
    const pl_matrix3x3 output_matrix = pl_get_rgb2xyz_matrix(output_primaries);
    float source_readback[3][3], output_readback[3][3];
    memcpy(source_readback, words + PL_CB1_SCOPE_MATRIX_START, sizeof(source_readback));
    memcpy(output_readback, words + PL_CB1_SCOPE_MATRIX_START + 9, sizeof(output_readback));
    for (unsigned row = 0; row < 3; ++row)
        for (unsigned col = 0; col < 3; ++col) {
            assert(fabsf(source_readback[row][col] - source_matrix.m[row][col]) < 1e-6f);
            assert(fabsf(output_readback[row][col] - output_matrix.m[row][col]) < 1e-6f);
        }
    const unsigned cols=PL_CB1_SCOPE_WIDTH;
    unsigned measured_cells=0;
    for (unsigned i=0;i<PL_CB1_SCOPE_PIXELS;i++) {
        if (clipped && !words[768+i] && !words[768+PL_CB1_SCOPE_PIXELS+i])
            continue;
        ++measured_cells;
        if (!words[768+i] || !words[768+PL_CB1_SCOPE_PIXELS+i])
            fprintf(stderr,"Missing %dx%d scope cell %u source %u output %u\n",
                width,height,i,words[768+i],words[768+PL_CB1_SCOPE_PIXELS+i]);
        assert(words[768+i] && words[768+PL_CB1_SCOPE_PIXELS+i]);
        float input_nits, output_nits;
        uint32_t in_word = words[768+i] - 1, out_word = words[768+PL_CB1_SCOPE_PIXELS+i] - 1;
        memcpy(&input_nits, &in_word, sizeof(input_nits));
        memcpy(&output_nits, &out_word, sizeof(output_nits));
        assert(fabsf(input_nits - output_nits) < .001f);
        if (i%cols!=0 && i%cols!=cols-1)
            continue;
        uint32_t sample=words[768+i]-1;
        float measured;
        memcpy(&measured,&sample,sizeof(measured));
        assert(fabsf(measured-(i%cols ? 400 : 200))<.1f);
    }
    assert(clipped ? measured_cells>0 && measured_cells<PL_CB1_SCOPE_PIXELS : measured_cells==PL_CB1_SCOPE_PIXELS);
    printf("Scopes %dx%d: %u sampled cells with matching geometry\n", width,height,measured_cells);
    free(data);
    pl_buf_destroy(gpu,&buf);pl_tex_destroy(gpu,&in);pl_tex_destroy(gpu,&out);
}

int main(void)
{
    EGLDisplay d=eglGetDisplay(EGL_DEFAULT_DISPLAY);assert(eglInitialize(d,NULL,NULL)&&eglBindAPI(EGL_OPENGL_ES_API));
    EGLConfig cfg;EGLint n;
    const EGLint attr[]={EGL_SURFACE_TYPE,EGL_PBUFFER_BIT,EGL_RENDERABLE_TYPE,0x40,EGL_NONE};
    const EGLint sa[]={EGL_WIDTH,1,EGL_HEIGHT,1,EGL_NONE},ca[]={EGL_CONTEXT_CLIENT_VERSION,3,EGL_NONE};
    assert(eglChooseConfig(d,attr,&cfg,1,&n)&&n);
    EGLSurface surf=eglCreatePbufferSurface(d,cfg,sa);EGLContext ctx=eglCreateContext(d,cfg,EGL_NO_CONTEXT,ca);
    assert(eglMakeCurrent(d,surf,surf,ctx));
    pl_log log=pl_log_create(PL_API_VER,pl_log_params(.log_level=PL_LOG_ERR));
    pl_opengl gl=pl_opengl_create(log,pl_opengl_params(.get_proc_addr=(pl_voidfunc_t (*)(const char*))eglGetProcAddress,
        .egl_display=d,.egl_context=ctx,.allow_software=true));assert(gl);
    pl_dispatch dp=pl_dispatch_create(log,gl->gpu);
    run(gl->gpu,dp,3200,3200,3200,3200,NULL);
    run(gl->gpu,dp,0,0,0,0,NULL);
    run(gl->gpu,dp,-0.0f,-0.0f,-0.0f,0,NULL);
    run(gl->gpu,dp,1000,0,0,262.7f,NULL);
    run(gl->gpu,dp,100,100,100,100,(float[4]){8,0,16,16});
    scope_case(gl->gpu,dp,768,432,NULL,false);
    scope_case(gl->gpu,dp,768,432,NULL,true);
    scope_case(gl->gpu,dp,1024,432,NULL,false);
    scope_case(gl->gpu,dp,800,540,(const float[4]){11.3f,40.5f,788.8f,499.2f},false);
    profile_case(gl->gpu,dp,true);
    profile_case(gl->gpu,dp,false);
    fixed_sdr_gamut(gl->gpu,dp);
    dynamic_case(gl->gpu,dp,true,true);
    dynamic_case(gl->gpu,dp,true,false);
    dynamic_case(gl->gpu,dp,false,false);
    pl_dispatch_destroy(&dp);pl_opengl_destroy(&gl);pl_log_destroy(&log);
    eglDestroyContext(d,ctx);eglDestroySurface(d,surf);eglTerminate(d);
    return 0;
}
