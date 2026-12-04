/* SPDX-License-Identifier: MIT */
#include <libplacebo/gpu.h>
#include <libplacebo/shaders/custom.h>
#include <string.h>
#include <stdio.h>
static bool force_fp32;
static int inject;
static bool inject_border;
static pl_fmt lab_find_fmt(pl_gpu gpu,enum pl_fmt_type type,int components,int depth,int host,enum pl_fmt_caps caps)
{
    if(force_fp32 && type==PL_FMT_UNORM && components==4 && depth==16 && (caps&PL_FMT_CAP_BLENDABLE))return NULL;
    return pl_find_fmt(gpu,type,components,depth,host,caps);
}
static bool lab_shader_custom(pl_shader sh,const struct pl_custom_shader *params)
{
    if(inject && params->description && !strcmp(params->description,"Validate normalized PQ before storage")){
        const char *bad[]={"", "uintBitsToFloat(0x7fc00000u)","uintBitsToFloat(0x7f800000u)",
            "uintBitsToFloat(0xff800000u)","uintBitsToFloat(0x3f800001u)","-0.000001"};
        char body[256];snprintf(body,sizeof(body),"if(all(equal(ivec2(gl_FragCoord.xy),ivec2(%d))))color.r=%s;",
            inject_border?0:1000,bad[inject]);
        if(!pl_shader_custom(sh,&(struct pl_custom_shader){.input=PL_SHADER_SIG_COLOR,.output=PL_SHADER_SIG_COLOR,.body=body}))return false;
    }
    return pl_shader_custom(sh,params);
}
#define pl_find_fmt lab_find_fmt
#define pl_shader_custom lab_shader_custom
#define main fixture_main
#include "dtm_dv_master_curve.c"
#undef main
#undef pl_shader_custom
#undef pl_find_fmt

