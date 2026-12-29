/* SPDX-License-Identifier: MIT */
#include "cb1_master_ipt.h"
#include "cb1_processing.h"
static pl_tex tracked_backing;
static unsigned backing_clears, processing_preparations;
static void track_clear(pl_gpu gpu,pl_tex dst,const float color[4])
{
    if(dst==tracked_backing)backing_clears++;
    pl_tex_clear(gpu,dst,color);
}
static bool track_processing(struct cb1_processing *state,pl_gpu gpu,
    const struct pl_frame *source,const void *metadata,size_t bytes,bool paired,uint32_t groups)
{
    processing_preparations++;
    return cb1_processing_prepare(state,gpu,source,metadata,bytes,paired,groups);
}
#define pl_tex_clear track_clear
#define cb1_processing_prepare track_processing
static bool fail_ipt_tables;
static bool probe_ipt_tables(pl_gpu gpu,pl_tex tables[2],bool compact)
{
    return !fail_ipt_tables && cb1_master_ipt_tables(gpu,tables,compact);
}
#define cb1_master_ipt_tables probe_ipt_tables
static bool reject_studio_probe;
static bool test_peak_render(pl_renderer rr,const struct pl_frame *img,const struct pl_frame *target,
    const struct pl_render_params *params,const struct pl_cb1_luminance_curve *curve,pl_buf peak,const float rect[4])
{
    if(reject_studio_probe && peak)return false;
    return pl_render_image_cb1_curve_peak(rr,img,target,params,curve,peak,rect);
}
#define pl_render_image_cb1_curve_peak test_peak_render
#include "dvbridge_render.c"
#undef pl_render_image_cb1_curve_peak
#undef cb1_master_ipt_tables
#undef cb1_processing_prepare
#undef pl_tex_clear
#include "reference_test.h"
#include "dtm_dv_readback.h"

static pl_tex plane(pl_gpu gpu, int w, int h, const char *fmt, float a, float b)
{
    pl_tex t=pl_tex_create(gpu,pl_tex_params(.w=w,.h=h,.format=pl_find_named_fmt(gpu,fmt),
        .sampleable=true,.renderable=true,.blit_dst=true));
    assert(t);pl_tex_clear(gpu,t,(float[]){a,b,0,1});return t;
}
static struct pl_frame picture(pl_tex y,pl_tex uv)
{
    return (struct pl_frame){.num_planes=2,.planes={{.texture=y,.components=1,.component_mapping={0}},
        {.texture=uv,.components=2,.component_mapping={1,2},.shift_x=-.5f}},.crop={0,0,y->params.w,y->params.h},
        .repr={.sys=PL_COLOR_SYSTEM_BT_2020_NC,.alpha=PL_ALPHA_NONE,.bits={.sample_depth=16,.color_depth=10,.bit_shift=6}},
        .color=pl_color_space_hdr10};
}
static float p010(unsigned x){return x*64.0f/65535;}
static AVDOVIMetadata *metadata(size_t *bytes)
{
    AVDOVIMetadata *m=task3_fixture(bytes);
    AVDOVIRpuDataHeader *h=av_dovi_get_header(m);
    h->vdr_bit_depth=12;h->coef_log2_denom=23;h->disable_residual_flag=0;h->el_spatial_resampling_filter_flag=1;
    AVDOVIDataMapping *map=av_dovi_get_mapping(m);map->nlq_method_idc=AV_DOVI_NLQ_LINEAR_DZ;
    for(int c=0;c<3;c++){
        map->curves[c].poly_coef[0][1]=1<<23;
        map->nlq[c]=(AVDOVINLQParams){.nlq_offset=512,.vdr_in_max=131072,
            .linear_deadzone_slope=8192,.linear_deadzone_threshold=4096};
    }
    AVDOVIColorMetadata *color=av_dovi_get_color(m);
    const AVRational matrix[9]={{1,1},{0,1},{1,2},{1,1},{-1,4},{-1,4},{1,1},{1,2},{0,1}};
    memcpy(color->ycc_to_rgb_matrix,matrix,sizeof(matrix));
    color->signal_bit_depth=12;color->signal_full_range_flag=1;
    color->ycc_to_rgb_offset[0]=(AVRational){1,16};
    color->ycc_to_rgb_offset[1]=color->ycc_to_rgb_offset[2]=(AVRational){1,2};
    m->num_ext_blocks=2;
    *av_dovi_get_ext(m,0)=(AVDOVIDmData){.level=1,.l1={0,3079,1500}};
    *av_dovi_get_ext(m,1)=(AVDOVIDmData){.level=5};
    return m;
}
static double pq_to_linear(double pq)
{
    double v=pow(fmax(0,pq),32./2523);
    return pow(fmax(v-3424./4096,0)/(2413./128-2392./128*v),16384./2610);
}
static double linear_to_pq(double linear)
{
    double t=pow(fmax(0,linear),2610./16384);
    return pow((3424./4096+2413./128*t)/(1+2392./128*t),2523./32);
}
static void oracle_pixel(const AVDOVIMetadata *m,const float raw[4],float out[4])
{
    const AVDOVIColorMetadata *c=av_dovi_get_color(m);
    const double hpe[3][3]={{3.06441879,-2.16597676,.10155818},
        {-.65612108,1.78554118,-.12943749},{.01736321,-.04725154,1.03004253}};
    double p[3]={0},lms[3]={0},rgb[3]={0};
    for(int i=0;i<3;i++){
        for(int j=0;j<3;j++)p[i]+=av_q2d(c->ycc_to_rgb_matrix[3*i+j])*
            (raw[j]*(4095./4096)-av_q2d(c->ycc_to_rgb_offset[j]));
        p[i]=pq_to_linear(p[i]);
    }
    for(int i=0;i<3;i++)for(int j=0;j<3;j++)lms[i]+=av_q2d(c->rgb_to_lms_matrix[3*i+j])*p[j];
    for(int i=0;i<3;i++){
        for(int j=0;j<3;j++)rgb[i]+=hpe[i][j]*lms[j];
        out[i]=linear_to_pq(rgb[i]);
    }
    out[3]=1;
}

/* Decode the actual first HDMI metadata packet and captured 12-bit words as
 * the receiver would. No matrix from the IPT encoder participates here. */
