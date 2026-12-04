/* SPDX-License-Identifier: MIT */
#define main fixture_main
#include "dtm_dv_master_curve.c"
#undef main

int main(void)
{
    struct reference_gpu g=reference_gpu_create();pl_gpu gpu=g.gl->gpu;
    struct dvbridge_retirement_owner *owner=dvbridge_retirement_owner_create(gpu);
    struct dvbridge_renderer *r=dvbridge_renderer_create_with_owner(owner);assert(r);
    pl_tex y=plane(gpu,3840,2160,"r16",p010(510),0),uv=plane(gpu,1920,1080,"rg16",p010(505),p010(520));
    pl_tex ey=plane(gpu,1920,1080,"r16",p010(523),0),euv=plane(gpu,960,540,"rg16",p010(512),p010(512));
    struct pl_frame source=picture(y,uv),el=picture(ey,euv);source.enhancement_layer=&el;
    size_t bytes;AVDOVIMetadata *m=metadata(&bytes);
    struct dvbridge_geometry geom={3840,2160,0,0,3840,2160,3840,2160};
    struct dvbridge_policy policy={.mode=DVBRIDGE_MODE_MASTER_REFERENCE,.revision=3};
    struct dvbridge_identity id={7,1,3};
    struct dvbridge_curve_config curve={.revision=3,.source_hdr=true,.output_hdr10=true,.target_nits=10000,
        .sdr_white_nits=203,.num_points=3,.points={{0,0},{100,25},{10000,10000}},.profile_id=8,.profile_revision=1};
    pl_tex carrier=pl_tex_create(gpu,pl_tex_params(.w=3840,.h=2160,.renderable=true,.format=pl_find_named_fmt(gpu,"rgba8")));
    GLuint fbo=0;assert(carrier && pl_opengl_unwrap(gpu,carrier,NULL,NULL,&fbo) && fbo);
    pl_tex gui=plane(gpu,3840,2160,"rgba8",0,0),degamma=plane(gpu,1,1,"r32f",.5,0),pq_lut=plane(gpu,1,1,"r32f",.4,0);
    pl_tex_clear(gpu,gui,(float[]){0,0,0,0});
    GLuint texture=pl_opengl_unwrap(gpu,gui,NULL,NULL,NULL);uint8_t color[]={64,64,64,128};
    glBindTexture(GL_TEXTURE_2D,texture);glTexSubImage2D(GL_TEXTURE_2D,0,100,2160-101,1,1,GL_RGBA,GL_UNSIGNED_BYTE,color);glBindTexture(GL_TEXTURE_2D,0);
    struct dvbridge_native_overlay overlay={.texture=gui,.degamma=degamma,.pq=pq_lut,.rect={96,96,104,104},.optimized=true};
    uint8_t *packed=malloc(3840ULL*2160*4),*expected=malloc(3840ULL*2160*4);assert(packed&&expected);
    pl_tex oracle_carrier=pl_tex_create(gpu,pl_tex_params(.w=3840,.h=2160,.renderable=true,.format=pl_find_named_fmt(gpu,"rgba8")));
    GLuint oracle_fbo=0;assert(oracle_carrier && pl_opengl_unwrap(gpu,oracle_carrier,NULL,NULL,&oracle_fbo) && oracle_fbo);
    for(int master=0;master<2;master++){
        policy.mode=master?DVBRIDGE_MODE_MASTER_REFERENCE:DVBRIDGE_MODE_REFERENCE_COMPACT;policy.master_ipt=master;
        const bool actualOverlay=master || r->fragment_quad;
        assert(dvbridge_render_dv_reference_curve_prepare(r,&policy,&id,&source,m,bytes,10,10,geom,&curve)==DVBRIDGE_DV_PENDING);
        assert(ready(r)==DVBRIDGE_DV_READY);
        const struct dvbridge_dv_policy_output *o=dvbridge_render_dv_policy_output(r);assert(o);
        pl_tex film=o->intermediate;uint16_t l1[3];memcpy(l1,o->value.l1,sizeof(l1));
        float pq[4],again[4];reference_read(gpu,film,100,100,1,1,pq);
        uint64_t serial=0;
        for(int pass=0;pass<3;pass++){
            if(pass){
                struct dvbridge_identity prior=id;id.revision++;policy.revision=curve.revision=id.revision;
                struct dvbridge_curve_config changed=curve;changed.profile_revision++;
                assert(dvbridge_render_dv_reference_curve_reuse(r,&policy,&id,&source,m,bytes,10,10,geom,&changed,&prior)==DVBRIDGE_DV_UNSUPPORTED);
                av_dovi_get_color(m)->scene_refresh_flag^=1;
                assert(dvbridge_render_dv_reference_curve_reuse(r,&policy,&id,&source,m,bytes,10,10,geom,&curve,&prior)==DVBRIDGE_DV_UNSUPPORTED);
                av_dovi_get_color(m)->scene_refresh_flag^=1;
                assert(dvbridge_render_dv_reference_curve_reuse(r,&policy,&id,&source,m,bytes,11,11,geom,&curve,&prior)==DVBRIDGE_DV_UNSUPPORTED);
                source.planes[1].shift_y=el.planes[1].shift_y=.5f;
                assert(dvbridge_render_dv_reference_curve_reuse(r,&policy,&id,&source,m,bytes,10,10,geom,&curve,&prior)==DVBRIDGE_DV_UNSUPPORTED);
                source.planes[1].shift_y=el.planes[1].shift_y=0;
                assert(dvbridge_render_dv_reference_curve_reuse(r,&policy,&id,&source,m,bytes,10,10,geom,&curve,&prior)==DVBRIDGE_DV_READY);
                o=dvbridge_render_dv_policy_output(r);assert(o && !o->value.resolved && !o->resolve_serial && o->intermediate==film);
                assert(!memcmp(l1,o->value.l1,sizeof(l1)) && dvbridge_identity_equal(&id,&o->value.identity));
                reference_read(gpu,film,100,100,1,1,again);assert(!memcmp(pq,again,sizeof(pq)));
                assert(dvbridge_render_dv_policy_update_overlay(r,pass==1&&actualOverlay?&overlay:NULL,pass==1));
                assert(!dvbridge_render_dv_policy_commit(r,&id,carrier,serial));
            }
            assert(dvbridge_render_dv_policy_resolve(r,carrier,fbo,false));
            assert(o->resolve_serial>serial);
            if(serial)assert(!dvbridge_render_dv_policy_commit(r,&id,carrier,serial));
            if(pass && actualOverlay){
                glBindFramebuffer(GL_FRAMEBUFFER,fbo);glReadPixels(0,0,3840,2160,GL_RGBA,GL_UNSIGNED_BYTE,packed);glBindFramebuffer(GL_FRAMEBUFFER,0);
                struct dvbridge_retirement_owner *fresh_owner=dvbridge_retirement_owner_create(gpu);
                struct dvbridge_renderer *fresh=dvbridge_renderer_create_with_owner(fresh_owner);assert(fresh);
                assert(dvbridge_render_dv_reference_curve_prepare(fresh,&policy,&id,&source,m,bytes,10,10,geom,&curve)==DVBRIDGE_DV_PENDING);
                assert(ready(fresh)==DVBRIDGE_DV_READY);
                assert(dvbridge_render_dv_policy_update_overlay(fresh,pass==1?&overlay:NULL,pass==1));
                const struct dvbridge_dv_policy_output *fresh_out=dvbridge_render_dv_policy_output(fresh);assert(fresh_out);
                assert(!memcmp(o->value.l1,fresh_out->value.l1,sizeof(l1)));
                assert(!memcmp(o->value.margins,fresh_out->value.margins,sizeof(o->value.margins)));
                assert(dvbridge_render_dv_policy_resolve(fresh,oracle_carrier,oracle_fbo,false));
                glBindFramebuffer(GL_FRAMEBUFFER,oracle_fbo);glReadPixels(0,0,3840,2160,GL_RGBA,GL_UNSIGNED_BYTE,expected);glBindFramebuffer(GL_FRAMEBUFFER,0);
                const size_t payload=5*3840*4;assert(!memcmp(packed+payload,expected+payload,3840ULL*2160*4-payload));
                dvbridge_render_dv_policy_cancel(fresh);glFinish();assert(dvbridge_render_dv_policy_poll(fresh)==DVBRIDGE_DV_IDLE);
                dvbridge_renderer_destroy(fresh);assert(dvbridge_retirement_owner_destroy(&fresh_owner));
            }
            serial=o->resolve_serial;
            assert(dvbridge_render_dv_policy_commit(r,&id,carrier,serial));
            glFinish();assert(dvbridge_render_dv_policy_poll(r)==DVBRIDGE_DV_IDLE);
        }
        // Writable exposure or a failed new preparation must never leave a reusable film.
        struct dvbridge_identity prior=id;id.revision++;policy.revision=curve.revision=id.revision;
        dvbridge_render_dv_reference_curve_forget(r);
        assert(dvbridge_render_dv_reference_curve_reuse(r,&policy,&id,&source,m,bytes,10,10,geom,&curve,&prior)==DVBRIDGE_DV_UNSUPPORTED);
        assert(dvbridge_render_dv_reference_curve_prepare(r,&policy,&id,&source,m,bytes,10,10,geom,&curve)==DVBRIDGE_DV_PENDING);
        assert(ready(r)==DVBRIDGE_DV_READY);o=dvbridge_render_dv_policy_output(r);
        assert(dvbridge_render_dv_policy_resolve(r,carrier,fbo,false));assert(dvbridge_render_dv_policy_commit(r,&id,carrier,o->resolve_serial));
        glFinish();assert(dvbridge_render_dv_policy_poll(r)==DVBRIDGE_DV_IDLE);
        prior=id;id.picture++;struct dvbridge_geometry bad=geom;bad.crop[0]=1;
        assert(dvbridge_render_dv_reference_curve_prepare(r,&policy,&id,&source,m,bytes,10,10,bad,&curve)==DVBRIDGE_DV_UNSUPPORTED);
        id.picture=prior.picture;id.revision++;policy.revision=curve.revision=id.revision;
        assert(dvbridge_render_dv_reference_curve_reuse(r,&policy,&id,&source,m,bytes,10,10,geom,&curve,&prior)==DVBRIDGE_DV_UNSUPPORTED);
        printf("Master=%d: two overlay-only rekeys reused exact film, new serials; all cache-miss guards passed\n",master);
        id.picture++;
    }
    pl_tex_destroy(gpu,&oracle_carrier);free(packed);free(expected);pl_tex_destroy(gpu,&gui);pl_tex_destroy(gpu,&degamma);pl_tex_destroy(gpu,&pq_lut);
    pl_tex_destroy(gpu,&carrier);pl_tex_destroy(gpu,&y);pl_tex_destroy(gpu,&uv);pl_tex_destroy(gpu,&ey);pl_tex_destroy(gpu,&euv);av_free(m);
    dvbridge_renderer_destroy(r);assert(dvbridge_retirement_owner_destroy(&owner));reference_gpu_destroy(&g);
}
