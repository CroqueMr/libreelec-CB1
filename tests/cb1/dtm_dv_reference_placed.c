/* SPDX-License-Identifier: MIT */
#define main fixture_main
#include "dtm_dv_master_curve.c"
#undef main
int main(void)
{
 struct reference_gpu g=reference_gpu_create();pl_gpu gpu=g.gl->gpu;
 struct dvbridge_retirement_owner *o=dvbridge_retirement_owner_create(gpu);
 struct dvbridge_renderer *r=dvbridge_renderer_create_with_owner(o);assert(r);
 pl_tex y=plane(gpu,3840,2020,"r16",p010(510),0),uv=plane(gpu,1920,1010,"rg16",p010(505),p010(520));
 struct pl_frame source=picture(y,uv);
 size_t bytes;AVDOVIMetadata *m=metadata(&bytes);
 AVDOVIRpuDataHeader *h=av_dovi_get_header(m);h->bl_video_full_range_flag=1;h->disable_residual_flag=1;h->el_spatial_resampling_filter_flag=0;
 AVDOVIColorMetadata *c=av_dovi_get_color(m);c->signal_color_space=2;c->ycc_to_rgb_offset[0]=(AVRational){0,1};
 for(int j=0;j<9;j++){c->ycc_to_rgb_matrix[j]=(AVRational){cb1_ipt_output_ycc[j],8192};c->rgb_to_lms_matrix[j]=(AVRational){cb1_ipt_output_lms[j],16384};}
 assert(dvbridge_dv_profile5_transport(m));
 struct dvbridge_geometry geom={3840,2020,0,70,3840,2020,3840,2160};
 struct dvbridge_policy policy={.revision=3,.mode=DVBRIDGE_MODE_REFERENCE_COMPACT};
 struct dvbridge_curve_config curve={.revision=3,.source_hdr=true,.output_hdr10=true,.target_nits=10000,.sdr_white_nits=203,.num_points=3,.points={{0,0},{100,25},{10000,10000}}};
 struct dvbridge_identity id={7,1,3};
 assert(dvbridge_reference_curve_geometry_supported(policy.mode,geom));
 assert(!dvbridge_reference_curve_geometry_supported(DVBRIDGE_MODE_MASTER_REFERENCE,geom));
 assert(dvbridge_render_dv_reference_curve_prepare(r,&policy,&id,&source,m,bytes,10,NAN,geom,&curve)==DVBRIDGE_DV_PENDING);
 assert(ready(r)==DVBRIDGE_DV_READY);
 const struct dvbridge_dv_policy_output *out=dvbridge_render_dv_policy_output(r);assert(out);
 float pixel[4];reference_read(gpu,out->intermediate,1000,10,1,1,pixel);assert(pixel[0]==0&&pixel[1]==0&&pixel[2]==0&&pixel[3]==1);
 reference_read(gpu,out->intermediate,1000,500,1,1,pixel);assert(pixel[0]>0 && pixel[1]>0 && pixel[2]>0 && pixel[3]==1);
 reference_read(gpu,out->intermediate,1000,2150,1,1,pixel);assert(pixel[0]==0&&pixel[1]==0&&pixel[2]==0&&pixel[3]==1);
 dvbridge_render_dv_policy_cancel(r);glFinish();assert(dvbridge_render_dv_policy_poll(r)==DVBRIDGE_DV_IDLE);
 puts("PASS Reference preserved 1:1 placement and opaque borders");
 av_free(m);pl_tex_destroy(gpu,&y);pl_tex_destroy(gpu,&uv);dvbridge_renderer_destroy(r);
 assert(dvbridge_retirement_owner_destroy(&o));reference_gpu_destroy(&g);
}