enum { W=3840,H=2160 };
static void vary(pl_gpu gpu,pl_tex tex,unsigned center,unsigned channels)
{
    unsigned w=tex->params.w,h=tex->params.h;uint16_t *v=malloc((size_t)w*h*channels*2);assert(v);
    for(unsigned y=0;y<h;y++)for(unsigned x=0;x<w;x++)for(unsigned c=0;c<channels;c++){
        unsigned hash=(x*1664525u)^(y*22695477u)^(c*374761393u);
        int delta=(int)(hash%81)-40;
        v[((size_t)y*w+x)*channels+c]=(uint16_t)((center+delta)*64);
    }
    GLuint name=pl_opengl_unwrap(gpu,tex,NULL,NULL,NULL);assert(name);
    glBindTexture(GL_TEXTURE_2D,name);glTexSubImage2D(GL_TEXTURE_2D,0,0,0,w,h,channels==1?GL_RED:GL_RG,GL_UNSIGNED_SHORT,v);
    glBindTexture(GL_TEXTURE_2D,0);free(v);assert(glGetError()==GL_NO_ERROR);
}
static void read_surface(pl_gpu gpu,pl_tex tex,void *data,GLenum type)
{
    GLuint fbo;assert(pl_opengl_unwrap(gpu,tex,NULL,NULL,&fbo) && fbo);
    glBindFramebuffer(GL_READ_FRAMEBUFFER,fbo);glReadPixels(0,0,W,H,GL_RGBA,type,data);
    assert(glGetError()==GL_NO_ERROR);glBindFramebuffer(GL_READ_FRAMEBUFFER,0);
}
static void drain(struct dvbridge_renderer *r)
{
    dvbridge_render_dv_policy_cancel(r);glFinish();assert(dvbridge_render_dv_policy_poll(r)==DVBRIDGE_DV_IDLE);
}
int main(void)
{
    struct reference_gpu g=reference_gpu_create();pl_gpu gpu=g.gl->gpu;
    struct dvbridge_retirement_owner *owner=dvbridge_retirement_owner_create(gpu);
    struct dvbridge_renderer *r=dvbridge_renderer_create_with_owner(owner);assert(r);
    pl_fmt fmt=pl_find_fmt(gpu,PL_FMT_UNORM,4,16,16,PL_FMT_CAP_RENDERABLE|PL_FMT_CAP_SAMPLEABLE|PL_FMT_CAP_BLENDABLE);
    assert(compact_reference_format(fmt));
    pl_tex y=plane(gpu,W,H,"r16",p010(510),0),uv=plane(gpu,W/2,H/2,"rg16",p010(505),p010(520));
    pl_tex ey=plane(gpu,W/2,H/2,"r16",p010(523),0),euv=plane(gpu,W/4,H/4,"rg16",p010(512),p010(512));
    vary(gpu,y,510,1);vary(gpu,uv,512,2);vary(gpu,ey,523,1);vary(gpu,euv,512,2);
    struct pl_frame source=picture(y,uv),el=picture(ey,euv);source.enhancement_layer=&el;
    size_t bytes;AVDOVIMetadata *m=metadata(&bytes);
    struct dvbridge_geometry geom={W,H,0,0,W,H,W,H};
    struct dvbridge_policy policy={.mode=DVBRIDGE_MODE_MASTER_REFERENCE,.revision=3};
    struct dvbridge_identity id={7,1,3};
    struct dvbridge_curve_config curve={.revision=3,.source_hdr=true,.output_hdr10=true,.target_nits=10000,.sdr_white_nits=203,
        .num_points=3,.points={{0,0},{100,25},{10000,10000}}};
    size_t pixels=(size_t)W*H,n=4*pixels;
    float *baseline=malloc(n*sizeof(float));uint16_t *compact=malloc(n*sizeof(uint16_t));
    uint8_t *oldwire=malloc(n),*newwire=malloc(n);assert(baseline && compact && oldwire && newwire);
    pl_tex carrier=pl_tex_create(gpu,pl_tex_params(.w=W,.h=H,.renderable=true,.format=pl_find_named_fmt(gpu,"rgba8")));
    GLuint fbo=0;assert(carrier && pl_opengl_unwrap(gpu,carrier,NULL,NULL,&fbo) && fbo);
    for(int fel=1;fel>=0;fel--){
        if(!fel){
            AVDOVIRpuDataHeader *h=av_dovi_get_header(m);h->bl_video_full_range_flag=1;h->disable_residual_flag=1;h->el_spatial_resampling_filter_flag=0;
            AVDOVIColorMetadata *p5=av_dovi_get_color(m);p5->signal_color_space=2;p5->ycc_to_rgb_offset[0]=(AVRational){0,1};
            for(int j=0;j<9;j++){p5->ycc_to_rgb_matrix[j]=(AVRational){cb1_ipt_output_ycc[j],8192};p5->rgb_to_lms_matrix[j]=(AVRational){cb1_ipt_output_lms[j],16384};}
            assert(dvbridge_dv_profile5_transport(m));source.enhancement_layer=NULL;
        }
        for(int profile=0;profile<2;profile++){
            curve.num_points=profile?0:3;
            curve.profile_id=profile?42:0;curve.profile_revision=profile?8:0;
            curve.processing=profile?(struct pl_cb1_processing){.profile_id=42,.profile_revision=8,
                .quick={.white_nits=203,.peak_nits=10000,.shadow_end_nits=203,.shadow_strength=.75f,
                    .highlight_start_nits=203,.highlight_strength=.6f,.domain_nits=10000}}:(struct pl_cb1_processing){0};
            policy.mode=DVBRIDGE_MODE_REFERENCE_COMPACT;policy.master_ipt=false;
            *av_dovi_get_ext(m,1)=(AVDOVIDmData){.level=5,.l5={.left_offset=3,.right_offset=7,.top_offset=5,.bottom_offset=9}};
            uint16_t levels[3];unsigned packet_count=0;
            for(int mode=0;mode<2;mode++){
                force_fp32=!mode;id.picture++;
                assert(dvbridge_render_dv_reference_curve_prepare(r,&policy,&id,&source,m,bytes,10,fel?10:NAN,geom,&curve)==DVBRIDGE_DV_PENDING);
                assert(ready(r)==DVBRIDGE_DV_READY);
                const struct dvbridge_dv_policy_output *out=dvbridge_render_dv_policy_output(r);
                assert(out && out->value.fel_reconstructed==(bool)fel);
                assert(mode?compact_reference_format(out->intermediate->params.format):out->intermediate->params.format->type==PL_FMT_FLOAT);
                read_surface(gpu,out->intermediate,mode?(void*)compact:(void*)baseline,mode?GL_UNSIGNED_SHORT:GL_FLOAT);
                unsigned count;assert(dvbridge_packets(out->candidate,&count) && count);
                assert(dvbridge_render_dv_policy_resolve(r,carrier,fbo,false));read_surface(gpu,carrier,mode?newwire:oldwire,GL_UNSIGNED_BYTE);
                if(!mode){memcpy(levels,out->value.l1,sizeof(levels));packet_count=count;}
                else{assert(count==packet_count);for(int c=0;c<3;c++)assert(abs((int)levels[c]-(int)out->value.l1[c])<=1);}
                assert(dvbridge_render_dv_policy_commit(r,&id,carrier,out->resolve_serial));glFinish();assert(dvbridge_render_dv_policy_poll(r)==DVBRIDGE_DV_IDLE);
            }
            double maxabs=0,sum=0;unsigned yerr=0,cerr=0,pqerr=0;size_t changed=0;
            for(size_t i=0;i<n;i++)if(i%4!=3){
                double a=baseline[i],b=compact[i]/65535.;double e=fabs(a-b);maxabs=fmax(maxabs,e);sum+=e*e;
                unsigned q=abs((int)lround(a*4095)-(int)lround(b*4095));if(q>pqerr)pqerr=q;
                assert(isfinite(a) && a>=0 && a<=1);
            }
            for(size_t i=0;i<pixels;i++){
                const uint8_t *a=oldwire+4*i,*b=newwire+4*i;
                unsigned yd=abs((int)((a[1]<<4)|(a[2]&15))-(int)((b[1]<<4)|(b[2]&15)));
                unsigned cd=abs((int)((a[0]<<4)|(a[2]>>4))-(int)((b[0]<<4)|(b[2]>>4)));
                if(yd>yerr)yerr=yd;if(i>=packet_count*3072 && cd>cerr)cerr=cd;changed+=yd||cd;
            }
            printf("quality profile=%d FEL=%d maxPQ=%.9g RMS=%.9g PQ12=%u Y=%u C=%u changed=%zu\n",profile,fel,maxabs,sqrt(sum/(3*pixels)),pqerr,yerr,cerr,changed);
            fflush(stdout);
            assert(maxabs<=1.0/65535 && pqerr<=1 && yerr<=2 && cerr<=2);
        }
    }
    // Guard the actual post-colour shader before normalized storage (not a fabricated marker).
    force_fp32=false;policy.master_ipt=false;source.enhancement_layer=NULL;
    {
        policy.mode=DVBRIDGE_MODE_REFERENCE_COMPACT;
        for(inject=1;inject<=5;inject++){
            inject_border=false;id.picture++;
            assert(dvbridge_render_dv_reference_curve_prepare(r,&policy,&id,&source,m,bytes,10,NAN,geom,&curve)==DVBRIDGE_DV_PENDING);
            assert(ready(r)==DVBRIDGE_DV_FAILED && !dvbridge_render_dv_policy_output(r));drain(r);
        }
        inject=1;inject_border=true;id.picture++;
        assert(dvbridge_render_dv_reference_curve_prepare(r,&policy,&id,&source,m,bytes,10,NAN,geom,&curve)==DVBRIDGE_DV_PENDING);
        assert(ready(r)==DVBRIDGE_DV_READY);drain(r);inject=0;
    }
    assert(ensure_rgb(r) && r->rgb->params.format->type==PL_FMT_FLOAT && r->rgb->params.format->component_depth[0]==32);
    puts("Reference regrade guard rejected five invalid classes; borders and raw FP32 restored");
    free(baseline);free(compact);free(oldwire);free(newwire);pl_tex_destroy(gpu,&carrier);
    pl_tex_destroy(gpu,&y);pl_tex_destroy(gpu,&uv);pl_tex_destroy(gpu,&ey);pl_tex_destroy(gpu,&euv);av_free(m);
    dvbridge_renderer_destroy(r);assert(dvbridge_retirement_owner_destroy(&owner));reference_gpu_destroy(&g);
}
