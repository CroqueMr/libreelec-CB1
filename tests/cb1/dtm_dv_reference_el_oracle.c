/* SPDX-License-Identifier: MIT */
#define main fixture_main
#include "dtm_dv_master_curve.c"
#undef main
enum { BW=64,BH=36,EW=32,EH=18 };
static int code_at(const uint16_t *src,int w,int h,int channels,int c,int x,int y)
{
 x=x<0?0:x>=w?w-1:x;y=y<0?0:y>=h?h-1:y;return src[(y*w+x)*channels+c]>>6;
}
static int oracle(const uint16_t *src,int w,int h,int channels,int c,int x,int y,bool top)
{
 int nx=x/2,ny=y/2,oy=(y&1)?1:-1,k=(top?((y&1)?3:1):2);
 int a=(8-k)*code_at(src,w,h,channels,c,nx,ny)+k*code_at(src,w,h,channels,c,nx,ny+oy);
 if(!(x&1))return (a+4)/8;
 int b=(8-k)*code_at(src,w,h,channels,c,nx+1,ny)+k*code_at(src,w,h,channels,c,nx+1,ny+oy);
 return (a+b+8)/16;
}
static void upload(pl_gpu gpu,pl_tex t,GLenum format,const uint16_t *data)
{
 GLuint id=pl_opengl_unwrap(gpu,t,NULL,NULL,NULL);assert(id);
 glBindTexture(GL_TEXTURE_2D,id);glTexSubImage2D(GL_TEXTURE_2D,0,0,0,t->params.w,t->params.h,format,GL_UNSIGNED_SHORT,data);
 glBindTexture(GL_TEXTURE_2D,0);assert(glGetError()==GL_NO_ERROR);
}
int main(void)
{
 struct reference_gpu g=reference_gpu_create();pl_gpu gpu=g.gl->gpu;
 pl_renderer rr=pl_renderer_create(g.log,gpu);
 pl_tex y=plane(gpu,BW,BH,"r16",p010(510),0),uv=plane(gpu,BW/2,BH/2,"rg16",p010(505),p010(520));
 pl_tex ey=plane(gpu,EW,EH,"r16",0,0),euv=plane(gpu,EW/2,EH/2,"rg16",0,0);
 pl_tex ev=pl_tex_create(gpu,pl_tex_params(.w=BW,.h=BH,.format=pl_find_named_fmt(gpu,"rgba16"),.sampleable=true,.renderable=true,.blit_dst=true));
 assert(ev);
 uint16_t yy[EW*EH],cc[EW*EH/2],packed[BW*BH*4];
 for(int j=0;j<EH;j++)for(int i=0;i<EW;i++)yy[j*EW+i]=(uint16_t)((480+(i*7+j*13)%65)*64);
 for(int j=0;j<EH/2;j++)for(int i=0;i<EW/2;i++)for(int c=0;c<2;c++)cc[(j*EW/2+i)*2+c]=(uint16_t)((440+(i*11+j*19+c*31)%145)*64);
 upload(gpu,ey,GL_RED,yy);upload(gpu,euv,GL_RG,cc);
 struct pl_frame source=picture(y,uv),el=picture(ey,euv);
 struct pl_frame filtered={.num_planes=1,.crop={0,0,BW,BH},.repr={.bits={.sample_depth=16,.color_depth=10,.bit_shift=6}},
  .planes={{.texture=ev,.components=3,.component_mapping={1,0,2}}}};
 size_t bytes;AVDOVIMetadata *m=metadata(&bytes);
 struct dvbridge_color mapped;assert(dvbridge_map_color(&mapped,m,bytes,true));
 mapped.repr.bits=source.repr.bits;source.repr=mapped.repr;source.color=mapped.color;
 struct pl_cb1_dovi_reference raw;assert(cb1_master_reference_map(&raw,m,bytes,true)==CB1_MASTER_READY);raw.contract=2;
 pl_tex tex=pl_tex_create(gpu,pl_tex_params(.w=BW,.h=BH,.format=pl_find_named_fmt(gpu,"rgba32f"),.renderable=true,.sampleable=true));assert(tex);
 struct pl_frame out={.num_planes=1,.planes={{.texture=tex,.components=4,.component_mapping={0,1,2,3}}},.repr=pl_color_repr_rgb,.crop=source.crop};
 struct pl_render_params params=pl_render_default_params;params.cb1_dovi_reference=&raw;params.cb1_dovi_transport=true;params.min_fbo_precision=32;
 params.disable_linear_scaling=true;params.sigmoid_params=NULL;params.peak_detect_params=NULL;params.dither_params=NULL;params.frame_mixer=NULL;
 float expected[BW*BH*4],actual[BW*BH*4];
 for(int phase=0;phase<2;phase++){
  source.planes[1].shift_y=el.planes[1].shift_y=phase?-.5f:0;
  for(int j=0;j<BH;j++)for(int i=0;i<BW;i++){
   uint16_t *p=packed+4*(j*BW+i);
   p[0]=oracle(cc,EW/2,EH/2,2,0,i/2,j/2,phase)*64;
   p[1]=oracle(yy,EW,EH,1,0,i,j,false)*64;
   p[2]=oracle(cc,EW/2,EH/2,2,1,i/2,j/2,phase)*64;p[3]=65535;
  }
  upload(gpu,ev,GL_RGBA,packed);
  raw.el_filter=PL_CB1_DOVI_EL_BILINEAR;source.enhancement_layer=&el;assert(pl_render_image(rr,&source,&out,&params));
  reference_read(gpu,tex,0,0,BW,BH,expected);
  raw.el_filter=PL_CB1_DOVI_EL_PREFILTERED;source.enhancement_layer=&filtered;assert(pl_render_image(rr,&source,&out,&params));
  reference_read(gpu,tex,0,0,BW,BH,actual);
  assert(!memcmp(expected,actual,sizeof(expected)));
  struct cb1_master_el_source hint={.filter=PL_CB1_DOVI_EL_PREFILTERED,.native_width=EW,.native_height=EH,.native_phase=phase};
  assert(cb1_master_reference_select_el(&raw,&source,m,&hint));
  hint.native_width++;assert(!cb1_master_reference_select_el(&raw,&source,m,&hint));
  hint.native_width=EW;hint.native_phase=1-phase;assert(!cb1_master_reference_select_el(&raw,&source,m,&hint));
 }
 puts("PASS CPU bilinear oracle and exact Y416 packed code read, LEFT/TOP_LEFT, invalid provenance rejected");
 av_free(m);pl_tex_destroy(gpu,&y);pl_tex_destroy(gpu,&uv);pl_tex_destroy(gpu,&ey);pl_tex_destroy(gpu,&euv);pl_tex_destroy(gpu,&ev);pl_tex_destroy(gpu,&tex);pl_renderer_destroy(&rr);reference_gpu_destroy(&g);
}