static void verify_ipt_receiver(const struct dvbridge_candidate *candidate,
                                unsigned y,unsigned p,unsigned t,const float film[4])
{
    unsigned count;
    const uint32_t *words=dvbridge_packets(candidate,&count);
    assert(words && count);
    uint8_t packet[128];
    for(unsigned i=0;i<sizeof(packet);i++)packet[i]=(uint8_t)words[i];
    assert(!dvbridge_dv_crc(packet,sizeof(packet)));
    const uint8_t *dm=packet+5;
    assert(dm[60]==12 && dm[61]==2 && dm[62]==1);
    size_t bytes;
    AVDOVIMetadata *decoded=av_dovi_metadata_alloc(&bytes);
    assert(decoded);
    AVDOVIColorMetadata *color=av_dovi_get_color(decoded);
    for(int i=0;i<9;i++){
        color->ycc_to_rgb_matrix[i]=(AVRational){(int16_t)AV_RB16(dm+2+2*i),8192};
        color->rgb_to_lms_matrix[i]=(AVRational){(int16_t)AV_RB16(dm+32+2*i),16384};
    }
    for(int i=0;i<3;i++)
        color->ycc_to_rgb_offset[i]=(AVRational){(int)AV_RB32(dm+20+4*i),1<<28};
    const float raw[4]={y/4095.0f,p/4095.0f,t/4095.0f,1};
    float receiver[4];
    oracle_pixel(decoded,raw,receiver);
    av_free(decoded);
    double error=0;
    for(int i=0;i<3;i++)error=fmax(error,fabs(receiver[i]-film[i]));
    fprintf(stderr,"IPT packet and carrier -> PQ %.6f %.6f %.6f; max error %.6g\n",
            receiver[0],receiver[1],receiver[2],error);
    assert(error<=.001);
}
static void compare_master_oracle(pl_gpu gpu,pl_renderer oracle,const struct pl_frame *source,
    const AVDOVIMetadata *m,size_t bytes,const struct dvbridge_curve_config *curve,const float actual[4])
{
    pl_tex storage=reference_texture(gpu,3840,2160,NULL);
    assert(cb1_master_reconstruct(oracle,source,m,bytes,10,10,storage,NULL,NULL,NULL)==CB1_MASTER_READY);
    float raw[4],pixel[4];reference_read(gpu,storage,0,0,1,1,raw);
    oracle_pixel(m,raw,pixel);
    float pixels[4*4*4];for(int i=0;i<16;i++)memcpy(pixels+4*i,pixel,sizeof(pixel));
    pl_tex decoded=reference_texture(gpu,4,4,pixels),corrected=reference_texture(gpu,4,4,NULL);
    struct pl_frame film=reference_frame(decoded,4,4),target=reference_frame(corrected,4,4);
    const struct pl_color_space pq={.primaries=PL_COLOR_PRIM_BT_2020,.transfer=PL_COLOR_TRC_PQ,.hdr={.max_luma=10000}};
    film.repr=target.repr=pl_color_repr_rgb;film.color=target.color=pq;
    struct pl_render_params params=pl_render_default_params;params.min_fbo_precision=32;
    params.peak_detect_params=NULL;params.dither_params=NULL;params.cb1_stable_pq=true;
    const struct pl_cb1_luminance_curve points=luminance_curve(curve,1);
    assert(pl_render_image_cb1_curve(oracle,&film,&target,&params,&points));
    float expected[4];reference_read(gpu,corrected,0,0,1,1,expected);
    double err=0;for(int c=0;c<3;c++)err=fmax(err,fabs(actual[c]-expected[c]));
    fprintf(stderr,"Raw Master codes=%f %f %f; independent PQ oracle error=%g\n",raw[0],raw[1],raw[2],err);
    assert(err<2e-5 + .5/65535);
    pl_tex_destroy(gpu,&storage);pl_tex_destroy(gpu,&decoded);pl_tex_destroy(gpu,&corrected);
}
static enum dvbridge_dv_policy_status ready(struct dvbridge_renderer *r)
{
    enum dvbridge_dv_policy_status state=DVBRIDGE_DV_PENDING;
    for(unsigned i=0;i<1000&&state==DVBRIDGE_DV_PENDING;i++)state=dvbridge_render_dv_policy_wait(r,10000000);
    return state;
}
static void resolve_and_commit(struct dvbridge_renderer *r,pl_gpu gpu,const struct dvbridge_identity *id,
    const struct dvbridge_dv_policy_output *out,const float rgb[4])
{
    pl_tex carrier=pl_tex_create(gpu,pl_tex_params(.w=3840,.h=2160,.renderable=true,
        .format=pl_find_named_fmt(gpu,"rgba8")));
    GLuint fbo=0;assert(carrier && pl_opengl_unwrap(gpu,carrier,NULL,NULL,&fbo) && fbo);
    assert(out->value.l1[0]==out->value.l1[1] && out->value.l1[1]==out->value.l1[2]);
    double peak=fmax(rgb[0],fmax(rgb[1],rgb[2]));
    assert(abs((int)out->value.l1[1]-(int)floor(peak*4096+.5))<=1);
    fprintf(stderr,"resolve IPT=%d\n",out->value.policy.master_ipt);
    assert(dvbridge_render_dv_policy_resolve(r,carrier,fbo,false));
    unsigned char pixel[8];glBindFramebuffer(GL_FRAMEBUFFER,fbo);
    glReadPixels(100,1000,2,1,GL_RGBA,GL_UNSIGNED_BYTE,pixel);glBindFramebuffer(GL_FRAMEBUFFER,0);
    assert(glGetError()==GL_NO_ERROR);
    const unsigned y=(pixel[1]<<4)|(pixel[2]&15),u=(pixel[0]<<4)|(pixel[2]>>4);
    const unsigned v=(pixel[4]<<4)|(pixel[6]>>4);
    if(out->value.policy.master_ipt){
        verify_ipt_receiver(out->candidate,y,u,v,rgb);
    }else{
        const double Y=.2627*rgb[0]+.6780*rgb[1]+.0593*rgb[2];
        assert(abs((int)y-(int)floor(256+3504*Y+.5))<=1);
        assert(abs((int)u-(int)floor(2048+3584*(rgb[2]-Y)/1.8814+.5))<=1);
        assert(abs((int)v-(int)floor(2048+3584*(rgb[0]-Y)/1.4746+.5))<=1);
    }
    const bool full_fel=out->value.fel_reconstructed;
    assert(dvbridge_render_dv_policy_commit(r,id,carrier,out->resolve_serial));
    struct dvbridge_dv_policy_snapshot receipt;assert(dvbridge_render_dv_policy_committed(r,&receipt));
    assert(receipt.policy.mode==DVBRIDGE_MODE_MASTER_REFERENCE && receipt.fel_reconstructed==full_fel);
    glFinish();assert(dvbridge_render_dv_policy_poll(r)==DVBRIDGE_DV_IDLE);
    pl_tex_destroy(gpu,&carrier);
}
static void check_ipt_overlay(struct dvbridge_renderer *r,pl_gpu gpu,const struct pl_frame *source,
    AVDOVIMetadata *m,size_t bytes,struct dvbridge_policy policy,struct dvbridge_identity *id,
    const struct dvbridge_curve_config *curve,struct dvbridge_geometry geom)
{
    policy.master_ipt=true;
    AVDOVIDmData *l5=av_dovi_get_ext(m,1);l5->l5.top_offset=l5->l5.bottom_offset=4;
    const int W=3840,H=2160,X=100,Y=1000;
    pl_tex carrier=pl_tex_create(gpu,pl_tex_params(.w=W,.h=H,.renderable=true,.format=pl_find_named_fmt(gpu,"rgba8")));
    GLuint fbo=0;assert(carrier && pl_opengl_unwrap(gpu,carrier,NULL,NULL,&fbo) && fbo);
    pl_tex gui=plane(gpu,W,H,"rgba8",0,0);
    pl_tex degamma=plane(gpu,1,1,"r32f",.5,0),pq=plane(gpu,1,1,"r32f",.4,0);
    struct cb1_master_ipt plan;assert(canonical_ipt_plan(&plan));
    // Compare both transport implementations when fragment quads are available.
    bool quad=r->fragment_quad;r->fragment_quad=false;
    for(int flip=0;flip<2;flip++)for(int input_pq=0;input_pq<2;input_pq++)for(int odd=0;odd<2;odd++){
        pl_tex_clear(gpu,gui,(float[]){0,0,0,0});
        GLuint texture=pl_opengl_unwrap(gpu,gui,NULL,NULL,NULL);assert(texture);
        const unsigned char px[]={64,64,64,flip?255:128};
        glBindTexture(GL_TEXTURE_2D,texture);glTexSubImage2D(GL_TEXTURE_2D,0,X+odd,H-1-Y,1,1,GL_RGBA,GL_UNSIGNED_BYTE,px);
        glBindTexture(GL_TEXTURE_2D,0);assert(glGetError()==GL_NO_ERROR);
        ++id->picture;
        dvbridge_renderer_set_overlay_visibility(r,false,true);
        assert(dvbridge_render_dv_reference_curve_prepare(r,&policy,id,source,m,bytes,10,10,geom,curve)==DVBRIDGE_DV_PENDING);
        assert(ready(r)==DVBRIDGE_DV_READY);
        const struct dvbridge_dv_policy_output *out=dvbridge_render_dv_policy_output(r);
        float film[4];reference_read(gpu,out->intermediate,X,Y,1,1,film);
        assert(out->value.margins[2]==4 && out->value.margins[3]==4);
        uint16_t levels[3];memcpy(levels,out->value.l1,sizeof(levels));
        unsigned before,after;const uint32_t *wire=dvbridge_packets(out->candidate,&before);
        const unsigned l1_at=5+71;
        assert(before && wire[5+70]==2 && wire[l1_at+4]==1 && wire[l1_at+3]==6);
        const unsigned l5_at=l1_at+5+6;
        assert(wire[l5_at+4]==5 && wire[l5_at+3]==8);
        for(unsigned i=0;i<8;i++)assert(wire[l5_at+5+i]==0);
        uint32_t saved[640];memcpy(saved,wire,before*128*sizeof(*wire));
        struct dvbridge_native_overlay o={.texture=gui,.degamma=degamma,.pq=pq,.rect={0,0,W,H},.input_pq=input_pq};
        assert(dvbridge_render_dv_policy_update_overlay(r,&o,true));
        wire=dvbridge_packets(out->candidate,&after);assert(after && wire[5+61]==2);
        assert(before==after && !memcmp(wire,saved,after*128*sizeof(*wire)));
        assert(dvbridge_render_dv_policy_update_overlay(r,NULL,false));
        wire=dvbridge_packets(out->candidate,&after);
        assert(before==after && !memcmp(wire,saved,after*128*sizeof(*wire)));
        assert(dvbridge_render_dv_policy_update_overlay(r,&o,true));
        assert(!memcmp(levels,out->value.l1,sizeof(levels)));
        assert(dvbridge_render_dv_policy_resolve(r,carrier,fbo,flip));
        unsigned char pixels[8];glBindFramebuffer(GL_FRAMEBUFFER,fbo);
        glReadPixels(X,flip?H-1-Y:Y,2,1,GL_RGBA,GL_UNSIGNED_BYTE,pixels);glBindFramebuffer(GL_FRAMEBUFFER,0);
        if(quad){
            r->fragment_quad=true;
            assert(dvbridge_render_dv_policy_resolve(r,carrier,fbo,flip));
            unsigned char adjacent[8];glBindFramebuffer(GL_FRAMEBUFFER,fbo);
            glReadPixels(X,flip?H-1-Y:Y,2,1,GL_RGBA,GL_UNSIGNED_BYTE,adjacent);glBindFramebuffer(GL_FRAMEBUFFER,0);
            assert(!memcmp(pixels,adjacent,sizeof(pixels)));
            r->fragment_quad=false;
        }
        double expected[2][3];
        for(int i=0;i<2;i++){
            double rgb[3];for(int c=0;c<3;c++){
                double value=film[c],alpha=px[3]/255.;
                if(i==odd)value=(input_pq?(64./255):(.4*alpha))+value*(1-alpha);
                rgb[c]=value*(4095./4096);
            }
            cb1_master_ipt_convert(&plan,rgb,expected[i]);
        }
        for(int i=0;i<2;i++){
            unsigned y=(pixels[4*i+1]<<4)|(pixels[4*i+2]&15),c=(pixels[4*i]<<4)|(pixels[4*i+2]>>4);
            assert(abs((int)y-(int)floor(4096*expected[i][0]+.5))<=2);
            assert(abs((int)c-(int)floor(4096*expected[0][i+1]+.5))<=2);
        }
        assert(dvbridge_render_dv_policy_commit(r,id,carrier,out->resolve_serial));
        glFinish();assert(dvbridge_render_dv_policy_poll(r)==DVBRIDGE_DV_IDLE);
    }
    r->fragment_quad=quad;l5->l5.top_offset=l5->l5.bottom_offset=0;
    pl_tex_destroy(gpu,&carrier);pl_tex_destroy(gpu,&gui);pl_tex_destroy(gpu,&degamma);pl_tex_destroy(gpu,&pq);
    printf("IPT overlay: even/odd alpha, SDR/PQ, both flips, stable L1 and full-raster L5, fragment quad=%d\n",quad);
}
static void check_curve_geometry(void)
{
    const struct dvbridge_geometry uhd={3840,2160,0,0,3840,2160,3840,2160};
    assert(dvbridge_reference_curve_geometry_supported(DVBRIDGE_MODE_MASTER_REFERENCE,uhd));
    assert(dvbridge_reference_curve_geometry_supported(DVBRIDGE_MODE_STANDARD,uhd));
    assert(!dvbridge_reference_curve_geometry_supported(DVBRIDGE_MODE_PLAYER_LED,uhd));
    struct dvbridge_geometry g=uhd;
    g.target_width=g.target_height=0;
    assert(dvbridge_reference_curve_geometry_supported(DVBRIDGE_MODE_MASTER_REFERENCE,g));
    g=uhd;g.crop[0]=1;g.crop[2]=3840;g.crop[3]=2160;
    assert(!dvbridge_reference_curve_geometry_supported(DVBRIDGE_MODE_MASTER_REFERENCE,g));
    g=uhd;g.placement[0]=.25f;g.placement[2]=3840;g.placement[3]=2160;
    assert(!dvbridge_reference_curve_geometry_supported(DVBRIDGE_MODE_MASTER_REFERENCE,g));
    g=uhd;g.ignore_l5=true;
    assert(dvbridge_reference_curve_geometry_supported(DVBRIDGE_MODE_MASTER_REFERENCE,g));
    assert(dvbridge_reference_curve_geometry_supported(DVBRIDGE_MODE_REFERENCE_COMPACT,g));
    g=uhd;g.source_width=1920;g.source_height=1080;
    assert(!dvbridge_reference_curve_geometry_supported(DVBRIDGE_MODE_MASTER_REFERENCE,g));
    assert(!dvbridge_reference_curve_geometry_supported(DVBRIDGE_MODE_STANDARD,g));
    g.width=1920;g.height=1080;g.x=960;g.y=540;
    assert(!dvbridge_reference_curve_geometry_supported(DVBRIDGE_MODE_MASTER_REFERENCE,g));
    assert(dvbridge_reference_curve_geometry_supported(DVBRIDGE_MODE_STANDARD,g));
    g.x=g.y=0;g.target_width=1920;g.target_height=1080;
    assert(!dvbridge_reference_curve_geometry_supported(DVBRIDGE_MODE_MASTER_REFERENCE,g));
    assert(!dvbridge_reference_curve_geometry_supported(DVBRIDGE_MODE_STANDARD,g));
}

