/* SPDX-License-Identifier: MIT */
#define main fixture_main
#include "dtm_dv_master_curve.c"
#undef main
int main(void)
{
 struct reference_gpu g=reference_gpu_create();pl_gpu gpu=g.gl->gpu;
 pl_renderer rr=pl_renderer_create(g.log,gpu);
 pl_tex y=plane(gpu,3840,2160,"r16",p010(510),0),uv=plane(gpu,1920,1080,"rg16",p010(505),p010(520));
 pl_tex ey=plane(gpu,1920,1080,"r16",p010(523),0),euv=plane(gpu,960,540,"rg16",p010(512),p010(512));
 pl_tex ev=pl_tex_create(gpu,pl_tex_params(.w=3840,.h=2160,.format=pl_find_named_fmt(gpu,"rgba16"),
      .sampleable=true,.renderable=true,.blit_dst=true));
 assert(ev);pl_tex_clear(gpu,ev,(float[4]){p010(512),p010(523),p010(512),1});
 struct pl_frame source=picture(y,uv),el=picture(ey,euv);
 struct pl_frame filtered={.num_planes=1,.crop={0,0,3840,2160},.repr={.bits={.sample_depth=16,.color_depth=10,.bit_shift=6}},
  .planes={{.texture=ev,.components=3,.component_mapping={1,0,2}}}};
 size_t bytes;AVDOVIMetadata *m=metadata(&bytes);
 struct dvbridge_color mapped;assert(dvbridge_map_color(&mapped,m,bytes,true));
 mapped.repr.bits=source.repr.bits;source.repr=mapped.repr;source.color=mapped.color;
 struct pl_cb1_dovi_reference raw;assert(cb1_master_reference_map(&raw,m,bytes,true)==CB1_MASTER_READY);raw.contract=2;
 pl_tex tex=pl_tex_create(gpu,pl_tex_params(.w=3840,.h=2160,.format=pl_find_named_fmt(gpu,"rgba32f"),.renderable=true,.sampleable=true));assert(tex);
 struct pl_frame out={.num_planes=1,.planes={{.texture=tex,.components=4,.component_mapping={0,1,2,3}}},.repr=pl_color_repr_rgb,.crop=source.crop};
 struct pl_render_params params=pl_render_default_params;params.cb1_dovi_reference=&raw;params.cb1_dovi_transport=true;params.min_fbo_precision=32;
 params.disable_linear_scaling=true;params.sigmoid_params=NULL;params.peak_detect_params=NULL;params.dither_params=NULL;params.frame_mixer=NULL;
 float expected[4],actual[4];
 for(int filter=0;filter<3;filter++){
  raw.el_filter=filter;
  source.enhancement_layer=filter==PL_CB1_DOVI_EL_PREFILTERED?&filtered:&el;
  assert(pl_render_image(rr,&source,&out,&params));
  reference_read(gpu,tex,1000,1000,1,1,actual);
  if(!filter)memcpy(expected,actual,sizeof(expected));else assert(!memcmp(expected,actual,sizeof(expected)));
 }
 puts("PASS equal constant-EL reconstruction, Master/Bilinear/prefiltered");
 pl_tex_destroy(gpu,&y);pl_tex_destroy(gpu,&uv);pl_tex_destroy(gpu,&ey);pl_tex_destroy(gpu,&euv);pl_tex_destroy(gpu,&ev);pl_tex_destroy(gpu,&tex);av_free(m);
 pl_renderer_destroy(&rr);reference_gpu_destroy(&g);
}
