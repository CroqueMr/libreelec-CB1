/* SPDX-License-Identifier: MIT */
#include "dvbridge_render.h"
#include "reference_test.h"
#include "dtm_dv_readback.h"
#include "dvbridge_placebo.h"
#include <unistd.h>

void record_storage(struct dvbridge_renderer *,bool);
void check_retiring(struct dvbridge_renderer *);
void check_idle(struct dvbridge_renderer *);

static void finish(struct dvbridge_renderer *r)
{
    check_retiring(r);
    glFinish();
    assert(dvbridge_render_dv_policy_poll(r)==DVBRIDGE_DV_IDLE);
    check_idle(r);
}

static double linear(double pq)
{
    double v=pow(pq,32./2523);
    return pow(fmax(v-3424./4096,0)/(2413./128-2392./128*v),16384./2610);
}
static double encoded(double lum)
{
    if(lum<=0)return 0;
    double v=pow(lum,2610./16384);
    return pow((3424./4096+2413./128*v)/(1+2392./128*v),2523./32);
}
static uint16_t wire(double pq)
{
    return (uint16_t)fmin(4095,floor(4096*floor(pq*100000+.5)/100000+.5));
}
static void check_l1(const float *pixels,const AVDOVIDmLevel1 *l1)
{
    double min=1,total=0,max=0;
    for(int y=0;y<4;y+=2)for(int x=0;x<4;x+=2){
        double rgb[3]={0};
        for(int j=0;j<2;j++)for(int i=0;i<2;i++)for(int k=0;k<3;k++)
            rgb[k]+=linear(pixels[4*((y+j)*4+x+i)+k])/4;
        double q=encoded(fmax(rgb[0],fmax(rgb[1],rgb[2])));
        min=fmin(min,q);max=fmax(max,q);total+=q;
    }
    assert(l1->min_pq==wire(min) && l1->max_pq==wire(max) && l1->avg_pq==wire(total/4));
}
static pl_tex plane(pl_gpu gpu,int w,int h,const char *format,float y,float u)
{
    pl_tex t=pl_tex_create(gpu,pl_tex_params(.w=w,.h=h,.format=pl_find_named_fmt(gpu,format),
        .sampleable=true,.renderable=true,.blit_dst=true));
    assert(t);pl_tex_clear(gpu,t,(float[]){y,u,0,1});return t;
}
static struct pl_frame planes(pl_tex y,pl_tex uv)
{
    return (struct pl_frame){.num_planes=2,.planes={{.texture=y,.components=1,.component_mapping={0}},
        {.texture=uv,.components=2,.component_mapping={1,2}}},.crop={0,0,y->params.w,y->params.h},
        .repr={.alpha=PL_ALPHA_NONE,.bits={.sample_depth=16,.color_depth=10,.bit_shift=6}}};
}
static void check_uhd(struct dvbridge_renderer *r, pl_gpu gpu,
    const struct dvbridge_policy *policy,struct dvbridge_curve_config *curve,
    AVDOVIMetadata *dv,size_t bytes,pl_tex carrier,unsigned framebuffer)
{
    const float center=512*64.0f/65535;
    pl_tex y=plane(gpu,3840,2160,"r16",center,0),uv=plane(gpu,1920,1080,"rg16",center,center);
    pl_tex ey=plane(gpu,1920,1080,"r16",514*64.0f/65535,0),euv=plane(gpu,960,540,"rg16",center,center);
    struct pl_frame base=planes(y,uv),el=planes(ey,euv);base.enhancement_layer=&el;
    struct dvbridge_geometry geom={3840,2160,0,0,3840,2160,3840,2160};
    struct dvbridge_identity id={10,1,policy->revision};
    *av_dovi_get_ext(dv,1)=(AVDOVIDmData){.level=5};
    assert(!av_dovi_get_header(dv)->disable_residual_flag);
    assert(dvbridge_render_dv_reference_curve_prepare(r,policy,&id,&base,dv,bytes,0,0,geom,curve)==DVBRIDGE_DV_PENDING);
    enum dvbridge_dv_policy_status st=DVBRIDGE_DV_PENDING;
    for(unsigned i=0;i<1000 && st==DVBRIDGE_DV_PENDING;i++)st=dvbridge_render_dv_policy_wait(r,10000000);
    assert(st==DVBRIDGE_DV_READY);
    record_storage(r,false);
    const struct dvbridge_dv_policy_output *out=dvbridge_render_dv_policy_output(r);
    assert(out && out->value.sample_count==2073600 && out->value.fel_reconstructed);
    const AVDOVIDmData *a=av_dovi_get_ext((const AVDOVIMetadata *)out->output_metadata,0);
    float *film=malloc((size_t)3840*2160*4*sizeof(*film));
    assert(film);reference_read(gpu,out->intermediate,0,0,3840,2160,film);
    double lo=1,hi=0,sum=0;
    for(int by=0;by<2160;by+=2)for(int bx=0;bx<3840;bx+=2){
        const float *p=film+4*(by*3840+bx);
        double q=fmax(p[0],fmax(p[1],p[2]));
        if(memcmp(p,p+4,3*sizeof(float)) || memcmp(p,p+4*3840,3*sizeof(float)) ||
           memcmp(p,p+4*3840+4,3*sizeof(float))){
            double rgb[3]={0};
            for(int y=0;y<2;y++)for(int x=0;x<2;x++)for(int c=0;c<3;c++)
                rgb[c]+=linear(p[4*(y*3840+x)+c])/4;
            q=encoded(fmax(rgb[0],fmax(rgb[1],rgb[2])));
        }
        lo=fmin(lo,q);hi=fmax(hi,q);sum+=q;
    }
    free(film);
    fprintf(stderr,"UHD P010 BL+FEL: %u samples, CPU from full movie %u/%u/%u, GPU L1 %u/%u/%u\n",
        out->value.sample_count,wire(lo),wire(sum/out->value.sample_count),wire(hi),
        a->l1.min_pq,a->l1.avg_pq,a->l1.max_pq);
    assert(a->l1.min_pq==wire(lo) && a->l1.max_pq==wire(hi) && a->l1.avg_pq==wire(sum/out->value.sample_count));
    assert(dvbridge_render_dv_policy_resolve(r,carrier,framebuffer,false));
    assert(dvbridge_render_dv_policy_commit(r,&id,carrier,out->resolve_serial));
    finish(r);
    pl_tex_destroy(gpu,&y);pl_tex_destroy(gpu,&uv);pl_tex_destroy(gpu,&ey);pl_tex_destroy(gpu,&euv);
}
int main(void)
{
    struct reference_gpu g=reference_gpu_create();
    pl_gpu gpu=g.gl->gpu;
    struct dvbridge_retirement_owner *owner=dvbridge_retirement_owner_create(gpu);
    struct dvbridge_renderer *r=dvbridge_renderer_create_with_owner(owner);
    assert(r && dvbridge_renderer_supports_reference_curve(r));
    pl_renderer oracle=pl_renderer_create(NULL,gpu);
    const float quadrants[][4]={{.5,.5,.5,1},{.75,.75,.75,1},{.1,.1,.1,1},{.9,.2,.1,1}};
    float blocks[8*8*4];
    for(unsigned y=0;y<8;y++) for(unsigned x=0;x<8;x++)
        memcpy(blocks+4*(8*y+x),quadrants[(x>=4)+2*(y>=4)],sizeof(quadrants[0]));
    float residual[4*4*4];
    for(unsigned i=0;i<16;i++)for(unsigned c=0;c<4;c++)
        residual[4*i+c]=c==3?1:.5004f+.0001f*(i%5);
    pl_tex bl=reference_texture(gpu,8,8,blocks), el=reference_texture(gpu,4,4,residual);
    pl_tex decoded=reference_texture(gpu,8,8,NULL), corrected=reference_texture(gpu,8,8,NULL);
    pl_tex carrier=pl_tex_create(gpu,pl_tex_params(.w=3840,.h=2160,.renderable=true,
        .format=pl_find_named_fmt(gpu,"rgba8")));
    GLuint fbo=0;
    assert(carrier && pl_opengl_unwrap(gpu,carrier,NULL,NULL,&fbo) && fbo);
    struct pl_frame source=reference_frame(bl,8,8),enhancement=reference_frame(el,4,4);
    const struct dvbridge_geometry geom={8,8,100,50,8,8,3840,2160,.crop={0,0,8,8},.placement={100,50,108,58}};
    struct dvbridge_policy pol={.revision=27,.mode=DVBRIDGE_MODE_STANDARD};
    struct dvbridge_identity id={9,1,27};
    struct dvbridge_curve_config curve={.revision=27,.source_hdr=true,.output_hdr10=true,.target_nits=10000,
        .sdr_white_nits=203,.num_points=3,.points={{0,0},{100,25},{10000,10000}}};
    struct pl_cb1_luminance_curve points={.revision=27,.count=3,.source={0,100,10000},.output={0,25,10000}};
    size_t bytes;AVDOVIMetadata *dv=task3_fixture(&bytes);
    dv->num_ext_blocks=3;
    AVDOVIDmData *l1=av_dovi_get_ext(dv,0),*l5=av_dovi_get_ext(dv,1),*l6=av_dovi_get_ext(dv,2);
    l1->level=1;l1->l1.min_pq=10;l1->l1.avg_pq=25;l1->l1.max_pq=50;
    l5->level=5;l5->l5.left_offset=2;l5->l5.right_offset=2;
    l5->l5.top_offset=2;l5->l5.bottom_offset=2;
    l6->level=6;l6->l6.max_cll=900;
    av_dovi_get_color(dv)->scene_refresh_flag=1;
    AVDOVIDataMapping *mapping=av_dovi_get_mapping(dv);
    mapping->nlq_method_idc=AV_DOVI_NLQ_LINEAR_DZ;
    for(unsigned c=0;c<3;c++){
        mapping->nlq[c].nlq_offset=512;mapping->nlq[c].linear_deadzone_slope=64;
        mapping->nlq[c].vdr_in_max=1023*4096;
    }
    const struct pl_color_space pq={.primaries=PL_COLOR_PRIM_BT_2020,.transfer=PL_COLOR_TRC_PQ,.hdr={.max_luma=10000}};
    struct pl_render_params params=pl_render_default_params;
    params.min_fbo_precision=32;params.peak_detect_params=NULL;params.dither_params=NULL;
    params.cb1_stable_pq=params.cb1_nearest_identity=params.cb1_fast_chroma=true;
    float last[4*4*4]={0};
    float native[64],again[64];
    for(int fel=0;fel<2;fel++,id.picture++){
        av_dovi_get_header(dv)->disable_residual_flag=!fel;
        void *original=av_memdup(dv,bytes);
        enum dvbridge_dv_policy_status st;
        source.enhancement_layer=fel?&enhancement:NULL;
        if(fel){
            assert(dvbridge_render_rgb(r,&source,dv,bytes,7,7,geom));
            reference_read(gpu,dvbridge_render_texture(r),102,52,4,4,native);
            assert(dvbridge_render_commit(r));
            struct pl_frame missing=source;missing.enhancement_layer=NULL;
            assert(dvbridge_render_dv_reference_curve_prepare(r,&pol,&id,&missing,dv,bytes,1,1,geom,&curve)==DVBRIDGE_DV_FAILED);
            assert(dvbridge_render_dv_reference_curve_prepare(r,&pol,&id,&source,dv,bytes,1,2,geom,&curve)==DVBRIDGE_DV_FAILED);
        }
        curve.revision--;
        assert(dvbridge_render_dv_reference_curve_prepare(r,&pol,&id,&source,dv,bytes,1,1,geom,&curve)==DVBRIDGE_DV_FAILED);
        curve.revision++;
        st=dvbridge_render_dv_reference_curve_prepare(r,&pol,&id,&source,dv,bytes,id.picture,id.picture,geom,&curve);
        fprintf(stderr,"prepare=%d pending=%d\n",st,DVBRIDGE_DV_PENDING);assert(st==DVBRIDGE_DV_PENDING);
        assert(dvbridge_render_dv_reference_curve_prepare(r,&pol,&id,&source,dv,bytes,1,1,geom,&curve)==DVBRIDGE_DV_BUSY);
        for(unsigned n=0;n<10000 && st==DVBRIDGE_DV_PENDING;n++){
            st=dvbridge_render_dv_policy_wait(r,1000000);if(st==DVBRIDGE_DV_PENDING)usleep(1000);
        }
        assert(st==DVBRIDGE_DV_READY);
        record_storage(r,fel!=0);
        const struct dvbridge_dv_policy_output *out=dvbridge_render_dv_policy_output(r);
        assert(out && out->candidate && out->value.sample_count==4 && out->value.fel_reconstructed==(bool)fel);
        const AVDOVIMetadata *m=out->output_metadata;
        assert(m && m->num_ext_blocks==2 && av_dovi_get_header(m)->disable_residual_flag);
        const AVDOVIDmData *a=av_dovi_get_ext(m,0),*b=av_dovi_get_ext(m,1);
        assert(a->level==1 && b->level==5 && a->l1.max_pq>50 && b->l5.left_offset==102 &&
            b->l5.right_offset==3734 && b->l5.top_offset==52 && b->l5.bottom_offset==2104);
        assert(av_dovi_get_color(m)->scene_refresh_flag==1 && !memcmp(dv,original,bytes));
        pl_tex film=dvbridge_render_dv_policy_rgb(r);assert(film && film==out->intermediate);
        float observed[64],expected[64],black[4];
        reference_read(gpu,film,102,52,4,4,observed);
        reference_read(gpu,film,101,52,1,1,black);
        check_l1(observed,&a->l1);
        assert(black[0]==0 && black[1]==0 && black[2]==0);
        struct dvbridge_color map;assert(dvbridge_map_color(&map,dv,bytes,fel));
        struct pl_frame input=source;input.repr=map.repr;input.color=map.color;input.color.hdr=pq.hdr;
        struct pl_frame plain=reference_frame(decoded,8,8),grade=reference_frame(corrected,8,8);
        plain.color=grade.color=pq;plain.repr=grade.repr=pl_color_repr_rgb;
        assert(pl_render_image(oracle,&input,&plain,&params));
        assert(pl_render_image_cb1_curve(oracle,&plain,&grade,&params,&points));
        reference_read(gpu,corrected,2,2,4,4,expected);
        float err=0,change=0;
        for(unsigned i=0;i<64;i++)if(i%4!=3){
            err=fmaxf(err,fabsf(expected[i]-observed[i]));change=fmaxf(change,fabsf(last[i]-observed[i]));
        }
        fprintf(stderr,"FEL=%d L1 min/avg/max=%u/%u/%u active=4x4 oracle_error=%g residual_difference=%g\n",
            fel,a->l1.min_pq,a->l1.avg_pq,a->l1.max_pq,err,change);
        assert(err<1e-6 + (film->params.format->type==PL_FMT_UNORM ? .5/65535 : 0) && (!fel || change>.001f));memcpy(last,observed,sizeof(last));
        assert(dvbridge_render_dv_policy_resolve(r,carrier,fbo,false));
        uint64_t serial=out->resolve_serial;assert(serial);
        struct dvbridge_identity stale=id;stale.revision--;
        assert(!dvbridge_render_dv_policy_commit(r,&stale,carrier,serial));
        assert(!dvbridge_render_dv_policy_commit(r,&id,carrier,serial+1));
        assert(dvbridge_render_dv_policy_commit(r,&id,carrier,serial));
        struct dvbridge_dv_policy_snapshot receipt;
        assert(dvbridge_render_dv_policy_committed(r,&receipt) && receipt.identity.picture==id.picture);
        finish(r); av_free(original);
    }
    check_idle(r);
    struct dvbridge_geometry zoom=geom;
    zoom.crop[0]=1;
    assert(dvbridge_render_dv_reference_curve_prepare(r,&pol,&id,&source,dv,bytes,8,8,zoom,&curve)==DVBRIDGE_DV_UNSUPPORTED);
    check_idle(r);
    assert(dvbridge_render_rgb(r,&source,dv,bytes,8,8,geom));
    reference_read(gpu,dvbridge_render_texture(r),102,52,4,4,again);
    assert(!memcmp(native,again,sizeof(native)) && dvbridge_render_commit(r));
    fprintf(stderr,"48-byte mapped storage and sampler reused; held final fence returned BUSY; native FEL A/B/A bit-identical\n");
    check_uhd(r,gpu,&pol,&curve,dv,bytes,carrier,fbo);
    pl_renderer_destroy(&oracle);pl_tex_destroy(gpu,&bl);pl_tex_destroy(gpu,&el);
    pl_tex_destroy(gpu,&decoded);pl_tex_destroy(gpu,&corrected);pl_tex_destroy(gpu,&carrier);
    av_free(dv);dvbridge_renderer_destroy(r);assert(dvbridge_retirement_owner_destroy(&owner));reference_gpu_destroy(&g);
    puts("reference curve prepare, film, packet, resolve, commit and retirement passed");
}