int main(void)
{
    check_curve_geometry();
    struct reference_gpu g=reference_gpu_create();pl_gpu gpu=g.gl->gpu;
    struct dvbridge_retirement_owner *owner=dvbridge_retirement_owner_create(gpu);
    struct dvbridge_renderer *r=dvbridge_renderer_create_with_owner(owner);
    if(g.log){pl_renderer_destroy(&r->renderer);r->renderer=pl_renderer_create(g.log,gpu);}
    pl_tex y=plane(gpu,3840,2160,"r16",p010(510),0),uv=plane(gpu,1920,1080,"rg16",p010(505),p010(520));
    pl_tex ey=plane(gpu,1920,1080,"r16",p010(523),0),euv=plane(gpu,960,540,"rg16",p010(512),p010(512));
    struct pl_frame source=picture(y,uv),el=picture(ey,euv);source.enhancement_layer=&el;
    size_t bytes;AVDOVIMetadata *m=metadata(&bytes);
    assert(cb1_master_reference_transport(m,bytes));
    struct pl_cb1_dovi_reference raw;assert(cb1_master_reference_map(&raw,m,bytes,true)==CB1_MASTER_READY);
    struct dvbridge_geometry geom={3840,2160,0,0,3840,2160,3840,2160};
    struct dvbridge_policy policy={.mode=DVBRIDGE_MODE_MASTER_REFERENCE,.revision=3};
    struct dvbridge_identity id={7,1,3};
    struct dvbridge_curve_config curve={.revision=3,.source_hdr=true,.output_hdr10=true,.target_nits=10000,
        .sdr_white_nits=203,.num_points=3,.points={{0,0},{100,25},{10000,10000}}};
    struct dvbridge_color mapped;assert(dvbridge_map_color(&mapped,m,bytes,true));
    struct dvbridge_candidate *orig=dvbridge_prepare_master_source_output(r->context,m,bytes,10,geom,true,true);
    fprintf(stderr,"Original candidate=%p supports master=%d\n",(void*)orig,dvbridge_renderer_supports_mode(r,DVBRIDGE_MODE_MASTER_REFERENCE));
    assert(orig);dvbridge_candidate_destroy(orig);
    pl_tex packed=pl_tex_create(gpu,pl_tex_params(.w=3840,.h=2160,.renderable=true,
        .format=pl_find_named_fmt(gpu,"rgba8")));
    assert(packed);
    dvbridge_renderer_set_cmv40(r,&(struct cb1_cmv40_options){.mode=CB1_CMV40_ALWAYS});
    assert(dvbridge_render_master_reference(r,&source,m,bytes,9,9,geom,packed,false,NULL)==CB1_MASTER_READY);
    assert(dvbridge_renderer_cmv40_status(r)==CB1_CMV40_APPEND);
    fail_ipt_tables=true;
    policy.master_ipt=true;
    assert(dvbridge_render_dv_reference_curve_prepare(r,&policy,&id,&source,m,bytes,10,10,geom,&curve)
           ==DVBRIDGE_DV_UNSUPPORTED);
    assert(dvbridge_renderer_cmv40_status(r)==CB1_CMV40_APPEND);
    assert(dvbridge_render_commit(r));
    policy.master_ipt=false;
    enum dvbridge_dv_policy_status state=dvbridge_render_dv_reference_curve_prepare(r,&policy,&id,&source,m,bytes,10,10,geom,&curve);
    fprintf(stderr,"Master prepare=%d\n",state);
    assert(state==DVBRIDGE_DV_PENDING && ready(r)==DVBRIDGE_DV_READY);
    assert(dvbridge_renderer_cmv40_status(r)==CB1_CMV40_OFF);
    const struct dvbridge_dv_policy_output *out=dvbridge_render_dv_policy_output(r);
    assert(out && out->value.policy.mode==DVBRIDGE_MODE_MASTER_REFERENCE && out->value.fel_reconstructed);
    assert(!strcmp(out->value.pixel_algorithm,"cb1-master-curve-v1"));
    assert(out->value.sample_count==2073600);
    float rgb[4];reference_read(gpu,out->intermediate,0,0,1,1,rgb);
    fprintf(stderr,"Master film=%f %f %f; L1=%u/%u/%u\n",rgb[0],rgb[1],rgb[2],out->value.l1[0],out->value.l1[2],out->value.l1[1]);
    pl_renderer oracle=pl_renderer_create(NULL,gpu);
    compare_master_oracle(gpu,oracle,&source,m,bytes,&curve,rgb);
    resolve_and_commit(r,gpu,&id,out,rgb);
    // Same authored picture, only the requested carrier changes.
    id.picture++;policy.master_ipt=true;
    assert(dvbridge_render_dv_reference_curve_prepare(r,&policy,&id,&source,m,bytes,10,10,geom,&curve)
           ==DVBRIDGE_DV_UNSUPPORTED);
    assert(!r->dv.active && !r->pending);
    struct dvbridge_dv_policy_snapshot previous;
    assert(dvbridge_render_dv_policy_committed(r,&previous) && !previous.policy.master_ipt &&
           previous.identity.picture+1==id.picture);
    fail_ipt_tables=false;
    assert(dvbridge_render_dv_reference_curve_prepare(r,&policy,&id,&source,m,bytes,10,10,geom,&curve)==DVBRIDGE_DV_PENDING);
    assert(ready(r)==DVBRIDGE_DV_READY);
    out=dvbridge_render_dv_policy_output(r);float ipt_rgb[4];
    reference_read(gpu,out->intermediate,0,0,1,1,ipt_rgb);
    assert(!memcmp(rgb,ipt_rgb,sizeof(rgb)));
    unsigned packet_count;const uint32_t *wire=dvbridge_packets(out->candidate,&packet_count);
    assert(packet_count && wire[5+61]==2);
    resolve_and_commit(r,gpu,&id,out,ipt_rgb);
    policy.master_ipt=false;
    // A full Master draw defines the entire backing, even when L5 changes.
    // Both native-reference recipes fully define their backing; changing precision may replace it.
    assert(r->rgb);
    tracked_backing=r->rgb;
    dvbridge_renderer_set_processing_optimizations(r,true);
    AVDOVIDmData *area=av_dovi_get_ext(m,1);
    for(int master=0;master<2;master++){
        policy.mode=master?DVBRIDGE_MODE_MASTER_REFERENCE:DVBRIDGE_MODE_REFERENCE_COMPACT;
        for(unsigned frame=0;frame<3;frame++){
            // The final picture keeps the previous L5, but its detected bars differ.
            struct dvbridge_geometry picture=geom;
            picture.ignore_l5=frame==2;
            if(picture.ignore_l5){
                picture.picture_bars[2]=6;
                picture.picture_bars[3]=8;
            }else{
                *area=(AVDOVIDmData){.level=5,.l5={.left_offset=frame?7:4,.right_offset=frame?11:6,
                    .top_offset=frame?5:0,.bottom_offset=frame?9:0}};
            }
            const unsigned left=picture.ignore_l5?0:area->l5.left_offset;
            const unsigned right=picture.ignore_l5?0:area->l5.right_offset;
            const unsigned top=picture.ignore_l5?6:area->l5.top_offset;
            const unsigned bottom=picture.ignore_l5?8:area->l5.bottom_offset;
            pl_tex_clear(gpu,tracked_backing,(float[]){.75f,.5f,.25f,.5f});
            backing_clears=processing_preparations=0;
            ++id.picture;
            assert(dvbridge_render_dv_reference_curve_prepare(r,&policy,&id,&source,m,bytes,10,10,picture,&curve)
                ==DVBRIDGE_DV_PENDING);
            assert(ready(r)==DVBRIDGE_DV_READY);
            const struct dvbridge_dv_policy_output *rendered=dvbridge_render_dv_policy_output(r);
            assert(rendered);
            if(picture.ignore_l5){
                const unsigned l5_at=5+71+5+6;
                const uint32_t *packet=dvbridge_packets(rendered->candidate,&packet_count);
                assert(packet_count && packet[l5_at+4]==5 && packet[l5_at+3]==8);
                for(unsigned i=0;i<8;i++)assert(packet[l5_at+5+i]==0);
            }
            if(frame)assert(rendered->intermediate==tracked_backing);
            tracked_backing=rendered->intermediate;
            assert(master?tracked_backing->params.format->type==PL_FMT_FLOAT:compact_reference_format(tracked_backing->params.format));
            assert(rendered->value.margins[0]==left && rendered->value.margins[1]==right &&
                rendered->value.margins[2]==top && rendered->value.margins[3]==bottom);
            float *row=malloc(3840*4*sizeof(*row));assert(row);
            uint64_t hash=UINT64_C(14695981039346656037);
            for(unsigned y=0;y<2160;y++){
                reference_read(gpu,tracked_backing,0,y,3840,1,row);
                if(picture.ignore_l5 && y==top)assert(row[0]>0);
                for(unsigned x=0;x<3840;x++){
                    const float *pixel=row+4*x;
                    if(x<left || x>=3840-right || y<top || y>=2160-bottom)
                        assert(pixel[0]==0 && pixel[1]==0 && pixel[2]==0 && pixel[3]==1);
                    for(unsigned c=0;c<4;c++){
                        uint32_t bits;memcpy(&bits,pixel+c,sizeof(bits));
                        hash=(hash^bits)*UINT64_C(1099511628211);
                    }
                }
            }
            free(row);
            fprintf(stderr,"Reference=%d frame=%u backing clears=%u processing setup=%u\n",
                !master,frame,backing_clears,processing_preparations);
            fprintf(stderr,"Backing oracle: mode=%d frame=%u rgb=%016llx L1=%u/%u/%u samples=%u\n",
                master,frame,(unsigned long long)hash,rendered->value.l1[0],rendered->value.l1[2],
                rendered->value.l1[1],rendered->value.sample_count);
            assert(backing_clears==0 && processing_preparations==0);
            dvbridge_render_dv_policy_cancel(r);glFinish();assert(dvbridge_render_dv_policy_poll(r)==DVBRIDGE_DV_IDLE);
        }
    }
    tracked_backing=NULL;
    *area=(AVDOVIDmData){.level=5};
    dvbridge_renderer_set_processing_optimizations(r,false);
    check_ipt_overlay(r,gpu,&source,m,bytes,policy,&id,&curve,geom);
    id.picture++;
    pl_tex_clear(gpu,ey,(float[]){p010(600),0,0,1});
    assert(dvbridge_render_dv_reference_curve_prepare(r,&policy,&id,&source,m,bytes,10,10,geom,&curve)==DVBRIDGE_DV_PENDING);
    assert(ready(r)==DVBRIDGE_DV_READY);
    out=dvbridge_render_dv_policy_output(r);float altered[4];reference_read(gpu,out->intermediate,0,0,1,1,altered);
    compare_master_oracle(gpu,oracle,&source,m,bytes,&curve,altered);
    assert(fabsf(rgb[0]-altered[0])>.001f);
    dvbridge_render_dv_policy_cancel(r);glFinish();assert(dvbridge_render_dv_policy_poll(r)==DVBRIDGE_DV_IDLE);
    policy.mode=DVBRIDGE_MODE_REFERENCE_COMPACT;id.picture++;
    assert(dvbridge_render_dv_reference_curve_prepare(r,&policy,&id,&source,m,bytes,10,10,geom,&curve)==DVBRIDGE_DV_PENDING);
    assert(ready(r)==DVBRIDGE_DV_READY);
    out=dvbridge_render_dv_policy_output(r);float standard[4];reference_read(gpu,out->intermediate,0,0,1,1,standard);
    double distinction=0;for(int c=0;c<3;c++)distinction=fmax(distinction,fabs(standard[c]-altered[c]));
    fprintf(stderr,"Master vs compact Reference error=%g\n",distinction);
    assert(distinction<=1.0/65535);
    dvbridge_render_dv_policy_cancel(r);glFinish();assert(dvbridge_render_dv_policy_poll(r)==DVBRIDGE_DV_IDLE);
    // Effective point-free profiles on both reference reconstructions, with
    // the full matched FEL lease. A curve identity does not bypass active RGB.
    struct dvbridge_curve_config profile=curve;
    profile.num_points=0;
    profile.profile_id=42; profile.profile_revision=7;
    profile.processing=(struct pl_cb1_processing){.profile_id=42,.profile_revision=7,
        .mask=UINT64_C(1)<<PL_CB1_TWEAK_RED_GAIN};
    profile.processing.values[PL_CB1_TWEAK_RED_GAIN]=.5f;
    for(int master=0;master<2;master++){
        policy.mode=master?DVBRIDGE_MODE_MASTER_REFERENCE:DVBRIDGE_MODE_REFERENCE_COMPACT;
        id.picture++;
        assert(dvbridge_render_dv_reference_curve_prepare(r,&policy,&id,&source,m,bytes,10,10,geom,&profile)==DVBRIDGE_DV_PENDING);
        assert(ready(r)==DVBRIDGE_DV_READY);
        out=dvbridge_render_dv_policy_output(r);
        assert(out && out->value.fel_reconstructed && out->value.sample_count==2073600);
        float point_free[4];reference_read(gpu,out->intermediate,0,0,1,1,point_free);
        const AVDOVIMetadata *regraded=out->output_metadata;
        assert(regraded && av_dovi_find_level(regraded,1) && av_dovi_find_level(regraded,5) &&
               !av_dovi_find_level(regraded,2) && !av_dovi_find_level(regraded,8));
        assert(point_free[0]>0 && point_free[0]!=point_free[1]);
        dvbridge_render_dv_policy_cancel(r);glFinish();assert(dvbridge_render_dv_policy_poll(r)==DVBRIDGE_DV_IDLE);
        profile.num_points=2;profile.points[0]=(struct dvbridge_curve_point){0,0};
        profile.points[1]=(struct dvbridge_curve_point){10000,10000};
        id.picture++;
        assert(dvbridge_render_dv_reference_curve_prepare(r,&policy,&id,&source,m,bytes,10,10,geom,&profile)==DVBRIDGE_DV_PENDING);
        assert(ready(r)==DVBRIDGE_DV_READY);
        out=dvbridge_render_dv_policy_output(r);float with_identity[4];
        reference_read(gpu,out->intermediate,0,0,1,1,with_identity);
        for(int c=0;c<3;c++)assert(fabsf(point_free[c]-with_identity[c])<.0001f);
        dvbridge_render_dv_policy_cancel(r);glFinish();assert(dvbridge_render_dv_policy_poll(r)==DVBRIDGE_DV_IDLE);
        profile.num_points=0;
    }
    // Advanced quick-only profile must regrade the complete FEL reconstruction.
    profile.processing=(struct pl_cb1_processing){.profile_id=42,.profile_revision=8,
        .quick={.white_nits=203,.peak_nits=10000,.shadow_end_nits=203,
            .shadow_strength=.75f,.highlight_start_nits=203,.highlight_strength=.6f,.domain_nits=10000}};
    profile.profile_revision=8;
    for(int master=0;master<2;master++){
        policy.mode=master?DVBRIDGE_MODE_MASTER_REFERENCE:DVBRIDGE_MODE_REFERENCE_COMPACT;
        id.picture++;
        dvbridge_renderer_begin_studio_peak(r,&id);
        assert(dvbridge_render_dv_reference_curve_prepare(r,&policy,&id,&source,m,bytes,10,10,geom,&profile)==DVBRIDGE_DV_PENDING);
        assert(ready(r)==DVBRIDGE_DV_READY);
        glFinish();
        float input_peak=-1;
        assert(dvbridge_renderer_read_studio_peak(r,&id,&input_peak) && input_peak>0 && isfinite(input_peak));
        struct dvbridge_identity other=id;other.picture++;
        assert(!dvbridge_renderer_read_studio_peak(r,&other,&input_peak));
        dvbridge_renderer_begin_studio_peak(r,NULL);
        assert(!dvbridge_renderer_read_studio_peak(r,&id,&input_peak));
        out=dvbridge_render_dv_policy_output(r);
        assert(out && out->value.fel_reconstructed && out->value.sample_count==2073600);
        assert(out->output_metadata && av_dovi_find_level(out->output_metadata,1) &&
            av_dovi_find_level(out->output_metadata,5) && !av_dovi_find_level(out->output_metadata,2));
        float previous[4], sampled[4];
        reference_read(gpu,out->intermediate,512,512,1,1,previous);
        size_t metadata_size=out->bytes;
        void *metadata_copy=malloc(metadata_size);
        assert(metadata_copy);
        memcpy(metadata_copy,out->output_metadata,metadata_size);
        dvbridge_render_dv_policy_cancel(r);glFinish();assert(dvbridge_render_dv_policy_poll(r)==DVBRIDGE_DV_IDLE);

        // A TV-led profile must still expose the input image to Studio.
        id.picture++;
        assert(dvbridge_renderer_begin_studio_analyzer(r,&id));
        assert(dvbridge_render_dv_reference_curve_prepare(r,&policy,&id,&source,m,bytes,10,10,geom,&profile)==DVBRIDGE_DV_PENDING);
        assert(ready(r)==DVBRIDGE_DV_READY);
        assert(dvbridge_renderer_finish_studio_analyzer(r,true));
        glFinish();
        struct dvbridge_identity measured;
        static uint32_t scope[PL_CB1_SCOPE_WORDS];
        assert(dvbridge_renderer_read_studio_analyzer(r,&measured,scope,PL_CB1_SCOPE_WORDS));
        assert(dvbridge_identity_equal(&measured,&id));
        assert(scope[PL_CB1_SCOPE_MATRIX_READY]);
        for(unsigned i=0;i<PL_CB1_SCOPE_PIXELS;i++){
            assert(scope[768+i]);
            assert(scope[PL_CB1_SCOPE_RGB_START+i]);
        }
        out=dvbridge_render_dv_policy_output(r);
        assert(out && out->bytes==metadata_size && !memcmp(metadata_copy,out->output_metadata,metadata_size));
        free(metadata_copy);
        reference_read(gpu,out->intermediate,512,512,1,1,sampled);
        assert(!memcmp(previous,sampled,sizeof(previous)));
        dvbridge_render_dv_policy_cancel(r);glFinish();assert(dvbridge_render_dv_policy_poll(r)==DVBRIDGE_DV_IDLE);
    }
    // The mastering target is creative (2000 nits), not the 10k wire.
    struct dvbridge_curve_config mapping=profile;
    mapping.processing=(struct pl_cb1_processing){.profile_id=43,.profile_revision=1,
        .mask=UINT64_C(1)<<PL_CB1_TWEAK_MAPPING};
    mapping.processing.values[PL_CB1_TWEAK_MAPPING]=1;
    mapping.processing_target_nits=2000;
    policy.mode=DVBRIDGE_MODE_MASTER_REFERENCE;
    id.picture++;
    assert(!dvbridge_reference_curve_mapping_supported(m,bytes,&mapping));
    assert(dvbridge_render_dv_reference_curve_prepare(r,&policy,&id,&source,m,bytes,10,10,geom,&mapping)
           ==DVBRIDGE_DV_UNSUPPORTED);
    const int ext_count=m->num_ext_blocks;
    AVDOVIDmData *l6=av_dovi_get_ext(m,ext_count); *l6=(AVDOVIDmData){.level=6};
    l6->l6.max_luminance=4000; l6->l6.min_luminance=1;
    m->num_ext_blocks++;
    assert(dvbridge_reference_curve_mapping_supported(m,bytes,&mapping));
    for(int master=0;master<2;master++){
        policy.mode=master?DVBRIDGE_MODE_MASTER_REFERENCE:DVBRIDGE_MODE_REFERENCE_COMPACT;
        id.picture++;
        assert(dvbridge_render_dv_reference_curve_prepare(r,&policy,&id,&source,m,bytes,10,10,geom,&mapping)
               ==DVBRIDGE_DV_PENDING);
        assert(ready(r)==DVBRIDGE_DV_READY);
        out=dvbridge_render_dv_policy_output(r);
        assert(out && out->value.fel_reconstructed && out->value.container.hdr.max_luma==10000);
        dvbridge_render_dv_policy_cancel(r);glFinish();assert(dvbridge_render_dv_policy_poll(r)==DVBRIDGE_DV_IDLE);
    }
    m->num_ext_blocks=ext_count;
    // A single above-target RGB sample can be hidden by the 2x2 L1 reduction.
    policy.mode=DVBRIDGE_MODE_MASTER_REFERENCE;
    policy.master_ipt=false;
    struct dvbridge_curve_config fixed={
        .revision=id.revision,.source_hdr=true,.output_hdr10=true,.target_nits=10000,
        .sdr_white_nits=203,.gamut=DVBRIDGE_GAMUT_BT2020,.profile_id=78,.profile_revision=1,
        .hdr_mapping={.source_peak=4000,.target_peak=1000,.mode=PL_CB1_BASE_ST2094_10},
        .adjust_dv_metadata=true,
    };
    const uint16_t ceiling=reference_metadata_ceiling(&fixed,fixed.hdr_mapping);
    assert(ceiling>0 && ceiling<4095);
    struct pl_cb1_luminance_curve fixed_expansion={
        .hdr_mapping={.mode=PL_CB1_BASE_HDR,.target_peak=1000,.source_peak=600,.expansion_start=100}};
    resolve_hdr_base(&fixed_expansion,&source,m,bytes);
    assert(fixed_expansion.hdr_mapping.source_peak==600);
    assert(reference_metadata_ceiling(&fixed,fixed_expansion.hdr_mapping)==ceiling);
    fixed_expansion.hdr_mapping.expansion_start=600;
    assert(!reference_metadata_ceiling(&fixed,fixed_expansion.hdr_mapping));
    fixed_expansion.hdr_mapping.source_peak=4000;
    resolve_hdr_base(&fixed_expansion,&source,m,bytes);
    assert(fixed_expansion.hdr_mapping.source_peak==4000);
    assert(!reference_metadata_ceiling(&fixed,fixed_expansion.hdr_mapping));
    const unsigned targets[]={892,1500,3300};
    for(size_t sample=0;sample<sizeof(targets)/sizeof(*targets);sample++){
        struct dvbridge_curve_config rounding=fixed;
        rounding.hdr_mapping.target_peak=targets[sample];
        const double pq=linear_to_pq(targets[sample]/10000.0);
        const double compact_sample=round(pq*65535.0)/65535.0;
        const uint16_t emitted_l1=(uint16_t)floor(floor(fmax(pq,compact_sample)*100000+.5)/100000*4096+.5);
        assert(reference_metadata_ceiling(&rounding,rounding.hdr_mapping)>=emitted_l1);
        assert(reference_metadata_ceiling(&rounding,rounding.hdr_mapping)/4095.0>=pq);
    }
    pl_tex bounded_carrier=pl_tex_create(gpu,pl_tex_params(.w=3840,.h=2160,.renderable=true,
                                       .format=pl_find_named_fmt(gpu,"rgba8")));
    GLuint bounded_fbo=0;
    assert(bounded_carrier && pl_opengl_unwrap(gpu,bounded_carrier,NULL,NULL,&bounded_fbo) && bounded_fbo);
    for(unsigned frame=0;frame<11;frame++){
        fixed.adjust_dv_metadata=frame!=4;
        if(frame==5) {
            fixed.profile_revision++;
            fixed.hdr_mapping.mode=PL_CB1_BASE_HDR;
            fixed.hdr_mapping.compressor=(struct pl_cb1_compressor){.threshold_nits=250,.ratio=4,.knee_stops=.5f};
        }
        if(frame==6)
            fixed.processing=profile.processing;
        if(frame>=7){
            fixed.profile_revision++;
            fixed.processing=(struct pl_cb1_processing){0};
            fixed.hdr_mapping=(struct pl_cb1_hdr_mapping){
                .target_peak=1000,.mode=frame==7 ? PL_CB1_BASE_DYNAMIC_COMPRESSION :
                  frame==8 ? PL_CB1_BASE_DYNAMIC_LIBPLACEBO : PL_CB1_BASE_DYNAMIC_EXPANSION,
                .dynamic={.strength=1,.fallback_peak=4000,.limit_highlights=frame==9}};
        }
        id.picture++;
        assert(dvbridge_render_dv_reference_curve_prepare(r,&policy,&id,&source,m,bytes,10,10,geom,&fixed)
               ==DVBRIDGE_DV_PENDING);
        if(frame==0 || frame==2){
            glFinish();
            r->dv.delete_sync(r->dv.fence);
            r->dv.fence=NULL;
            const GLuint texture=pl_opengl_unwrap(gpu,r->rgb,NULL,NULL,NULL);
            assert(texture);
            const float spot[]={.82,0,0,1, 0,0,0,1, 0,0,0,1, 0,0,0,1};
            GLint previous_texture;
            glGetIntegerv(GL_TEXTURE_BINDING_2D,&previous_texture);
            glBindTexture(GL_TEXTURE_2D,texture);
            glTexSubImage2D(GL_TEXTURE_2D,0,0,0,2,2,GL_RGBA,GL_FLOAT,spot);
            glBindTexture(GL_TEXTURE_2D,previous_texture);
            assert(glGetError()==GL_NO_ERROR && dv_analyze(r,r->rgb));
        }
        assert(ready(r)==DVBRIDGE_DV_READY);
        out=dvbridge_render_dv_policy_output(r);
        assert(out && out->value.l1[1]<=ceiling && out->value.container.hdr.max_luma==10000);
        if(frame==0 || frame==2)
            assert(out->value.l1[1]<ceiling);
        const bool bounded=frame==1 || frame==5 || (frame>=7 && frame<=9);
        assert(out->value.source_pq[1]==(bounded ? ceiling : 4095));
        if(frame!=0){
            assert(dvbridge_render_dv_policy_resolve(r,bounded_carrier,bounded_fbo,false));
            assert(dvbridge_render_dv_policy_commit(r,&id,bounded_carrier,out->resolve_serial));
        }else dvbridge_render_dv_policy_cancel(r);
        glFinish();
        assert(dvbridge_render_dv_policy_poll(r)==DVBRIDGE_DV_IDLE);
    }
    pl_tex_destroy(gpu,&bounded_carrier);
    // Authored Adaptive uses the chosen Reference reconstruction and transports the Legacy L1.
    const struct dvbridge_curve_config adaptive={
        .revision=id.revision,.source_hdr=true,.output_hdr10=true,.target_nits=10000,
        .sdr_white_nits=203,.gamut=DVBRIDGE_GAMUT_BT2020,
        .hdr_mapping={.target_peak=2000,.mode=PL_CB1_BASE_DYNAMIC_ADAPTIVE_HDR,
                      .dynamic={.strength=1,.fallback_peak=1000}},
        .adjust_dv_metadata=true,.adaptive_display={.gamut=DVBRIDGE_GAMUT_BT2020},
    };
    AVDOVIColorMetadata *adaptive_color=av_dovi_get_color(m);
    const unsigned original_source_peak=adaptive_color->source_max_pq;
    adaptive_color->source_max_pq=3079;
    const struct cb1_cmv40_options saved_cmv40=r->cmv40;
    const bool saved_l2_disabled=r->l2_trims_disabled;
    for(int master=0;master<2;master++){
        policy.mode=master?DVBRIDGE_MODE_MASTER_REFERENCE:DVBRIDGE_MODE_REFERENCE_COMPACT;
        policy.master_ipt=!!master;
        dvbridge_renderer_set_l2_trims_disabled(r,false);
        dvbridge_renderer_set_cmv40(r,NULL);
        id.picture++;
        assert(dvbridge_render_dv_reference_curve_prepare(r,&policy,&id,&source,m,bytes,10,10,geom,&adaptive)
               ==DVBRIDGE_DV_PENDING);
        assert(ready(r)==DVBRIDGE_DV_READY);
        out=dvbridge_render_dv_policy_output(r);
        uint16_t projected[3];
        assert(cb1_dv_enhanced_analysis(&r->dv.enhanced_plan,projected));
        assert(out && out->value.policy.mode==policy.mode && out->value.fel_reconstructed &&
            out->value.output_generation==DVBRIDGE_RECONSTRUCTED_ENHANCED &&
            !memcmp(projected,out->value.l1,sizeof(projected)));
        assert(out->value.source_pq[1]>=out->value.l1[1] && out->value.source_pq[1]<4095 &&
               out->value.container.hdr.max_luma==10000);
        float input[4],expanded[4],scene,mastering,average;
        reference_read(gpu,r->rgb,0,0,1,1,input);
        reference_read(gpu,out->intermediate,0,0,1,1,expanded);
        const double linear[]={10000*pq_to_linear(input[0]),10000*pq_to_linear(input[1]),
                               10000*pq_to_linear(input[2])};
        double expected[3];
        assert(cb1_dv_enhanced_pixel(&r->dv.enhanced_plan,linear,expected));
        for(unsigned c=0;c<3;c++)
            assert(fabs(linear_to_pq(expected[c]/10000)-expanded[c])<.0002);
        assert(dvbridge_renderer_studio_dynamic_peak(r,&scene,&mastering,&average) &&
               scene>950 && scene<1050 && fabsf(mastering-scene)<1 && average>0 && average<scene);
        unsigned count;
        const uint32_t *wire=dvbridge_packets(out->candidate,&count);
        assert(count && wire[5+61]==(master?2:0));
        dvbridge_render_dv_policy_cancel(r);glFinish();assert(dvbridge_render_dv_policy_poll(r)==DVBRIDGE_DV_IDLE);
    }
    AVDOVIDmData *adaptive_l1=av_dovi_get_ext(m,0);
    const uint16_t original_l1_max=adaptive_l1->l1.max_pq;
    adaptive_l1->l1.max_pq=1900;
    id.picture++;
    assert(dvbridge_render_dv_reference_curve_prepare(r,&policy,&id,&source,m,bytes,10,10,geom,&adaptive)
           ==DVBRIDGE_DV_PENDING);
    assert(ready(r)==DVBRIDGE_DV_READY);
    out=dvbridge_render_dv_policy_output(r);
    assert(out && out->value.output_generation==DVBRIDGE_SOURCE_METADATA &&
        out->value.l1[1]==1900 && out->value.fel_reconstructed && !out->value.measured);
    assert(out->intermediate==r->rgb);
    dvbridge_render_dv_policy_cancel(r);glFinish();assert(dvbridge_render_dv_policy_poll(r)==DVBRIDGE_DV_IDLE);
    adaptive_l1->l1.max_pq=original_l1_max;
    adaptive_color->source_max_pq=original_source_peak;
    dvbridge_renderer_set_cmv40(r,&saved_cmv40);
    dvbridge_renderer_set_l2_trims_disabled(r,saved_l2_disabled);
    policy.master_ipt=false;
    policy.mode=DVBRIDGE_MODE_MASTER_REFERENCE;
    source.enhancement_layer=NULL;
    assert(dvbridge_render_dv_reference_curve_prepare(r,&policy,&id,&source,m,bytes,10,10,geom,&curve)==DVBRIDGE_DV_FAILED);
    source.enhancement_layer=&el;
    assert(dvbridge_render_dv_reference_curve_prepare(r,&policy,&id,&source,m,bytes,10,11,geom,&curve)==DVBRIDGE_DV_FAILED);
    // P5 input is already IPT. A modified picture is reencoded according to
    // the selected output carrier; it is never described as original P5.
    av_dovi_get_header(m)->bl_video_full_range_flag=1;
    av_dovi_get_header(m)->disable_residual_flag=1;
    av_dovi_get_header(m)->el_spatial_resampling_filter_flag=0;
    AVDOVIColorMetadata *p5=av_dovi_get_color(m);p5->signal_color_space=2;
    p5->ycc_to_rgb_offset[0]=(AVRational){0,1};
    for(int j=0;j<9;j++){
        p5->ycc_to_rgb_matrix[j]=(AVRational){cb1_ipt_output_ycc[j],8192};
        p5->rgb_to_lms_matrix[j]=(AVRational){cb1_ipt_output_lms[j],16384};
    }
    assert(dvbridge_dv_profile5_transport(m));
    pl_tex_clear(gpu,uv,(float[]){p010(557),p010(564),0,1});
    source.enhancement_layer=NULL;policy.mode=DVBRIDGE_MODE_MASTER_REFERENCE;
    float p5_rgb[4],p5_ipt_rgb[4];
    for(int ipt=0;ipt<2;ipt++){
        policy.master_ipt=ipt;id.picture++;
        dvbridge_renderer_set_overlay_visible(r,false);
        assert(dvbridge_render_dv_reference_curve_prepare(r,&policy,&id,&source,m,bytes,10,NAN,geom,&curve)==DVBRIDGE_DV_PENDING);
        assert(ready(r)==DVBRIDGE_DV_READY);
        out=dvbridge_render_dv_policy_output(r);assert(out && !out->value.fel_reconstructed);
        float *sample=ipt?p5_ipt_rgb:p5_rgb;reference_read(gpu,out->intermediate,0,0,1,1,sample);
        // The independent raw reader has no EL and the same P5 RPU matrices.
        compare_master_oracle(gpu,oracle,&source,m,bytes,&curve,sample);
        unsigned count;const uint32_t *p=dvbridge_packets(out->candidate,&count);
        assert(count && p[5+61]==(ipt?2:0));
        resolve_and_commit(r,gpu,&id,out,sample);
    }
    assert(!memcmp(p5_rgb,p5_ipt_rgb,sizeof(p5_rgb)));
    assert(fmaxf(p5_rgb[0],fmaxf(p5_rgb[1],p5_rgb[2]))-
           fminf(p5_rgb[0],fminf(p5_rgb[1],p5_rgb[2]))>.03f);
    puts("P5: Master reconstructed picture identical in YCbCr and IPT carriers");
    p5->source_max_pq=3079;
    policy.master_ipt=true;
    dvbridge_renderer_set_cmv40(r,NULL);
    for(int identity=0;identity<2;identity++){
        adaptive_l1->l1.max_pq=identity?1900:3079;
        id.picture++;
        assert(dvbridge_render_dv_reference_curve_prepare(r,&policy,&id,&source,m,bytes,10,NAN,geom,&adaptive)
               ==DVBRIDGE_DV_PENDING);
        assert(ready(r)==DVBRIDGE_DV_READY);
        out=dvbridge_render_dv_policy_output(r);
        assert(out && !out->value.fel_reconstructed && out->value.output_generation==
               (identity?DVBRIDGE_SOURCE_METADATA:DVBRIDGE_RECONSTRUCTED_ENHANCED));
        unsigned count;
        const uint32_t *wire=dvbridge_packets(out->candidate,&count);
        assert(count && wire[5+61]==2);
        dvbridge_render_dv_policy_cancel(r);glFinish();assert(dvbridge_render_dv_policy_poll(r)==DVBRIDGE_DV_IDLE);
    }
    adaptive_l1->l1.max_pq=original_l1_max;
    p5->source_max_pq=original_source_peak;
    dvbridge_renderer_set_cmv40(r,&saved_cmv40);
    // Raw Master still accepts a 1080p film scaled to the UHD carrier.
    pl_tex hd_y=plane(gpu,1920,1080,"r16",p010(510),0);
    pl_tex hd_uv=plane(gpu,960,540,"rg16",p010(557),p010(564));
    struct pl_frame hd=picture(hd_y,hd_uv);
    struct dvbridge_geometry scaled={1920,1080,0,0,3840,2160,3840,2160};
    assert(!dvbridge_reference_curve_geometry_supported(DVBRIDGE_MODE_MASTER_REFERENCE,scaled));
    assert(dvbridge_render_master_reference(r,&hd,m,bytes,11,NAN,scaled,packed,false,NULL)==CB1_MASTER_READY);
    assert(dvbridge_renderer_cmv40_status(r)==CB1_CMV40_APPEND);
    assert(dvbridge_render_commit(r));
    pl_tex_destroy(gpu,&packed);pl_tex_destroy(gpu,&hd_uv);pl_tex_destroy(gpu,&hd_y);
    // A rejected diagnostic shader must not alter the successful original profile draw.
    float test_data[16*16*4];
    for(unsigned i=0;i<256;i++){test_data[i*4]=test_data[i*4+1]=test_data[i*4+2]=.6f;test_data[i*4+3]=1;}
    pl_tex test_in=reference_texture(gpu,16,16,test_data),test_out=reference_texture(gpu,16,16,NULL);
    struct pl_frame test_src=reference_frame(test_in,16,16),test_dst=reference_frame(test_out,16,16);
    test_src.repr=test_dst.repr=pl_color_repr_rgb;test_src.color=test_dst.color=pl_color_space_hdr10;
    test_src.color.hdr.max_luma=test_dst.color.hdr.max_luma=10000;
    struct pl_cb1_luminance_curve test_curve={.processing=&profile.processing};
    struct pl_render_params test_params=pl_render_default_params;test_params.peak_detect_params=NULL;test_params.dither_params=NULL;
    float before[4],after[4];assert(render_video_retry(r,&test_src,&test_dst,&test_params,&test_curve,NULL));
    reference_read(gpu,test_out,0,0,1,1,before);
    dvbridge_renderer_begin_studio_peak(r,&id);assert(r->studio_peak);
    reject_studio_probe=true;
    assert(render_video_retry(r,&test_src,&test_dst,&test_params,&test_curve,NULL));reference_read(gpu,test_out,0,0,1,1,after);
    assert(r->studio_peak_failed && !r->studio_peak);
    for(int c=0;c<4;c++)assert(fabsf(before[c]-after[c])<1e-6f);
    dvbridge_renderer_begin_studio_peak(r,&id);assert(!r->studio_peak);
    pl_tex_destroy(gpu,&test_in);pl_tex_destroy(gpu,&test_out);
    // Compare the actual libplacebo shader with and without the expansion limiter.
    const float bright=linear_to_pq(.3);
    for(unsigned i=0;i<256;i++){
        test_data[i*4]=bright;
        test_data[i*4+1]=test_data[i*4+2]=i%16<8 ? bright : linear_to_pq(.01);
        test_data[i*4+3]=1;
    }
    test_in=reference_texture(gpu,16,16,test_data);
    test_out=reference_texture(gpu,16,16,NULL);
    test_src=reference_frame(test_in,16,16);
    test_dst=reference_frame(test_out,16,16);
    test_src.repr=test_dst.repr=pl_color_repr_rgb;test_src.color=test_dst.color=pl_color_space_hdr10;
    test_src.color.hdr.max_luma=test_dst.color.hdr.max_luma=10000;
    struct pl_cb1_luminance_curve expansion={.processing=&profile.processing,
        .hdr_mapping={.source_peak=3000,.target_peak=2000,.expansion_start=.1f,
         .mode=PL_CB1_BASE_DYNAMIC_EXPANSION,.dynamic={.strength=1,.fallback_peak=4000,.scene_average=100}}};
    for(unsigned step=0;step<4;step++){
        const bool limit=step==1 || step==2;
        expansion.hdr_mapping.dynamic.limit_highlights=limit;
        expansion.hdr_mapping.dynamic.strength=step==2 ? 0 : 1;
        assert(render_video_retry(r,&test_src,&test_dst,&test_params,&expansion,NULL));
        float gray[4],red[4];
        reference_read(gpu,test_out,2,2,1,1,gray);
        reference_read(gpu,test_out,12,2,1,1,red);
        const double gray_nits=10000*pq_to_linear(gray[0]);
        const float red_peak=fmaxf(red[0],fmaxf(red[1],red[2]));
        if(limit){
            assert(gray_nits<=2005);
            assert(10000*pq_to_linear(red_peak)<=2005);
        }else{
            assert(gray_nits>=2950 && gray_nits<=3005);
            assert(red_peak<=bright+.0002f);
        }
    }
    reset_dynamic_peak(r);
    expansion.hdr_mapping.dynamic.strength=0;
    for(unsigned step=0;step<3;step++){
        const bool limited=step!=1;
        expansion.dynamic_peak=NULL;
        expansion.revision++;
        expansion.hdr_mapping.dynamic.limit_highlights=limited;
        resolve_dynamic_peak(r,&expansion,&test_src,NULL,0,id.stream,15+step);
        assert(r->dynamic_pending==limited);
        assert((expansion.dynamic_peak!=NULL)==limited);
        glFinish();
    }
    reset_dynamic_peak(r);
    pl_tex_destroy(gpu,&test_in);pl_tex_destroy(gpu,&test_out);
    pl_renderer_destroy(&oracle);
    av_free(m);dvbridge_renderer_destroy(r);assert(dvbridge_retirement_owner_destroy(&owner));
    pl_tex_destroy(gpu,&y);pl_tex_destroy(gpu,&uv);pl_tex_destroy(gpu,&ey);pl_tex_destroy(gpu,&euv);reference_gpu_destroy(&g);
    return 0;
}
