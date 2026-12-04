/* SPDX-License-Identifier: MIT */
#define main fixture_main
#include "dtm_dv_master_curve.c"
#undef main
int main(void)
{
 struct reference_gpu g=reference_gpu_create();pl_gpu gpu=g.gl->gpu;
 struct dvbridge_retirement_owner *o=dvbridge_retirement_owner_create(gpu);
 struct dvbridge_renderer *r=dvbridge_renderer_create_with_owner(o);assert(r);
 pl_tex y=plane(gpu,3840,2160,"r16",p010(510),0),uv=plane(gpu,1920,1080,"rg16",p010(505),p010(520));
 pl_tex ey=plane(gpu,1920,1080,"r16",p010(523),0),euv=plane(gpu,960,540,"rg16",p010(512),p010(512));
 struct pl_frame source=picture(y,uv),el=picture(ey,euv);source.enhancement_layer=&el;
 size_t bytes;AVDOVIMetadata *m=metadata(&bytes);
 const struct dvbridge_geometry g4={3840,2160,0,0,3840,2160,3840,2160};
 struct dvbridge_curve_config curve={.revision=3,.source_hdr=true,.output_hdr10=true,.target_nits=10000,.sdr_white_nits=203,
      .num_points=3,.points={{0,0},{100,25},{10000,10000}}};
 struct dvbridge_policy policy={.revision=3,.mode=DVBRIDGE_MODE_MASTER_REFERENCE};
 struct dvbridge_identity id={7,1,3};
 for(int compact=0;compact<2;compact++){
    policy.mode=compact?DVBRIDGE_MODE_REFERENCE_COMPACT:DVBRIDGE_MODE_MASTER_REFERENCE;
    id.picture++;
    assert(dvbridge_render_dv_reference_curve_prepare(r,&policy,&id,&source,m,bytes,10,10,g4,&curve)==DVBRIDGE_DV_PENDING);
    assert(ready(r)==DVBRIDGE_DV_READY);
    const struct dvbridge_dv_policy_output *out=dvbridge_render_dv_policy_output(r);assert(out&&out->value.fel_reconstructed);
    pl_fmt fmt=out->intermediate->params.format;
    if(compact)assert(compact_reference_format(fmt));else assert(fmt->type==PL_FMT_FLOAT&&fmt->component_depth[0]==32);
    dvbridge_render_dv_policy_cancel(r);glFinish();assert(dvbridge_render_dv_policy_poll(r)==DVBRIDGE_DV_IDLE);
 }
 puts("PASS Master FP32, Reference compact, common full FEL");
 av_free(m);pl_tex_destroy(gpu,&y);pl_tex_destroy(gpu,&uv);pl_tex_destroy(gpu,&ey);pl_tex_destroy(gpu,&euv);
 dvbridge_renderer_destroy(r);assert(dvbridge_retirement_owner_destroy(&o));reference_gpu_destroy(&g);
}
